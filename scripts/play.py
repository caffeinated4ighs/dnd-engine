#!/usr/bin/env python3
# scripts/play.py
import sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from core.session import load_session, list_sessions, save_session
from agents.dm_orchestrator import DMOrchestrator

console = Console()


def display_dm_response(text: str):
    console.print(Panel(
        text,
        title="[bold yellow]⚔  Dungeon Master  ⚔[/bold yellow]",
        border_style="yellow",
        padding=(1, 2)
    ))


def display_status(world_state):
    party_str = " | ".join([f"{c.name} HP:{c.hp}/{c.max_hp}" for c in world_state.party])
    console.print(
        f"[dim]📍 {world_state.current_location}  "
        f"🎲 Turn {world_state.current_turn}  "
        f"⚔ {party_str or 'No party'}[/dim]"
    )


def select_session():
    sessions = list_sessions()

    if sessions:
        console.print("\n[bold]Existing campaigns:[/bold]")
        for i, s in enumerate(sessions):
            console.print(f"  [{i+1}] {s}")
        console.print("  [N] New campaign")
        choice = Prompt.ask("Choose", default="N")
        if choice.upper() != "N":
            try:
                return load_session(sessions[int(choice) - 1])
            except (ValueError, IndexError):
                console.print("[red]Invalid — starting new campaign.[/red]")

    # New campaign — go through world generator
    console.print("\n[bold green]Let's build your world first.[/bold green]")
    from agents.world_generator import interactive_world_setup
    world_state, opening_scene = interactive_world_setup()
    return world_state, opening_scene


def handle_commands(user_input: str, dm: DMOrchestrator) -> bool:
    cmd = user_input.strip().lower()
    if cmd in ("/quit", "/q"):
        save_session(dm.world_state)
        console.print("[yellow]Session saved. Farewell![/yellow]")
        sys.exit(0)
    elif cmd == "/save":
        save_session(dm.world_state)
        console.print("[green]Saved.[/green]")
        return True
    elif cmd == "/state":
        console.print_json(dm.world_state.model_dump_json(indent=2))
        return True
    elif cmd.startswith("/move "):
        dm.move_party(user_input[6:].strip())
        return True
    elif cmd.startswith("/flag "):
        parts = user_input[6:].split("=")
        if len(parts) == 2:
            dm.update_world_flag(parts[0].strip(), parts[1].strip().lower() == "true")
        return True
    elif cmd == "/help":
        console.print("""
[bold]Commands:[/bold]
  /save              Save session
  /state             Print world state JSON
  /move <location>   Move party
  /flag <k>=<v>      Set world flag (true/false)
  /quit              Save and exit
""")
        return True
    return False


def main():
    console.print(Panel(
        "[bold yellow]⚔  D&D ENGINE  ⚔[/bold yellow]\n[dim]Local LLM + RAG[/dim]",
        border_style="red"
    ))

    result = select_session()

    # World gen returns a tuple (world_state, opening_scene)
    # Loading an existing session returns just the world_state
    if isinstance(result, tuple):
        world_state, opening_scene = result
        dm = DMOrchestrator(world_state)
        console.print("\n[dim]Type /help for commands.[/dim]\n")
        display_dm_response(opening_scene)
        # First real DM turn to set the scene properly
        response = dm.process_turn(
            "The players have just arrived. Set the opening scene vividly, "
            "describe the immediate environment, and give them a clear first hook."
        )
        display_dm_response(response)
    else:
        world_state = result
        dm = DMOrchestrator(world_state)
        console.print("\n[dim]Type /help for commands.[/dim]\n")
        response = dm.process_turn("Resume the session. Briefly recap where we left off and what's happening now.")
        display_dm_response(response)

    save_session(dm.world_state)

    while True:
        console.print()
        display_status(dm.world_state)
        try:
            user_input = Prompt.ask("\n[bold cyan]Your action[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            save_session(dm.world_state)
            break

        if not user_input.strip():
            continue
        if handle_commands(user_input, dm):
            continue

        response = dm.process_turn(user_input)
        display_dm_response(response)

        if dm.world_state.current_turn % 5 == 0:
            save_session(dm.world_state)
            console.print("[dim]  (auto-saved)[/dim]")


if __name__ == "__main__":
    main()
