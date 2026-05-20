# core/models.py
# ─────────────────────────────────────────────
# Pydantic models for all D&D game state
# ─────────────────────────────────────────────

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class CharacterStats(BaseModel):
    strength:     int = 10
    dexterity:    int = 10
    constitution: int = 10
    intelligence: int = 10
    wisdom:       int = 10
    charisma:     int = 10

    def modifier(self, stat: int) -> int:
        return (stat - 10) // 2


class Character(BaseModel):
    name:           str
    race:           str
    character_class: str
    level:          int = 1
    hp:             int
    max_hp:         int
    ac:             int = 10
    stats:          CharacterStats = Field(default_factory=CharacterStats)
    inventory:      list[str] = Field(default_factory=list)
    conditions:     list[str] = Field(default_factory=list)  # poisoned, stunned, etc.
    gold:           int = 0
    experience:     int = 0

    @property
    def is_alive(self) -> bool:
        return self.hp > 0


class NPCRelationship(str, Enum):
    FRIENDLY  = "friendly"
    NEUTRAL   = "neutral"
    HOSTILE   = "hostile"
    UNKNOWN   = "unknown"


class NPC(BaseModel):
    name:         str
    race:         str
    role:         str                       # innkeeper, guard captain, villain...
    location:     str
    relationship: NPCRelationship = NPCRelationship.NEUTRAL
    personality:  str                       # brief descriptor for LLM
    secrets:      list[str] = Field(default_factory=list)
    last_seen:    Optional[str] = None      # session reference


class Location(BaseModel):
    name:        str
    region:      str
    description: str
    connections: list[str] = Field(default_factory=list)   # connected locations
    npcs:        list[str] = Field(default_factory=list)   # NPC names present
    discovered:  bool = False


class SessionEvent(BaseModel):
    session_id:  str
    turn:        int
    timestamp:   datetime = Field(default_factory=datetime.now)
    actor:       str                        # player name or "DM"
    action:      str
    outcome:     str
    location:    str


class WorldState(BaseModel):
    """The full live game state — serialized between sessions."""
    session_id:       str
    current_turn:     int = 0
    current_location: str = "Unknown"
    party:            list[Character] = Field(default_factory=list)
    active_npcs:      list[str] = Field(default_factory=list)
    active_quests:    list[str] = Field(default_factory=list)
    world_flags:      dict[str, bool] = Field(default_factory=dict)  # "dragon_awakened": True
    rolling_summary:  str = ""
    last_updated:     datetime = Field(default_factory=datetime.now)


class Turn(BaseModel):
    """A single player turn — input/output pair stored in session log."""
    session_id: str
    turn_number: int
    player_input: str
    dm_response:  str
    world_state_snapshot: Optional[dict] = None
    timestamp: datetime = Field(default_factory=datetime.now)
