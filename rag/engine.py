# rag/engine.py
# ─────────────────────────────────────────────
# RAG Engine — new schema matching handoff spec
# 4-step retrieval: story_state → location → entities → history
# Archetypes, tags, interaction_log, GPU-forced embedder
# ─────────────────────────────────────────────

import yaml
import json
import chromadb
import requests
from pathlib import Path
from typing import Optional
from datetime import datetime
import sys, os

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from core.models import NPC, Turn

# ── Config ────────────────────────────────────
with open("config/settings.yaml") as f:
    CFG = yaml.safe_load(f)

with open(CFG["tags"]["file"]) as f:
    TAG_DATA = yaml.safe_load(f)
    TAGS = {t["name"]: t for t in TAG_DATA["tags"]}

OLLAMA_URL   = CFG["ollama"]["base_url"]
EMBED_MODEL  = CFG["models"]["embedder"]
EMBED_OPTS   = CFG["ollama_options"]["embedder"]
CHROMA_PATH  = CFG["rag"]["chroma_path"]
TOP_K        = CFG["rag"]["top_k"]
COLS         = CFG["collections"]


# ── GPU-forced embedding ──────────────────────

def _evict_chat_models():
    """Evict chat models from VRAM before embedding to free memory."""
    with open("config/settings.yaml") as _f:
        import yaml as _yaml
        _cfg = _yaml.safe_load(_f)
    for key in ["dm_orchestrator", "fast_agent"]:
        model = _cfg["models"].get(key, "")
        if model and model != EMBED_MODEL:
            try:
                requests.post(f"{OLLAMA_URL}/api/generate",
                              json={"model": model, "keep_alive": 0},
                              timeout=5)
            except Exception:
                pass


def embed(text: str) -> list[float]:
    """
    Embed via Ollama with GPU forced on.
    Evicts chat models first to free VRAM, then embeds.
    Tries both API endpoints for compatibility.
    """
    payload_base = {
        "model": EMBED_MODEL,
        "options": {
            "num_gpu": EMBED_OPTS.get("num_gpu", 99),
            "num_thread": EMBED_OPTS.get("num_thread", 2),
        }
    }

    for attempt in range(2):
        for endpoint, input_key, result_key in [
            ("/api/embed",      "input",  "embeddings"),
            ("/api/embeddings", "prompt", "embedding"),
        ]:
            try:
                payload = {**payload_base, input_key: text}
                resp = requests.post(
                    f"{OLLAMA_URL}{endpoint}",
                    json=payload,
                    timeout=60
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if result_key == "embeddings":
                        return data["embeddings"][0]
                    return data["embedding"]
            except requests.Timeout:
                continue
            except Exception:
                continue

        # First attempt failed — evict chat models and retry once
        if attempt == 0:
            print("[RAG] Embed failed — evicting chat models from VRAM and retrying...")
            _evict_chat_models()
            import time; time.sleep(3)

    raise RuntimeError("[RAG] Embedding failed after VRAM eviction. Check Ollama + nomic-embed-text.")


# ── ChromaDB ──────────────────────────────────

def get_client():
    Path(CHROMA_PATH).mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=CHROMA_PATH)

def get_collection(name: str):
    return get_client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"}
    )


# ── Tag resolution ────────────────────────────

def resolve_tags(tag_names: list[str]) -> list[str]:
    """Convert tag names to their effect_description strings."""
    effects = []
    for name in tag_names:
        if name in TAGS:
            effects.append(f"[{name}] {TAGS[name]['effect_description']}")
        else:
            effects.append(f"[{name}]")
    return effects


# ── Ingestion ─────────────────────────────────

def build_embed_text(*parts) -> str:
    """Concatenate non-empty parts for embedding — matches handoff spec."""
    return " ".join(p for p in parts if p and str(p).strip())


def ingest_world_lore(title: str, content: str, tags: list[str] = []):
    col = get_collection(COLS["world_lore"])
    embed_text = build_embed_text(title, " ".join(tags), content[:300])
    col.upsert(
        ids=[f"lore_{title.lower().replace(' ','_')[:60]}"],
        embeddings=[embed(embed_text)],
        documents=[content],
        metadatas=[{"title": title, "tags": ",".join(tags), "type": "lore"}]
    )
    print(f"[RAG] Lore: {title}")


def ingest_archetype(name: str, tier: str, notes: str, tags: list[str] = [],
                     atk: int = 3, defense: int = 3, hp_base: int = 10,
                     ability_score: int = 3):
    """
    Ingest an NPC archetype template.
    One archetype row replaces dozens of identical NPC records.
    """
    col = get_collection(COLS["archetypes"])
    embed_text = build_embed_text(name, tier, " ".join(tags), notes)
    col.upsert(
        ids=[f"archetype_{name.lower().replace(' ','_')}"],
        embeddings=[embed(embed_text)],
        documents=[notes],
        metadatas={
            "name": name,
            "tier": tier,           # minion | mid | boss
            "atk": atk,
            "defense": defense,
            "hp_base": hp_base,
            "ability_score": ability_score,
            "tags": ",".join(tags),
        }
    )
    print(f"[RAG] Archetype: {name} ({tier})")


def ingest_npc(npc: NPC, archetype_name: str = ""):
    """
    Ingest an individual NPC — stores overrides only.
    Archetype defaults are merged at retrieval time.
    """
    col = get_collection(COLS["npcs"])
    embed_text = build_embed_text(
        npc.name, archetype_name, npc.role,
        npc.location, npc.personality,
        " ".join(npc.secrets[:1])   # only first secret in embed, keep it subtle
    )
    col.upsert(
        ids=[f"npc_{npc.name.lower().replace(' ','_')}"],
        embeddings=[embed(embed_text)],
        documents=[npc.personality],
        metadatas={
            "name":         npc.name,
            "race":         npc.race,
            "role":         npc.role,
            "location":     npc.location,
            "relationship": npc.relationship.value,
            "archetype":    archetype_name,
            "alive":        "true",
            "secrets":      "||".join(npc.secrets),
            "tags":         "",
        }
    )
    print(f"[RAG] NPC: {npc.name}")


def ingest_interaction(session_id: str, turn: int, location: str,
                       outcome: str, summary: str, tags: list[str] = [],
                       actor_names: list[str] = []):
    """
    Log an interaction outcome — not dialogue, just what changed.
    Replaces the old session_logs collection.
    """
    col = get_collection(COLS["interaction_log"])
    embed_text = build_embed_text(outcome, location, " ".join(tags), summary[:200])
    col.upsert(
        ids=[f"interaction_{session_id}_{turn}"],
        embeddings=[embed(embed_text)],
        documents=[summary],
        metadatas={
            "session_id": session_id,
            "turn":       turn,
            "location":   location,
            "outcome":    outcome,
            "actors":     ",".join(actor_names),
            "tags":       ",".join(tags),
            "timestamp":  str(datetime.now()),
        }
    )


def ingest_rules(section: str, content: str):
    col = get_collection(COLS["rules"])
    col.upsert(
        ids=[f"rule_{section.lower().replace(' ','_')}"],
        embeddings=[embed(content)],
        documents=[content],
        metadatas=[{"section": section, "type": "rule"}]
    )
    print(f"[RAG] Rule: {section}")


# ── Story State (always fetched, never vector searched) ───

STORY_STATE_DIR = Path("data/sessions")

def save_story_state(session_id: str, summary: str,
                     open_threads: list[str], session_n: int,
                     tentative_plans: list[str] = []):
    """Persist story state as JSON — always loaded first, no vector search."""
    STORY_STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STORY_STATE_DIR / f"{session_id}_story_state.json"
    data = {
        "session_id":      session_id,
        "session_n":       session_n,
        "summary":         summary,
        "open_threads":    open_threads,
        "tentative_plans": tentative_plans,
        "updated_at":      str(datetime.now()),
    }
    path.write_text(json.dumps(data, indent=2))


def load_story_state(session_id: str) -> dict:
    """Load latest story state — returns empty dict if none exists yet."""
    path = STORY_STATE_DIR / f"{session_id}_story_state.json"
    if path.exists():
        return json.loads(path.read_text())
    return {
        "session_n":       0,
        "summary":         "The adventure is just beginning.",
        "open_threads":    [],
        "tentative_plans": [],
    }


# ── Archetype merge ───────────────────────────

def get_archetype(name: str) -> Optional[dict]:
    """Fetch an archetype by name for merging with NPC data."""
    if not name:
        return None
    try:
        col = get_collection(COLS["archetypes"])
        results = col.get(
            ids=[f"archetype_{name.lower().replace(' ','_')}"],
            include=["documents", "metadatas"]
        )
        if results["ids"]:
            return results["metadatas"][0]
    except Exception:
        pass
    return None


def merge_npc_with_archetype(npc_meta: dict, npc_doc: str) -> str:
    """
    Merge archetype defaults onto NPC overrides.
    Returns a formatted string for prompt injection.
    """
    arch = get_archetype(npc_meta.get("archetype", ""))
    
    # Base from archetype, override with NPC-specific
    atk    = npc_meta.get("atk") or (arch.get("atk", "?")    if arch else "?")
    defense= npc_meta.get("def") or (arch.get("defense", "?") if arch else "?")
    hp     = npc_meta.get("hp")  or (arch.get("hp_base", "?") if arch else "?")
    tier   = arch.get("tier", "unknown") if arch else "unknown"

    # Union tags from both archetype and NPC
    arch_tags = arch.get("tags", "").split(",") if arch else []
    npc_tags  = npc_meta.get("tags", "").split(",")
    all_tags  = [t for t in set(arch_tags + npc_tags) if t]
    tag_effects = resolve_tags(all_tags)

    secrets = [s for s in npc_meta.get("secrets", "").split("||") if s]

    lines = [
        f"NPC: {npc_meta['name']} ({npc_meta.get('race','?')} {npc_meta.get('role','?')})",
        f"Tier: {tier} | ATK: {atk} | DEF: {defense} | HP: {hp}",
        f"Location: {npc_meta.get('location','?')} | Relationship: {npc_meta.get('relationship','?')}",
        f"Personality: {npc_doc}",
    ]
    if secrets:
        lines.append(f"DM secrets: {'; '.join(secrets)}")
    if tag_effects:
        lines.append(f"Active tags: {' | '.join(tag_effects)}")

    return "\n".join(lines)


# ── 4-Step Retrieval ──────────────────────────

def retrieve(query: str, collection_name: str,
             top_k: int = TOP_K, where: Optional[dict] = None) -> list[tuple]:
    """Returns list of (document, metadata) tuples."""
    try:
        col = get_collection(collection_name)
        count = col.count()
        if count == 0:
            return []
        kwargs = {
            "query_embeddings": [embed(query)],
            "n_results": min(top_k, count),
            "include": ["documents", "metadatas"],
        }
        if where:
            kwargs["where"] = where
        results = col.query(**kwargs)
        docs  = results["documents"][0] if results["documents"] else []
        metas = results["metadatas"][0]  if results["metadatas"]  else []
        return list(zip(docs, metas))
    except Exception as e:
        print(f"[RAG] Retrieve error ({collection_name}): {e}")
        return []


def retrieve_for_turn(player_input: str, world_state) -> dict:
    """
    4-step retrieval matching handoff spec:
    1. Story state   — always loaded, no vector search
    2. Location tags — resolved from world state
    3. Entities      — NPCs merged with archetypes
    4. History       — interaction log outcomes
    """

    # ── Step 1: Story state (always first) ───
    story = load_story_state(world_state.session_id)

    # ── Step 2: Location tag effects ─────────
    location_tags = world_state.world_flags.get("location_tags", [])
    location_effects = resolve_tags(location_tags)

    # ── Step 3: Entity vectors ────────────────
    entity_query = f"{player_input} {world_state.current_location}"

    # NPCs — merge with archetypes
    npc_results = retrieve(entity_query, COLS["npcs"], top_k=3,
                           where={"alive": "true"} if False else None)
    merged_npcs = []
    for doc, meta in npc_results:
        merged_npcs.append(merge_npc_with_archetype(meta, doc))

    # Archetypes relevant to scene (enemies, creatures)
    arch_results = retrieve(entity_query, COLS["archetypes"], top_k=2)
    archetypes = [doc for doc, _ in arch_results]

    # World lore
    lore_results = retrieve(player_input, COLS["world_lore"], top_k=3)
    lore = [doc for doc, _ in lore_results]

    # ── Step 4: Interaction history ───────────
    history_results = retrieve(player_input, COLS["interaction_log"], top_k=3)
    history = [doc for doc, meta in history_results]

    # ── Rules (conditional) ───────────────────
    mechanic_kw = ["attack","roll","check","save","cast","skill",
                   "initiative","damage","spell","ability","contest",
                   "stealth","perception","persuasion","intimidation"]
    rules = []
    if any(kw in player_input.lower() for kw in mechanic_kw):
        rule_results = retrieve(player_input, COLS["rules"], top_k=2)
        rules = [doc for doc, _ in rule_results]

    return {
        "story":            story,
        "location_effects": location_effects,
        "npcs":             merged_npcs,
        "archetypes":       archetypes,
        "lore":             lore,
        "history":          history,
        "rules":            rules,
    }


def format_rag_context(chunks: dict) -> str:
    """Assemble retrieved chunks into the DM prompt block. Target <1200 tokens."""
    sections = []

    # Story state — always first
    story = chunks.get("story", {})
    if story.get("summary"):
        threads = story.get("open_threads", [])
        s = f"## Story So Far (Session {story.get('session_n',0)})\n{story['summary']}"
        if threads:
            s += "\n\nOpen threads:\n" + "\n".join(f"• {t}" for t in threads)
        sections.append(s)

    # Location effects from tags
    if chunks.get("location_effects"):
        sections.append("## Location Effects\n" + "\n".join(chunks["location_effects"]))

    # NPCs (fully merged)
    if chunks.get("npcs"):
        sections.append("## NPCs in Scene\n" + "\n\n".join(chunks["npcs"]))

    # Archetypes (creature templates)
    if chunks.get("archetypes"):
        sections.append("## Creature Templates\n" + "\n---\n".join(chunks["archetypes"]))

    # World lore
    if chunks.get("lore"):
        sections.append("## World Lore\n" + "\n---\n".join(chunks["lore"]))

    # Recent history
    if chunks.get("history"):
        sections.append("## Recent History\n" + "\n---\n".join(chunks["history"]))

    # Rules (only when triggered)
    if chunks.get("rules"):
        sections.append("## Relevant Rules\n" + "\n---\n".join(chunks["rules"]))

    return "\n\n".join(sections) if sections else "No context retrieved."