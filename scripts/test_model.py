import requests

print("Testing qwen3:4b JSON mode...")
r = requests.post("http://localhost:11434/api/chat", json={
    "model": "qwen3:4b",
    "stream": False,
    "format": "json",
    "options": {"num_ctx": 512, "num_gpu": 99},
    "messages": [{"role": "user", "content": "/nothink\nOutput this JSON: {\"status\": \"ok\", \"ready\": true}"}]
}, timeout=90)

print("Status:", r.status_code)
if r.status_code == 200:
    content = r.json()["message"]["content"]
    print("Response:", content)
else:
    print("Error:", r.text)


# ── Endpoint tests ────────────────────────────
# Run individually to diagnose specific issues:
#
# 1. Check Ollama is alive + list installed models:
#    python -c "import requests; print(requests.get('http://localhost:11434/api/tags').json())"
#
# 2. Check what's loaded in VRAM right now:
#    python -c "import requests; print(requests.get('http://localhost:11434/api/ps').json())"
#
# 3. Evict all models from VRAM:
#    python -c "import requests; [requests.post('http://localhost:11434/api/generate', json={'model':m,'keep_alive':0}) for m in ['qwen3:4b','nomic-embed-text','smollm2:135m']]"
#
# 4. Test embed endpoint:
#    python -c "import requests; r=requests.post('http://localhost:11434/api/embed', json={'model':'nomic-embed-text','input':'test'}); print(r.status_code, len(r.json()['embeddings'][0]), 'dims')"
#
# 5. Test chat (no JSON mode):
#    Save as .py and run — PowerShell mangles inline quotes on multiline
#
# 6. Full test suite:
#    python scripts/test_model.py