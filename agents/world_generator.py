# agents/world_generator.py
# ─────────────────────────────────────────────
# World Generator — one-time setup agent
# Takes user's fantasy genre/tone preferences,
# generates a full campaign world via LLM,
# then ingests everything into RAG automatically
# ─────────────────────────────────────────────

import json
import yaml
import requests
import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from core.models import NPC, NPCRelationship, WorldState
from core.session import new_session, save_session, add_character
from core.dice import roll_ability_scores
from rag.engine import ingest_world_lore, ingest_npc, ingest_rules

with open("config/settings.yaml") as f:
    CFG = yaml.safe_load(f)

with open("data/prompts/system_prompts.yaml") as f:
    PROMPTS = yaml.safe_load(f)["prompts"]

OLLAMA_URL = CFG["ollama"]["base_url"]
DM_MODEL   = CFG["models"]["dm_orchestrator"]


# ── Fantasy type presets ──────────────────────

FANTASY_TYPES = {
    "1": {
        "name": "High Fantasy",
        "desc": "Epic struggle between good and evil, ancient prophecies, chosen heroes.",
        "tone": "heroic, mythic, high-stakes",
        "elements": "dragons, ancient gods, magical artifacts, vast kingdoms"
    },
    "2": {
        "name": "Dark Fantasy",
        "desc": "Grim world where heroes are morally grey and evil often wins.",
        "tone": "gritty, bleak, morally ambiguous, brutal",
        "elements": "political intrigue, corruption, forbidden magic, survival"
    },
    "3": {
        "name": "Sword & Sorcery",
        "desc": "Pulp adventure, roguish heroes, dungeon crawls, personal stakes.",
        "tone": "swashbuckling, fast-paced, treasure-seeking, amoral",
        "elements": "ancient ruins, sorcerers, thieves guilds, monster hunting"
    },
    "4": {
        "name": "Weird/Eldritch",
        "desc": "Cosmic horror meets fantasy — reality is fragile, truth is dangerous.",
        "tone": "unsettling, mysterious, existential dread, investigative",
        "elements": "cults, aberrations, forbidden knowledge, reality-bending magic"
    },
    "5": {
        "name": "Political Intrigue",
        "desc": "Courts, factions, and power struggles. Combat is often a last resort.",
        "tone": "scheming, tense, dialogue-driven, consequences-heavy",
        "elements": "noble houses, spies, wars of succession, economic conflict"
    },
    "6": {
        "name": "Exploration / Frontier",
        "desc": "Uncharted lands, ancient mysteries, survival against a wild world.",
        "tone": "wonder, discovery, isolation, resource management",
        "elements": "unexplored continents, lost civilizations, wilderness survival"
    },
}


# ── LLM call ─────────────────────────────────

def call_model(system: str, user_prompt: str, temperature: float = 0.9,
               retries: int = 3, json_mode: bool = False) -> str:
    """
    json_mode=True: prepends /nothink to suppress Qwen3 chain-of-thought.
    /nothink must be the FIRST token of the FIRST user message — not in system prompt.
    """
    import time

    # Qwen3: /nothink as first user message disables thinking mode
    # This prevents <think>...</think> wrapping and chatbot-helper behavior
    messages = [{"role": "system", "content": system}]
    if json_mode:
        messages.append({"role": "user", "content": "/nothink" + user_prompt})
    else:
        messages.append({"role": "user", "content": user_prompt})

    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": DM_MODEL,
                    "stream": False,
                    "format": "json" if json_mode else None,
                    "options": {
                        "temperature": temperature,
                        "num_ctx": 4096,
                        "num_gpu": 99,
                        "num_thread": 4,
                    },
                    "messages": messages,
                },
                timeout=360
            )
            if resp.status_code == 200:
                return resp.json()["message"]["content"]
            print(f"  [WorldGen] {resp.status_code} on attempt {attempt}/{retries}, waiting 10s...")
            time.sleep(10)
        except requests.Timeout:
            print(f"  [WorldGen] Timeout attempt {attempt}/{retries}, retrying...")
            time.sleep(5)
        except Exception as e:
            print(f"  [WorldGen] Error: {e}")
            time.sleep(5)
    raise RuntimeError(f"Model failed after {retries} attempts.")


def parse_json_response(raw: str) -> dict:
    """
    Robust JSON extractor — handles:
    - qwen3 thinking mode: <think>...</think> before JSON
    - markdown fences: ```json ... ```
    - prose before/after the JSON object
    """
    import re
    clean = raw.strip()

    # Save raw for debugging
    Path("data").mkdir(exist_ok=True)
    Path("data/last_worldgen_raw.txt").write_text(clean, encoding="utf-8")

    # Strip qwen3 thinking block
    clean = re.sub(r"<think>.*?</think>", "", clean, flags=re.DOTALL).strip()

    # Strip markdown fences
    clean = re.sub(r"^```[a-zA-Z]*\n?", "", clean).strip()
    clean = re.sub(r"```$", "", clean).strip()

    # Extract first complete JSON object even if prose surrounds it
    start = clean.find("{")
    end   = clean.rfind("}")
    if start == -1 or end == -1:
        print(f"[WorldGen] Empty/no JSON — check data/last_worldgen_raw.txt")
        raise ValueError("No JSON object in model response.")

    try:
        return json.loads(clean[start:end+1])
    except json.JSONDecodeError as e:
        print(f"[WorldGen] JSON error: {e} — check data/last_worldgen_raw.txt")
        raise


# ── World generation ──────────────────────────

def generate_world(fantasy_type: dict, campaign_name: str, extra_notes: str = "") -> dict:
    """Call LLM to generate a full world. Returns structured JSON."""

    prompt = f"""Output ONLY a JSON object. No prose, no markdown, no explanation.

Genre: {fantasy_type['name']} | Tone: {fantasy_type['tone']}
Theme: {extra_notes or fantasy_type['elements']}

Rules:
- Threat causes cold/decay, NOT melting (be physically consistent)
- Locations hidden until player discovers them via NPC or choice
- NPCs hint at locations through rumour/job, never give maps
- opening_scene is one sensory moment only

{{"world_name":"...","world_description":"...","starting_location":{{"name":"...","region":"...","description":"...","atmosphere":"...","hooks":["rumour NPC mentions","something player notices"]}},"locations":[{{"name":"...","region":"...","description":"...","danger_level":"medium","hook":"how player finds this","revealed":false}},{{"name":"...","region":"...","description":"...","danger_level":"high","hook":"how player finds this","revealed":false}}],"factions":[{{"name":"...","goal":"...","method":"...","secret":"...","attitude_to_party":"neutral"}},{{"name":"...","goal":"...","method":"...","secret":"...","attitude_to_party":"hostile"}}],"npcs":[{{"name":"...","race":"...","role":"...","location":"...","personality":"...","relationship":"neutral","secret":"...","faction":"...","nudge":"rumour or job this NPC gives"}},{{"name":"...","race":"...","role":"...","location":"...","personality":"...","relationship":"friendly","secret":"...","faction":null,"nudge":"..."}},{{"name":"...","race":"...","role":"...","location":"...","personality":"...","relationship":"hostile","secret":"...","faction":"...","nudge":"..."}}],"active_conflicts":[{{"name":"...","description":"...","sides":["...","..."],"current_state":"..."}}],"campaign_threat":{{"name":"...","true_nature":"hidden cause DM only","visible_symptoms":"observable symptom no cause","timeline":"what worsens if ignored"}},"opening_scene":"one sensory moment no names no plot"}}"""

    print("[WorldGen] Generating world (this takes ~30s)...")
    raw = call_model(PROMPTS["dm_world_gen"], prompt, temperature=0.3, json_mode=True)
    world = parse_json_response(raw)
    return normalize_world(world)


def normalize_world(world: dict) -> dict:
    """
    Normalize model output to our schema regardless of field name variations.
    The model often invents field names — this catches common ones.
    """
    # campaign_threat — model may return threats[], threat{}, campaign_threat{}
    if "campaign_threat" not in world:
        if "threats" in world and world["threats"]:
            t = world["threats"][0] if isinstance(world["threats"], list) else world["threats"]
            world["campaign_threat"] = {
                "name":             t.get("name", "Unknown Threat"),
                "true_nature":      t.get("true_nature", t.get("description", "")),
                "visible_symptoms": t.get("visible_symptoms", t.get("description", "")),
                "timeline":         t.get("timeline", "Unknown"),
            }
        elif "threat" in world:
            t = world["threat"]
            world["campaign_threat"] = {
                "name":             t.get("name", "Unknown Threat"),
                "true_nature":      t.get("description", ""),
                "visible_symptoms": t.get("description", ""),
                "timeline":         t.get("timeline", "Unknown"),
            }
        else:
            world["campaign_threat"] = {
                "name": "Unknown", "true_nature": "",
                "visible_symptoms": "", "timeline": ""
            }

    # active_conflicts — model may return conflicts[]
    if "active_conflicts" not in world:
        raw = world.get("conflicts", world.get("conflict", []))
        if isinstance(raw, dict):
            raw = [raw]
        world["active_conflicts"] = [
            {
                "name":          c.get("name", "Unnamed Conflict"),
                "description":   c.get("description", ""),
                "sides":         c.get("sides", ["Unknown", "Unknown"]),
                "current_state": c.get("current_state", c.get("status", "Ongoing")),
            }
            for c in raw
        ]

    # opening_scene — model sometimes omits it
    if "opening_scene" not in world or not world["opening_scene"]:
        world["opening_scene"] = (
            f"You find yourself in {world.get('starting_location', {}).get('name', 'an unknown place')}. "
            f"The air is cold and heavy with steam."
        )

    # factions — model sometimes omits or misnames
    if "factions" not in world:
        world["factions"] = []

    # locations — deduplicate (model sometimes repeats starting location)
    if "locations" in world:
        seen = set()
        unique = []
        for loc in world["locations"]:
            n = loc.get("name","")
            if n not in seen:
                seen.add(n)
                unique.append(loc)
        world["locations"] = unique

    # NPCs — ensure list
    if "npcs" not in world:
        world["npcs"] = []

    return world


def ingest_world_data(world: dict):
    """Take the generated world JSON and push everything into RAG."""
    print("\n[WorldGen] Ingesting world into RAG...")

    # World overview
    ingest_world_lore(
        world["world_name"],
        f"{world['world_description']}\n\nCampaign Threat: {world['campaign_threat']['visible_symptoms']}",
        tags=["world", "overview"]
    )

    # Starting location
    sl = world["starting_location"]
    ingest_world_lore(
        sl["name"],
        f"{sl['description']}\nAtmosphere: {sl['atmosphere']}\nHooks: {'; '.join(sl['hooks'])}",
        tags=["location", "starting", sl["region"]]
    )

    # Other locations
    for loc in world.get("locations", []):
        ingest_world_lore(
            loc["name"],
            f"{loc['description']}\nDanger: {loc['danger_level']}. Hook: {loc['hook']}",
            tags=["location", loc["danger_level"], loc["region"]]
        )

    # Factions
    for faction in world.get("factions", []):
        ingest_world_lore(
            f"Faction: {faction['name']}",
            f"Goal: {faction['goal']}\nMethod: {faction.get('method','unknown')}\nSecret (hidden): {faction.get('secret','none')}",
            tags=["faction", faction.get("attitude_to_party", faction.get("attitude","neutral"))]
        )

    # NPCs
    for npc_data in world.get("npcs", []):
        rel_map = {
            "friendly": NPCRelationship.FRIENDLY,
            "hostile":  NPCRelationship.HOSTILE,
            "neutral":  NPCRelationship.NEUTRAL,
            "unknown":  NPCRelationship.UNKNOWN,
        }
        nudge   = npc_data.get("nudge", "")
        secrets = [s for s in [npc_data.get("secret",""), nudge] if s]
        npc = NPC(
            name=npc_data.get("name", "unnamed"),
            race=npc_data.get("race", "unknown"),
            role=npc_data.get("role", "unknown"),
            location=npc_data.get("location", "unknown"),
            relationship=rel_map.get(npc_data.get("relationship", "neutral"), NPCRelationship.UNKNOWN),
            personality=npc_data.get("personality", ""),
            secrets=secrets
        )
        ingest_npc(npc)

    # Active conflicts
    for conflict in world.get("active_conflicts", []):
        ingest_world_lore(
            f"Conflict: {conflict['name']}",
            f"{conflict['description']}\nSides: {' vs '.join(conflict['sides'])}\nStatus: {conflict['current_state']}",
            tags=["conflict", "active"]
        )

    # Campaign threat (stored but labeled as observable only)
    threat = world["campaign_threat"]
    ingest_world_lore(
        f"Threat: {threat['name']}",
        f"Observable: {threat['visible_symptoms']}\nTimeline if ignored: {threat['timeline']}",
        tags=["threat", "campaign", "hidden"]
    )

    print("[WorldGen] All world data ingested into RAG.")


def build_world_state(world: dict, campaign_name: str) -> WorldState:
    """Create the initial WorldState from generated world data."""
    ws = new_session(campaign_name)
    ws.current_location = world["starting_location"]["name"]
    ws.rolling_summary  = world.get("opening_scene", "")

    # Track which locations are hidden until discovered via NPC or player choice
    hidden_locations = {
        loc["name"]: {
            "revealed": loc.get("revealed", False),
            "hook":     loc.get("hook", ""),
            "danger":   loc.get("danger_level", "unknown"),
        }
        for loc in world.get("locations", [])
        if loc.get("name") != world["starting_location"]["name"]
    }

    ws.world_flags = {
        "campaign_threat_revealed": False,
        "world_generated":          True,
        "world_name":               world["world_name"],
        "hidden_locations":         hidden_locations,
        "open_threads":             [],
    }
    return ws


# ── Interactive world setup ───────────────────

def interactive_world_setup() -> tuple[WorldState, str]:
    """
    Full interactive world creation flow.
    Returns (world_state, opening_scene).
    """
    print("\n" + "=" * 55)
    print("  WORLD GENERATION")
    print("=" * 55)

    # Campaign name
    campaign_name = input("\nCampaign name: ").strip() or "unnamed_campaign"

    # Fantasy type selection
    print("\nChoose your fantasy type:\n")
    for key, ft in FANTASY_TYPES.items():
        print(f"  [{key}] {ft['name']}")
        print(f"       {ft['desc']}\n")

    choice = input("Enter number (1-6): ").strip()
    fantasy_type = FANTASY_TYPES.get(choice, FANTASY_TYPES["1"])
    print(f"\n  → {fantasy_type['name']} selected.")

    # Extra notes
    extra = input("\nAny specific requests? (themes, settings, characters — or Enter to skip):\n> ").strip()

    # Generate world
    world = generate_world(fantasy_type, campaign_name, extra)

    print(f"\n[✓] World generated: {world['world_name']}")
    print(f"    Starting in: {world['starting_location']['name']}")
    print(f"    Threat: {world['campaign_threat']['name']}")

    # Ingest into RAG
    ingest_world_data(world)

    # Build party
    print("\n" + "-" * 40)
    print("ADD PARTY MEMBERS")
    print("-" * 40)

    world_state = build_world_state(world, campaign_name)

    while True:
        name = input("\nCharacter name (or Enter to start): ").strip()
        if not name:
            break
        race       = input("Race: ").strip() or "Human"
        char_class = input("Class: ").strip() or "Fighter"
        level      = int(input("Level [1]: ").strip() or "1")

        roll_choice = input("Roll ability scores? (y/n) [y]: ").strip().lower()
        if roll_choice != "n":
            print(f"\nRolling stats for {name} (4d6 drop lowest):")
            scores = roll_ability_scores()
        else:
            scores = {}

        hp = int(input("Max HP: ").strip() or "10")
        world_state = add_character(
            world_state, name, race, char_class, level, hp, **scores
        )
        print(f"  [✓] {name} added to party.")

    save_session(world_state)
    print(f"\n[✓] Session saved: {world_state.session_id}")

    return world_state, world.get("opening_scene", "Your adventure begins.")


if __name__ == "__main__":
    world_state, opening = interactive_world_setup()
    print(f"\n=== OPENING SCENE ===\n{opening}")