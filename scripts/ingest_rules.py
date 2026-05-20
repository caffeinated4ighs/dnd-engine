#!/usr/bin/env python3
# scripts/ingest_rules.py
import sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)

import yaml
from rag.engine import ingest_rules, ingest_archetype

# ── Rules ─────────────────────────────────────
with open("data/rules/core_mechanics.yaml") as f:
    data = yaml.safe_load(f)

print(f"Ingesting {len(data['rules'])} rule sections...")
for rule in data["rules"]:
    ingest_rules(rule["section"], rule["content"])

# ── Seed archetypes ───────────────────────────
print("\nIngesting archetypes...")

ARCHETYPES = [
    # Minion tier
    dict(name="frost_wraith",   tier="minion", atk=3, defense=2, hp_base=8,  ability_score=2,
         tags=["shadow_creature","undead","frozen_waste"],
         notes="Spectral frozen undead. Attacks with cold touch. Dissolves in heat or fire."),
    dict(name="steam_automaton",tier="minion", atk=4, defense=5, hp_base=15, ability_score=1,
         tags=["mechanical","steam_district"],
         notes="Clockwork enforcer. Follows last command loop. Overheats if fire damage > 10."),
    dict(name="ice_cultist",    tier="minion", atk=2, defense=2, hp_base=6,  ability_score=3,
         tags=["outsider","frozen_waste"],
         notes="Fanatic of the Endless Winter. Carries crude weapons. Dies before betraying the Pale Council."),

    # Mid tier
    dict(name="guild_enforcer", tier="mid",    atk=5, defense=4, hp_base=22, ability_score=2,
         tags=["criminal","urban"],
         notes="Hired muscle for the merchant guilds. Professional, not cruel. Can be bribed or reasoned with."),
    dict(name="pale_inquisitor",tier="mid",    atk=4, defense=3, hp_base=18, ability_score=5,
         tags=["wanted","frozen_waste","outsider"],
         notes="Hunts fire magic users. Has an anti-magic device that suppresses flames 20ft radius."),
    dict(name="heat_broker",    tier="mid",    atk=2, defense=3, hp_base=14, ability_score=4,
         tags=["guild_member","noble"],
         notes="Controls heat crystal distribution. Wealthy, paranoid, never goes outside."),

    # Boss tier
    dict(name="pale_council_agent", tier="boss", atk=7, defense=6, hp_base=45, ability_score=8,
         tags=["frozen_waste","shadow_creature","forbidden"],
         notes="Elite operative of the Pale Council. Commands frost wraiths. True name is their weakness."),
]

for a in ARCHETYPES:
    ingest_archetype(**a)

print("\n[✓] Rules and archetypes ingested.")
print("[dim]Run python scripts/play.py to start.[/dim]")
