#!/usr/bin/env python3
# scripts/setup.py
# ─────────────────────────────────────────────
# One-time setup script
# Run this after creating your conda env
# ─────────────────────────────────────────────

import subprocess
import sys
import time
import requests

# ── Models to pull ────────────────────────────
# Load models from config instead of hardcoding
import yaml as _yaml
with open("config/settings.yaml") as _f:
    _cfg = _yaml.safe_load(_f)
_m = _cfg["models"]
MODELS = list({_m["dm_orchestrator"], _m["fast_agent"], _m["embedder"],
               _m.get("cpu_extractor","")}.difference({""})  )

OLLAMA_URL = "http://localhost:11434"


def check_ollama_running() -> bool:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def pull_model(model: str):
    print(f"\n[Setup] Pulling model: {model}")
    print("  (This may take a while on first run — model files are large)\n")
    result = subprocess.run(
        ["ollama", "pull", model],
        capture_output=False   # show progress live
    )
    if result.returncode != 0:
        print(f"  [!] Failed to pull {model}")
    else:
        print(f"  [✓] {model} ready")


def verify_embed():
    print("\n[Setup] Testing embedding endpoint...")
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/embed",
            json={"model": "nomic-embed-text", "input": "test embedding"},
            timeout=30
        )
        if resp.status_code == 200:
            dims = len(resp.json()["embeddings"][0])
            print(f"  [✓] Embeddings working — {dims} dimensions")
        else:
            print(f"  [!] Embed failed: {resp.status_code}")
    except Exception as e:
        print(f"  [!] Embed error: {e}")


def verify_chat(model: str):
    print(f"\n[Setup] Testing chat with {model}...")
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": "Say only: READY"}],
                "stream": False
            },
            timeout=60
        )
        if resp.status_code == 200:
            reply = resp.json()["message"]["content"]
            print(f"  [✓] Model response: {reply.strip()}")
        else:
            print(f"  [!] Chat failed: {resp.status_code}")
    except Exception as e:
        print(f"  [!] Chat error: {e}")


def setup_chroma():
    print("\n[Setup] Initializing ChromaDB collections...")
    import sys
    sys.path.insert(0, ".")
    from rag.engine import get_collection
    import yaml
    with open("config/settings.yaml") as f:
        cfg = yaml.safe_load(f)
    for name, col_id in cfg["collections"].items():
        if not isinstance(col_id, str) or col_id.startswith("./"):
            continue  # skip non-collection entries
        col = get_collection(col_id)
        print(f"  [✓] Collection ready: {col_id} ({col.count()} docs)")


def main():
    print("=" * 50)
    print("  D&D Engine — Local Setup")
    print("=" * 50)

    # 1. Check Ollama
    print("\n[1/4] Checking Ollama...")
    if not check_ollama_running():
        print("  [!] Ollama is not running.")
        print("  Start it with: ollama serve")
        print("  (in a separate terminal, keep it running)")
        sys.exit(1)
    print("  [✓] Ollama is running")

    # 2. Pull models
    print("\n[2/4] Pulling models (skip if already downloaded)...")
    for model in MODELS:
        pull_model(model)

    # 3. Verify models
    print("\n[3/4] Verifying models...")
    verify_embed()
    verify_chat(_m["dm_orchestrator"])

    # 4. Init ChromaDB
    print("\n[4/4] Setting up vector store...")
    setup_chroma()

    print("\n" + "=" * 50)
    print("  Setup complete! Run: python scripts/ingest_world.py")
    print("  Then start the game: python scripts/play.py")
    print("=" * 50)


if __name__ == "__main__":
    main()
