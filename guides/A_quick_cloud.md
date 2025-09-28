# Quick Start — Use OpenAI (no fine-tune)

1) Open the `device/` folder in VSCode.
2) Terminal:
```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.toml config.toml
```
3) Edit `config.toml`:
```toml
[LLM]
base_url = "https://api.openai.com/v1"
api_key = "YOUR_OPENAI_KEY"
model = "gpt-4o-mini"
```
4) Run:
```bash
python3 app.py
```
- Press Enter to record (uses your **microphone**).
- It speaks the reply via your **speakers** (pyttsx3).
- Use `/mode`, `/level`, `/persona` to change behavior.
