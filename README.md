# D&D Engine — Local LLM + RAG

A Dungeons & Dragons session engine powered by local models via Ollama,
with a persistent RAG memory system for world state, NPCs, and session history.

## Architecture

```
scripts/play.py              ← Game loop (you run this)
│
├── agents/dm_orchestrator.py  ← DM agent: context assembly + LLM calls
│   ├── build_system_prompt()  ← Injects world state + RAG into context
│   ├── process_turn()         ← Full pipeline per player action
│   └── generate_summary()     ← Rolling memory compression (fast model)
│
├── rag/engine.py              ← Vector store interface
│   ├── embed()                ← nomic-embed-text via Ollama
│   ├── retrieve_for_turn()    ← Smart multi-collection retrieval
│   └── ingest_*()             ← Add world data, NPCs, turns
│
└── core/
    ├── models.py              ← Pydantic game state models
    └── session.py             ← Save/load world state

data/
├── chroma_db/                 ← Vector store (auto-created)
├── sessions/                  ← Saved world states (JSON)
├── world/                     ← Your raw lore files (optional)
└── npcs/                      ← Your raw NPC files (optional)
```

## Setup

### 1. Install Conda environment

```bash
conda env create -f environment.yml
conda activate dnd-engine
```

### 2. Install and start Ollama

Download from https://ollama.com — then in a **separate terminal**:

```bash
ollama serve
```

Keep this running. It's your local model server.

### 3. Run setup script (pulls models + verifies everything)

```bash
cd dnd_engine
python scripts/setup.py
```

This will pull:
- `qwen2.5:7b-instruct-q4_K_M` (~4.5 GB) — main DM model
- `phi3.5:3.8b-mini-instruct-q4_K_M` (~2.2 GB) — fast summarizer
- `nomic-embed-text` (~270 MB) — embeddings

**First run takes time** depending on your internet speed.

### 4. Ingest your world

Edit `scripts/ingest_world.py` with your campaign's lore, NPCs, and rules, then:

```bash
python scripts/ingest_world.py
```

### 5. Play

```bash
python scripts/play.py
```

---

## In-Game Commands

| Command | Effect |
|---|---|
| `/save` | Save session to disk |
| `/state` | Print full world state JSON |
| `/move <location>` | Move party to new location |
| `/flag <key>=<true/false>` | Set a world narrative flag |
| `/quit` | Save and exit |

---

## Tuning for Your Hardware (RTX 3050 Ti, 4GB VRAM)

In `agents/dm_orchestrator.py`, `call_ollama()`:

```python
"num_gpu": 35,   # layers on GPU — reduce if you get OOM errors
"num_ctx": 4096, # context window — reduce to 2048 if slow
```

In `config/settings.yaml`:
```yaml
top_k: 3         # reduce from 5 if context is too large
recent_turns: 4  # reduce if hitting context limits
```

---

## Extending the System

**Add more agents:**
- `agents/npc_agent.py` — dedicated NPC voice generator using fast model
- `agents/combat_agent.py` — handles dice roll resolution + combat narration
- `agents/loot_agent.py` — generates contextual loot/rewards

**Add more data sources:**
- Drop `.txt` files in `data/world/` and add a bulk ingest loop
- Connect to a D&D 5e rules API for comprehensive spell/item lookup

**Swap models:**
- Replace `qwen2.5:7b` with any Ollama-compatible model
- For better quality (if you upgrade VRAM): `llama3.1:8b` or `mistral:7b`
