# Fine-tune (LoRA) on a Cloud GPU (RunPod example)

> Fine-tuning on a Mac CPU is very slow. Use a GPU provider like RunPod/Lambda/Colab.
> Below is a **RunPod** outline.

## 0) Prepare your Hugging Face auth
- Create an HF account and accept the Llama license (if using Llama).
- Create an Access Token (Settings → Access Tokens).

## 1) Launch a RunPod template
- Choose a CUDA pod with **24GB+ VRAM** (e.g., A5000/A6000 or 2x L4).
- Start a template with PyTorch & Python 3.10+.

## 2) On the pod — setup
```bash
git clone <your repo or copy this 'model/' folder contents>
cd model
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install "torch>=2.3" "accelerate>=0.31" "transformers>=4.43" datasets peft bitsandbytes trl
huggingface-cli login   # paste your HF token
```

## 3) Add more training data
- Edit `model/datasets/flirtcoach_train.jsonl` (aim for 500–2000 examples).

## 4) Train with Axolotl (LoRA)
```bash
axolotl train axolotl_config.yaml
```
- Outputs in `model/outputs/flirtcoach-lora`.

## 5) (Optional) Merge LoRA to a full model
```bash
axolotl merge-lora --base-model meta-llama/Meta-Llama-3.1-8B-Instruct \
  --adapter model/outputs/flirtcoach-lora \
  --out-dir model/outputs/flirtcoach-merged
```

## 6) Serve locally or on the pod
### Serve on the pod (for a quick test)
```bash
bash serve_vllm.sh model/outputs/flirtcoach-merged
```
- Endpoint will be `http://<pod-host>:8000/v1`

### Serve on your Mac
- Download `model/outputs/flirtcoach-merged/` to your Mac.
- Install vLLM locally (may be CPU-only/slow) or use LM Studio with a GGUF quant.
- If vLLM works:
```bash
cd model
bash serve_vllm.sh outputs/flirtcoach-merged
```
- Then set `device/config.toml`:
```toml
[LLM]
base_url = "http://localhost:8000/v1"
api_key = "not-used"
model = "flirtcoach-merged"
```

## 7) Point the device to your model
Edit `device/config.toml` as above, then run `python3 device/app.py` from the repo root or inside `device/`.
