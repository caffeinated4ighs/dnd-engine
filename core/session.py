# core/session.py
# ─────────────────────────────────────────────
# Session Manager — save/load world state between runs
# ─────────────────────────────────────────────

import json
import uuid
from pathlib import Path
from datetime import datetime

from core.models import WorldState, Character, CharacterStats

SESSIONS_DIR = Path("data/sessions")
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


def new_session(campaign_name: str = "unnamed") -> WorldState:
    """Create a fresh world state for a new session."""
    session_id = f"{campaign_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return WorldState(session_id=session_id)


def save_session(world_state: WorldState):
    """Persist world state to disk as JSON."""
    path = SESSIONS_DIR / f"{world_state.session_id}.json"
    with open(path, "w") as f:
        f.write(world_state.model_dump_json(indent=2))
    print(f"[Session] Saved: {path}")


def load_session(session_id: str) -> WorldState:
    """Load a saved world state by session ID."""
    path = SESSIONS_DIR / f"{session_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"No session found: {session_id}")
    with open(path) as f:
        data = json.load(f)
    print(f"[Session] Loaded: {session_id}")
    return WorldState(**data)


def list_sessions() -> list[str]:
    """List all saved sessions."""
    return [p.stem for p in SESSIONS_DIR.glob("*.json")]


def add_character(world_state: WorldState, name: str, race: str,
                  char_class: str, level: int = 1, hp: int = 10,
                  **stat_kwargs) -> WorldState:
    """Helper to add a character to the party."""
    stats = CharacterStats(**stat_kwargs)
    char = Character(
        name=name, race=race, character_class=char_class,
        level=level, hp=hp, max_hp=hp, stats=stats,
        ac=10 + stats.modifier(stats.dexterity)
    )
    world_state.party.append(char)
    return world_state
