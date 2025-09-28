# Local — LM Studio (no fine-tune required)

LM Studio can expose an OpenAI-compatible endpoint.

1) Install LM Studio: https://lmstudio.ai/
2) Download a small instruct model (e.g., Hermes 2 Pro Mistral 7B, Llama-3 Instruct 8B).
3) Click **Server** → **Start Server** (copy the base URL it shows, e.g., http://localhost:1234/v1).
4) Open `device/config.toml` and set:
```toml
[LLM]
base_url = "http://localhost:1234/v1"
api_key = "DUMMY"
model = "The model name LM Studio shows"
```
5) In `device/` run:
```bash
python3 app.py
```
