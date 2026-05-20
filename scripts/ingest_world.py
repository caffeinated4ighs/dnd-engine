#!/usr/bin/env python3
# scripts/ingest_world.py
# ─────────────────────────────────────────────
# Ingest your world data into the RAG store
# Edit the data below (or load from files) to
# populate your campaign's knowledge base
# ─────────────────────────────────────────────

import sys
sys.path.insert(0, ".")

from rag.engine import ingest_world_lore, ingest_npc, ingest_rules
from core.models import NPC, NPCRelationship


# ────────────────────────────────────────────
# WORLD LORE — Add your campaign's world here
# ────────────────────────────────────────────
LORE = [
    {
        "title": "The City of Thornhaven",
        "content": """Thornhaven is a walled trading city at the crossroads of three kingdoms.
It is ruled by the Merchant Council, five wealthy guild leaders who care more for 
coin than justice. The city is divided into four districts: the wealthy Spire Quarter, 
the crowded Docklands, the dangerous Ashrow slums, and the ancient Oldstone district 
where ruins hint at a civilization predating the current age.""",
        "tags": ["city", "thornhaven", "location", "factions"]
    },
    {
        "title": "The Whispering Wood",
        "content": """East of Thornhaven lies the Whispering Wood, a forest with a dark 
reputation. Locals claim the trees move at night and that travelers who stray from 
the main path are never seen again. Druids who have ventured deep within speak of 
an ancient evil stirring beneath the roots — something sealed away before memory.""",
        "tags": ["forest", "danger", "mystery", "location"]
    },
    {
        "title": "The Merchant Council",
        "content": """The five guild masters who rule Thornhaven: 
- Aldric Vane (Merchants Guild) — cunning, pragmatic, secretly in debt to a thieves guild
- Sera Coldbrook (Alchemists Guild) — brilliant but ruthless, experimenting on prisoners  
- Brand Holloway (Sailors Guild) — bluff and honest, only council member the people trust
- Morvaine the Elder (Arcane Society) — reclusive mage, rarely leaves her tower
- Duke Fenn Ashford (Landowners) — corrupt noble installed by the kingdom's crown""",
        "tags": ["factions", "politics", "thornhaven", "npcs"]
    },
]

# ────────────────────────────────────────────
# NPCs — Characters the party may encounter
# ────────────────────────────────────────────
NPCS = [
    NPC(
        name="Mirela Dunmore",
        race="Half-Elf",
        role="Innkeeper at the Broken Compass",
        location="Thornhaven - Docklands",
        relationship=NPCRelationship.FRIENDLY,
        personality="Warm but guarded. Lost her son to the Whispering Wood five years ago. Knows every rumor in the city.",
        secrets=["She is a retired member of the Thieves Guild", "Her son is not dead — he was taken"]
    ),
    NPC(
        name="Captain Rennick",
        race="Human",
        role="City Guard Captain",
        location="Thornhaven - Spire Quarter",
        relationship=NPCRelationship.NEUTRAL,
        personality="Dutiful and humorless. Follows orders precisely. Growing discomfort with Council corruption.",
        secrets=["Has evidence of Sera Coldbrook's experiments but fears acting alone"]
    ),
    NPC(
        name="Varek the Grey",
        race="Tiefling",
        role="Mysterious information broker",
        location="Thornhaven - Ashrow",
        relationship=NPCRelationship.UNKNOWN,
        personality="Unsettlingly calm. Speaks in half-truths. Always seems to know more than he should.",
        secrets=["Is an agent of an extraplanar entity", "Has been alive for 300 years"]
    ),
]

# ────────────────────────────────────────────
# RULES — Key 5e mechanics for the DM to reference
# ────────────────────────────────────────────
RULES = [
    {
        "section": "Ability Checks",
        "content": """An ability check is a d20 roll + ability modifier vs a Difficulty Class (DC).
DCs: Very Easy 5 | Easy 10 | Medium 15 | Hard 20 | Very Hard 25 | Nearly Impossible 30.
A natural 1 is not an automatic failure on ability checks (only attacks/saves).
Advantage: roll 2d20, take higher. Disadvantage: roll 2d20, take lower."""
    },
    {
        "section": "Combat Initiative and Actions",
        "content": """At combat start: everyone rolls d20 + DEX modifier for initiative (highest goes first).
On your turn you can: Move (up to speed), take one Action, one Bonus Action (if available), 
and one Reaction (if triggered). Actions include: Attack, Cast a Spell, Dash, Disengage, 
Dodge, Help, Hide, Ready, Search, Use an Object."""
    },
    {
        "section": "Death and Dying",
        "content": """When HP reaches 0, a creature falls unconscious and must make Death Saving Throws each turn.
Roll d20: 10+ = success, 9 or less = failure. 3 successes = stable, 3 failures = dead.
A natural 1 counts as 2 failures. A natural 20 restores 1 HP immediately.
Healing at 0 HP immediately stabilizes and grants 1 HP minimum."""
    },
]


def main():
    print("=" * 50)
    print("  Ingesting world data into RAG store...")
    print("=" * 50)

    print("\n[1/3] World Lore...")
    for lore in LORE:
        ingest_world_lore(lore["title"], lore["content"], lore.get("tags", []))

    print("\n[2/3] NPCs...")
    for npc in NPCS:
        ingest_npc(npc)

    print("\n[3/3] Rules...")
    for rule in RULES:
        ingest_rules(rule["section"], rule["content"])

    print("\n[✓] World data ingested. Ready to play!")


if __name__ == "__main__":
    main()
