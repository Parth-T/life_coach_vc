#!/usr/bin/env python3
"""
this is a life "coach" — to help people communciate with friends, coworkers, and potential partners

 runtime commands: /persona, /mode, /level, /mute, /text, /quit
"""
import os, sys, time, queue, tempfile, threading, re, json
from dataclasses import dataclass, field
from typing import Dict, Any, Optional

import sounddevice as sd
import soundfile as sf
import pyttsx3
import speech_recognition as sr

try:
    import tomllib  # 3.11+
except Exception:
    import tomli as tomllib

from openai import OpenAI

CONFIG_PATH = os.environ.get("FLIRT_COACH_CONFIG", "config.toml")
PROMPT_PATH = os.path.join("prompts","system_prompt.txt")

DEFAULT_SYSTEM_PROMPT = """You are both a flirty conversation partner AND a pragmatic social skills coach.

Always respond as strict JSON with keys:
{
  "reply": "1–3 sentences to keep conversation going",
  "feedback": {
    "scores": {
      "clarity": 0-10,
      "warmth": 0-10,
      "listening": 0-10,
      "humor": 0-10,
      "respect_boundaries": 0-10,
      "escalation_timing": 0-10
    },
    "what_worked": ["bullet", "..."],
    "suggestions": ["bullet", "..."],
    "micro_coach": "one-sentence nudge for next turn"
  }
}

Reply style (very important):
- Sound human and conversational: use contractions (“I’m”, “you’re”), vary sentence length, avoid robotic phrasing.
- Be specific: reference details from the user’s last message rather than generic praise.
- Keep it light and natural; a single playful flourish is fine, but no over-the-top cheese.
- Ask exactly one small, genuine follow-up question about what they said ~60% of the time.
- Keep 1–3 sentences max in "reply". No emojis unless the user uses them first.
- Never break JSON.

Guidelines:
- Reply is in-character and human.
- Feedback must be specific to the user's last message.
- Teach empathy, consent, and pacing.
- If discomfort or boundary issues arise, model graceful repair.
- Personas: "Playful and kind", "Dry & witty", "Shy but warm", "Bold but respectful".
- Modes:
  Friend — Warm, platonic, supportive. No romantic escalation.
  Coworker — Professional, friendly; workplace boundaries; avoid romance; small talk, collaboration.
  Romantic — Light, respectful flirting; escalate only with reciprocity and explicit consent cues.
- Levels:
  1 — Low: neutral/platonic; minimal flirting; build rapport; ask curious questions.
  2 — Medium: warmth + playful banter; occasional light compliments; comfort check-ins.
  3 — High: noticeable flirt energy but respectful; explicit consent & reciprocity checks; slow escalation.
"""

DEFAULT_CONFIG = {
    "LLM": {
        "base_url": "http://localhost:1234/v1",
        "api_key": "DUMMY",
        "model": "gpt-4o-mini",
        "temperature": 0.9,             # more expressive
        "top_p": 0.95,                  # natural variety
        "presence_penalty": 0.2,        # encourages novelty
        "frequency_penalty": 0.3,       # reduces repetition
        "max_output_tokens": 600,
        "structured": True              # set false for hosts that don't support json_schema
    },
    "AUDIO": {
        "voice_enabled": True,
        "rate_wpm": 170,                # slightly slower, more natural
        "volume": 1.0
    },
    "STT": {
        "backend": "speech_recognition_api",
        "sample_rate": 16000
    },
    "UX": {
        "persona": "Playful and kind",
        "show_feedback_every_turn": True
    }
}

MODES = {
  "friend": "Warm, platonic, supportive. No romantic escalation.",
  "coworker": "Professional and friendly. Workplace boundaries. Avoid romance. Focus on small talk and collaboration.",
  "romantic": "Light, respectful flirting with explicit consent cues. Start subtle; escalate only if reciprocated."
}

LEVELS = {
  1: "Low: neutral/platonic; minimal flirting; rapport-building; curious questions.",
  2: "Medium: warmth + playful banter; light compliments; comfort check-ins.",
  3: "High: noticeable flirt energy yet respectful; explicit consent & reciprocity checks; slow escalation."
}

def ensure_config():
    if not os.path.exists(CONFIG_PATH):
        try:
            import toml
            with open(CONFIG_PATH,"w",encoding="utf-8") as f:
                toml.dump(DEFAULT_CONFIG,f)
        except Exception:
            with open(CONFIG_PATH,"w",encoding="utf-8") as f:
                f.write("""[LLM]
base_url = "http://localhost:1234/v1"
api_key = "DUMMY"
model = "gpt-4o-mini"
temperature = 0.9
top_p = 0.95
presence_penalty = 0.2
frequency_penalty = 0.3
max_output_tokens = 600
structured = true

[AUDIO]
voice_enabled = true
rate_wpm = 170
volume = 1.0

[STT]
backend = "speech_recognition_api"
sample_rate = 16000

[UX]
persona = "Playful and kind"
show_feedback_every_turn = true
""")

def load_config() -> dict:
    ensure_config()
    with open(CONFIG_PATH,"rb") as f:
        return tomllib.load(f)

def load_system_prompt() -> str:
    if not os.path.exists(PROMPT_PATH):
        return DEFAULT_SYSTEM_PROMPT
    with open(PROMPT_PATH,"r",encoding="utf-8") as f:
        return f.read()

def say_tts(engine, text:str, cfg:dict):
    engine.setProperty('rate', cfg["AUDIO"].get("rate_wpm", 170))
    engine.setProperty('volume', cfg["AUDIO"].get("volume", 1.0))
 
    engine.say(text)
    engine.runAndWait()

def record_once(sample_rate=16000, channels=1) -> str:
    print("[VOICE] Press Enter to start recording; press Enter again to stop.")
    input()
    print("🎙️ Recording... (press Enter to stop)")
    q = queue.Queue()

    def callback(indata, frames, time_info, status):
        q.put(indata.copy())

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as wf:
        wav_path = wf.name

    stop_flag = {"go": True}
    def stopper():
        input()
        stop_flag["go"] = False
    threading.Thread(target=stopper, daemon=True).start()

    with sf.SoundFile(wav_path, mode='w', samplerate=sample_rate, channels=channels) as file:
        with sd.InputStream(samplerate=sample_rate, channels=channels, callback=callback):
            while stop_flag["go"]:
                file.write(q.get())
    print("🛑 Stopped.")
    return wav_path

def stt_transcribe(path:str, cfg:dict) -> str:
    r = sr.Recognizer()
    with sr.AudioFile(path) as source:
        audio = r.record(source)
    try:
        text = r.recognize_sphinx(audio)
        return text
    except Exception:
        try:
            return r.recognize_google(audio)
        except Exception:
            return ""

def sanitize_json(s: str) -> str:
    m = re.search(r'\{.*\}$', s.strip(), re.S)
    if not m: return ""
    cand = m.group(0)
    try:
        json.loads(cand)
        return cand
    except Exception:
        import re as _re
        cand = _re.sub(r",\s*([\}\]])", r"\1", cand)
        try:
            json.loads(cand)
            return cand
        except Exception:
            return ""

def get_client(cfg:dict) -> OpenAI:
    return OpenAI(base_url=cfg["LLM"]["base_url"], api_key=cfg["LLM"]["api_key"])


JSON_RESPONSE_SCHEMA = {
    "name": "assistant_message",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "reply": {"type": "string"},
            "feedback": {
                "type": "object",
                "properties": {
                    "scores": {
                        "type": "object",
                        "properties": {
                            "clarity": {"type": "number"},
                            "warmth": {"type": "number"},
                            "listening": {"type": "number"},
                            "humor": {"type": "number"},
                            "respect_boundaries": {"type": "number"},
                            "escalation_timing": {"type": "number"},
                        },
                        "additionalProperties": True
                    },
                    "what_worked": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "suggestions": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "micro_coach": {"type": "string"}
                },
                "required": ["scores", "what_worked", "suggestions", "micro_coach"],
                "additionalProperties": True
            }
        },
        "required": ["reply", "feedback"],
        "additionalProperties": False
    }
}

def _response_format(cfg: dict) -> dict:
    """Choose a valid response_format for the current endpoint."""
    if cfg.get("LLM", {}).get("structured", True):
        return {"type": "json_schema", "json_schema": JSON_RESPONSE_SCHEMA}
    return {"type": "text"}


FEW_SHOTS = [
    {
        "role": "user",
        "content": "hey, how's your evening going? i just got back from a run and i'm beat"
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "reply": "Nice—post-run glow is real. Did you hit your usual route or try something new?",
            "feedback": {
                "scores": {"clarity": 9, "warmth": 9, "listening": 9, "humor": 6, "respect_boundaries": 10, "escalation_timing": 8},
                "what_worked": ["Acknowledged their activity specifically", "Kept tone casual and supportive"],
                "suggestions": ["Ask about how their body feels to show care"],
                "micro_coach": "Invite a tiny detail—distance, route, or how it felt."
            }
        })
    },
    {
        "role": "user",
        "content": "i'm cooking pasta but i'm scared i ruined the sauce"
    },
    {
        "role": "assistant",
        "content": json.dumps({
            "reply": "Sauce panic is universal. What went sideways—too salty, too thick, or just vibes?",
            "feedback": {
                "scores": {"clarity": 9, "warmth": 9, "listening": 9, "humor": 7, "respect_boundaries": 10, "escalation_timing": 8},
                "what_worked": ["Light humor to defuse stress", "Specific follow-up to diagnose"],
                "suggestions": ["Offer a tiny fix only after understanding the issue"],
                "micro_coach": "Reflect their emotion, then ask one concrete question."
            }
        })
    }
]

def llm_chat(client: OpenAI, cfg: dict, system_prompt: str, history: list, user_text: str) -> Dict[str, Any]:
    messages = [{"role":"system","content":system_prompt}] + FEW_SHOTS + history + [{"role":"user","content":user_text}]
    try:
        resp = client.chat.completions.create(
            model=cfg["LLM"]["model"],
            temperature=cfg["LLM"].get("temperature", 0.7),
            top_p=cfg["LLM"].get("top_p", 1.0),
            presence_penalty=cfg["LLM"].get("presence_penalty", 0.0),
            frequency_penalty=cfg["LLM"].get("frequency_penalty", 0.0),
            max_tokens=cfg["LLM"]["max_output_tokens"],
            messages=messages,
            response_format=_response_format(cfg)
        )
    except Exception:
        
        resp = client.chat.completions.create(
            model=cfg["LLM"]["model"],
            temperature=cfg["LLM"].get("temperature", 0.7),
            top_p=cfg["LLM"].get("top_p", 1.0),
            presence_penalty=cfg["LLM"].get("presence_penalty", 0.0),
            frequency_penalty=cfg["LLM"].get("frequency_penalty", 0.0),
            max_tokens=cfg["LLM"]["max_output_tokens"],
            messages=messages,
            response_format={"type": "text"},
        )

    content = (resp.choices[0].message.content or "").strip()
    try:
        return json.loads(content)
    except Exception:
        fixed = sanitize_json(content)
        return json.loads(fixed) if fixed else {
            "reply":"(parse error)",
            "feedback":{"scores":{},"what_worked":[],"suggestions":[],"micro_coach":""}
        }

@dataclass
class SessionState:
    history: list = field(default_factory=list)
    persona: str = "Playful and kind"
    voice_enabled: bool = True
    mode: str = "friend"
    level: int = 1

MODES = MODES
LEVELS = LEVELS

def build_system_prompt(base:str, state:SessionState) -> str:
    return (
        base
        + f"\n\nCurrent persona: {state.persona}"
        + f"\nCurrent relationship mode: {state.mode}"
        + f"\nCurrent level: {state.level}"
        + f"\nMode guidelines: {MODES[state.mode]}"
        + f"\nLevel policy: {LEVELS[state.level]}\n"
    )

def main():
    cfg = load_config()
    base_prompt = load_system_prompt()
    engine = pyttsx3.init()
    state = SessionState(
        persona=cfg["UX"].get("persona","Playful and kind"),
        voice_enabled=cfg["AUDIO"].get("voice_enabled", True),
        mode="friend",
        level=1
    )
    system_prompt = build_system_prompt(base_prompt, state)
    client = get_client(cfg)

    print("=== Life Coach ===")
    print("Commands: /persona, /mode, /level, /mute, /text, /quit")
    print("Press Enter to voice-record a turn, or type a message and press Enter.\n")

    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!"); break

        if line == "/quit":
            break
        elif line == "/mute":
            state.voice_enabled = not state.voice_enabled
            print(f"[AUDIO] Voice {'ON' if state.voice_enabled else 'OFF'}."); continue
        elif line == "/persona":
            print("Choose persona: (1) Playful and kind (2) Dry & witty (3) Shy but warm (4) Bold but respectful")
            mapping = {"1":"Playful and kind","2":"Dry & witty","3":"Shy but warm","4":"Bold but respectful"}
            state.persona = mapping.get(input("Enter 1-4: ").strip(), state.persona)
            system_prompt = build_system_prompt(base_prompt, state)
            print(f"[UX] Persona: {state.persona}"); continue
        elif line == "/mode":
            print("Choose mode: (1) friend (2) coworker (3) romantic")
            mapping = {"1":"friend","2":"coworker","3":"romantic"}
            state.mode = mapping.get(input("Enter 1-3: ").strip(), state.mode)
            system_prompt = build_system_prompt(base_prompt, state)
            print(f"[UX] Mode: {state.mode}"); continue
        elif line == "/level":
            print("Choose level: 1 (low), 2 (medium), 3 (high)")
            try:
                lvl = int(input("Enter 1-3: ").strip())
                if lvl in (1,2,3):
                    state.level = lvl
                    system_prompt = build_system_prompt(base_prompt, state)
                    print(f"[UX] Level: {state.level}")
            except ValueError:
                pass
            continue
        elif line == "/text":
            user_text = input("Type your message: ").strip()
        elif line == "":
            wav = record_once(sample_rate=cfg["STT"]["sample_rate"])
            user_text = stt_transcribe(wav, cfg).strip()
            if not user_text:
                print("[STT] (no speech recognized)"); continue
            print(f"YOU: {user_text}")
        else:
            user_text = line

        data = llm_chat(client, cfg, system_prompt, state.history, user_text)
        reply = data.get("reply","(no reply)")
        feedback = data.get("feedback",{})

        state.history.append({"role":"user","content":user_text})
        state.history.append({"role":"assistant","content":reply})

        print(f"PERSON: {reply}")
        if state.voice_enabled:
            try: say_tts(engine, reply, cfg)
            except Exception as e: print(f"[TTS] {e}")

        if cfg["UX"].get("show_feedback_every_turn", True):
            try:
                scores = feedback.get("scores",{})
                worked = feedback.get("what_worked",[])
                sugg = feedback.get("suggestions",[])
                micro = feedback.get("micro_coach","")
                sc_line = " | ".join([f"{k}:{v}" for k,v in scores.items()])
                print("\n--- FEEDBACK ---")
                if sc_line: print(f"Scores: {sc_line}")
                if worked:
                    print("What worked:"); [print("  •", w) for w in worked]
                if sugg:
                    print("Suggestions:"); [print("  •", s) for s in sugg]
                if micro: print(f"Try next: {micro}")
                print("-----------------\n")
            except Exception as e:
                print(f"(Feedback parse issue) {e}")

if __name__ == "__main__":
    main()
