# agents/dm_orchestrator.py
import yaml, json, requests, sys, os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from core.models import WorldState, Turn, Character
from core.dice import generate_pool, DicePool
from rag.engine import retrieve_for_turn, format_rag_context, ingest_interaction, save_story_state

with open("config/settings.yaml") as f:
    CFG = yaml.safe_load(f)

with open("data/prompts/system_prompts.yaml") as f:
    PROMPTS = yaml.safe_load(f)["prompts"]

OLLAMA_URL     = CFG["ollama"]["base_url"]
DM_MODEL       = CFG["models"]["dm_orchestrator"]
FAST_MODEL     = CFG["models"]["fast_agent"]
RECENT_TURNS   = CFG["context"]["recent_turns"]
SUMMARIZE_AT   = CFG["context"]["summarize_every"]


def call_ollama(model: str, messages: list[dict],
                system: str = "", temperature: float = 0.8,
                retries: int = 3) -> str:
    import time
    if system:
        messages = [{"role": "system", "content": system}] + messages
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_ctx": 2048,
            "num_gpu": 99,
            "num_thread": 4,
        }
    }
    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=120)
            if resp.status_code == 200:
                return resp.json()["message"]["content"]
            print(f"[DM] Model {resp.status_code} (attempt {attempt}/{retries}), waiting 8s...")
            time.sleep(8)
        except requests.Timeout:
            print(f"[DM] Timeout attempt {attempt}/{retries}, retrying...")
            time.sleep(5)
        except Exception as e:
            print(f"[DM] Error: {e}")
            time.sleep(5)
    raise RuntimeError("DM model failed after retries. Run: python scripts/shutdown.py")


def build_system_prompt(world_state: WorldState, rag_context: str, dice_block: str) -> str:
    party_summary = "\n".join([
        f"  - {c.name} ({c.race} {c.character_class} Lv{c.level}) "
        f"HP: {c.hp}/{c.max_hp} | AC: {c.ac} | "
        f"Conditions: {', '.join(c.conditions) or 'none'}"
        for c in world_state.party
    ])

    return f"""{PROMPTS['dm_base']}

## CURRENT WORLD STATE
Session: {world_state.session_id} | Turn: {world_state.current_turn}
Current Location: {world_state.current_location}
Active Quests: {', '.join(world_state.active_quests) or 'None'}
World Flags: {json.dumps(world_state.world_flags)}

## THE PARTY
{party_summary or "No party members loaded yet."}

## STORY SO FAR
{world_state.rolling_summary or "The adventure is just beginning."}

## RETRIEVED CONTEXT (from memory)
{rag_context}

{dice_block}
"""


def generate_summary(recent_turns: list[dict], existing_summary: str) -> str:
    turns_text = "\n".join([
        f"Turn {t['turn']}: Player: {t['player']} | DM: {t['dm'][:200]}..."
        for t in recent_turns
    ])
    prompt = f"""Previous summary:\n{existing_summary}\n\nRecent turns:\n{turns_text}"""
    # /nothink as first token — summarizer needs structured output, not chain-of-thought
    return call_ollama(
        FAST_MODEL,
        [{"role": "user", "content": "/nothink" + prompt}],
        system=PROMPTS["summarizer"],
        temperature=0.3
    )


class DMOrchestrator:
    def __init__(self, world_state: WorldState):
        self.world_state  = world_state
        self.turn_buffer:  list[dict] = []
        self.full_history: list[dict] = []

    def process_turn(self, player_input: str) -> str:
        self.world_state.current_turn += 1
        turn_num = self.world_state.current_turn

        print(f"\n[DM] Turn {turn_num} | Rolling dice...")

        # ── Pre-roll ALL dice before touching the LLM ──
        pool       = generate_pool()
        dice_block = pool.to_prompt_block()

        print(f"[DM] Retrieving context...")
        chunks  = retrieve_for_turn(player_input, self.world_state)
        rag_ctx = format_rag_context(chunks)

        system  = build_system_prompt(self.world_state, rag_ctx, dice_block)

        recent   = self.turn_buffer[-RECENT_TURNS:]
        messages = []
        for t in recent:
            messages.append({"role": "user",      "content": t["player"]})
            messages.append({"role": "assistant",  "content": t["dm"]})
        messages.append({"role": "user", "content": player_input})

        print(f"[DM] Calling {DM_MODEL}...")
        dm_response = call_ollama(DM_MODEL, messages, system=system, temperature=0.85)

        turn_record = {"turn": turn_num, "player": player_input, "dm": dm_response}
        self.turn_buffer.append(turn_record)
        self.full_history.append(turn_record)

        ingest_interaction(
            session_id=self.world_state.session_id,
            turn=turn_num,
            location=self.world_state.current_location,
            outcome="scene",
            summary=f"Player: {player_input[:120]} | DM: {dm_response[:200]}",
            tags=[],
            actor_names=[c.name for c in self.world_state.party]
        )

        if turn_num % SUMMARIZE_AT == 0:
            print(f"[DM] Compressing memory at turn {turn_num}...")
            self.world_state.rolling_summary = generate_summary(
                self.full_history[-SUMMARIZE_AT:],
                self.world_state.rolling_summary
            )
            self.turn_buffer = self.turn_buffer[-RECENT_TURNS:]
            # Persist story state to disk for 4-step retrieval
            save_story_state(
                session_id=self.world_state.session_id,
                summary=self.world_state.rolling_summary,
                open_threads=list(self.world_state.world_flags.get("open_threads", [])),
                session_n=turn_num // SUMMARIZE_AT,
            )

        self.world_state.last_updated = datetime.now()
        return dm_response

    def update_world_flag(self, flag: str, value: bool):
        self.world_state.world_flags[flag] = value
        print(f"[World] Flag: {flag} = {value}")

    def move_party(self, location: str):
        self.world_state.current_location = location
        print(f"[World] Moved to: {location}")