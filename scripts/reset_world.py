#!/usr/bin/env python3
# scripts/reset_world.py
# ─────────────────────────────────────────────
# Safely wipe campaign data with surgical precision.
# Choose exactly what to clear — nothing gets deleted
# without explicit confirmation.
# ─────────────────────────────────────────────

import sys
import os
import shutil
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

# ── Rich for pretty output ────────────────────
try:
    from rich.console import Console
    from rich.table import Table
    from rich.prompt import Prompt, Confirm
    from rich import print as rprint
    console = Console()
except ImportError:
    # Fallback if rich isn't available
    class Console:
        def print(self, *a, **k): print(*a)
    console = Console()
    def Confirm_ask(msg, default=False): 
        r = input(f"{msg} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        return (r in ("y","yes")) if r else default
    class Confirm:
        ask = staticmethod(Confirm_ask)
    class Prompt:
        @staticmethod
        def ask(msg, default=""): return input(f"{msg} [{default}]: ").strip() or default


CHROMA_PATH  = ROOT / "data" / "chroma_db"
SESSIONS_DIR = ROOT / "data" / "sessions"


# ── Inventory helpers ─────────────────────────

def get_chroma_collections() -> list[str]:
    """List all ChromaDB collection folders."""
    if not CHROMA_PATH.exists():
        return []
    return [p.name for p in CHROMA_PATH.iterdir() if p.is_dir()]


def get_sessions() -> list[Path]:
    """List all saved session JSON files."""
    if not SESSIONS_DIR.exists():
        return []
    return sorted(SESSIONS_DIR.glob("*.json"))


def get_chroma_size(collection: str) -> str:
    """Human-readable size of a collection folder."""
    path = CHROMA_PATH / collection
    if not path.exists():
        return "0 B"
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    for unit in ["B", "KB", "MB", "GB"]:
        if total < 1024:
            return f"{total:.1f} {unit}"
        total /= 1024
    return f"{total:.1f} TB"


def count_chroma_docs(collection_name: str) -> int:
    """Count documents in a ChromaDB collection."""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        col = client.get_collection(collection_name)
        return col.count()
    except Exception:
        return -1


# ── Display inventory ─────────────────────────

def show_inventory():
    console.print("\n[bold]Current world data:[/bold]\n")

    # ChromaDB collections
    collections = get_chroma_collections()
    if collections:
        console.print("[bold yellow]Vector store (ChromaDB):[/bold yellow]")
        for col in collections:
            docs = count_chroma_docs(col)
            size = get_chroma_size(col)
            doc_str = f"{docs} docs" if docs >= 0 else "unknown"
            console.print(f"  • {col:<25} {doc_str:<12} {size}")
    else:
        console.print("[dim]  No ChromaDB collections found.[/dim]")

    # Session files
    sessions = get_sessions()
    console.print(f"\n[bold yellow]Sessions ({len(sessions)}):[/bold yellow]")
    if sessions:
        for s in sessions:
            size = s.stat().st_size
            try:
                data = json.loads(s.read_text())
                turns = data.get("current_turn", "?")
                location = data.get("current_location", "?")
                info = f"turn {turns} | {location}"
            except Exception:
                info = "unreadable"
            console.print(f"  • {s.stem:<40} [{info}]")
    else:
        console.print("[dim]  No sessions found.[/dim]")

    console.print()


# ── Reset operations ──────────────────────────

def clear_collection(name: str):
    """Wipe a single ChromaDB collection — tries API then nukes files."""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        try:
            col = client.get_collection(name)
            # Delete all docs first (safer than drop)
            ids = col.get()["ids"]
            if ids:
                col.delete(ids=ids)
            client.delete_collection(name)
            console.print(f"  [green]✓[/green] Cleared: {name} ({len(ids)} docs removed)")
        except Exception:
            console.print(f"  [dim]  Collection not found: {name}[/dim]")
    except Exception as e:
        console.print(f"  [yellow]~[/yellow] API clear failed ({e}), wiping files...")
    # Always nuke the physical files too — ChromaDB can leave orphans
    for pattern in [name, name.replace("_", "-"), name.replace("-", "_")]:
        folder = CHROMA_PATH / pattern
        if folder.exists():
            shutil.rmtree(folder)
            console.print(f"  [green]✓[/green] Removed folder: {pattern}")


def clear_all_chroma():
    """Nuke entire ChromaDB directory and recreate clean."""
    if CHROMA_PATH.exists():
        shutil.rmtree(CHROMA_PATH)
        console.print("  [green]✓[/green] Vector store wiped.")
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    # Write a fresh chroma.sqlite3 by initialising a new client
    try:
        import chromadb
        chromadb.PersistentClient(path=str(CHROMA_PATH))
        console.print("  [green]✓[/green] Fresh vector store initialised.")
    except Exception as e:
        console.print(f"  [yellow]~[/yellow] Re-init warning: {e}")


def delete_session(path: Path):
    """Delete a single session file."""
    path.unlink()
    console.print(f"  [green]✓[/green] Deleted session: {path.stem}")


def delete_all_sessions():
    """Delete all session files."""
    sessions = get_sessions()
    for s in sessions:
        s.unlink()
    console.print(f"  [green]✓[/green] Deleted {len(sessions)} session(s).")


# ── Reset modes ───────────────────────────────

def mode_full_reset():
    """Nuke everything — clean slate."""
    console.print("\n[bold red]FULL RESET[/bold red]")
    console.print("This will delete ALL sessions and ALL vector data.")
    console.print("The code and config are untouched.\n")

    if not Confirm.ask("Are you sure?", default=False):
        console.print("[yellow]Cancelled.[/yellow]")
        return

    if not Confirm.ask("[bold red]Really sure? This cannot be undone.[/bold red]", default=False):
        console.print("[yellow]Cancelled.[/yellow]")
        return

    console.print("\n[bold]Clearing...[/bold]")

    # Unload models from VRAM first
    try:
        import requests as req
        for m in ["qwen2.5:7b-instruct-q4_K_M","phi3.5:3.8b-mini-instruct-q4_K_M","nomic-embed-text"]:
            req.post("http://localhost:11434/api/generate", json={"model":m,"keep_alive":0}, timeout=5)
        console.print("  [green]✓[/green] Models unloaded from VRAM")
    except Exception:
        console.print("  [dim]  Ollama not running — skipping VRAM unload[/dim]")

    clear_all_chroma()
    delete_all_sessions()

    for f in (ROOT / "data" / "sessions").glob("*_story_state.json"):
        f.unlink()

    console.print("\n[green]Full reset complete.[/green]")
    console.print("[dim]Next: python scripts/ingest_rules.py → python scripts/play.py[/dim]")


def mode_campaign_reset():
    """Clear world/NPC/session data but keep rules."""
    console.print("\n[bold yellow]CAMPAIGN RESET[/bold yellow]")
    console.print("Clears: world lore, NPCs, session logs, session files.")
    console.print("Keeps:  D&D rules (so you don't have to re-ingest them).\n")

    if not Confirm.ask("Proceed?", default=False):
        console.print("[yellow]Cancelled.[/yellow]")
        return

    console.print("\n[bold]Clearing...[/bold]")
    for col in ["world_lore", "npc_profiles", "session_logs"]:
        clear_collection(col)
    delete_all_sessions()
    console.print("\n[green]Campaign reset complete. Rules preserved.[/green]")
    console.print("[dim]Run scripts/play.py to generate a new world.[/dim]")


def mode_session_only():
    """Delete session save files only — keeps all RAG data."""
    sessions = get_sessions()
    if not sessions:
        console.print("\n[dim]No sessions to delete.[/dim]")
        return

    console.print("\n[bold yellow]SESSION RESET[/bold yellow]")
    console.print("Deletes save files only. RAG memory is untouched.\n")

    for i, s in enumerate(sessions):
        console.print(f"  [{i+1}] {s.stem}")
    console.print("  [A] All sessions")
    console.print("  [C] Cancel\n")

    choice = Prompt.ask("Choose", default="C").strip().upper()

    if choice == "C":
        console.print("[yellow]Cancelled.[/yellow]")
        return
    elif choice == "A":
        if Confirm.ask(f"Delete all {len(sessions)} sessions?", default=False):
            delete_all_sessions()
    else:
        try:
            idx = int(choice) - 1
            s = sessions[idx]
            if Confirm.ask(f"Delete '{s.stem}'?", default=False):
                delete_session(s)
        except (ValueError, IndexError):
            console.print("[red]Invalid choice.[/red]")


def mode_vector_selective():
    """Surgically clear specific ChromaDB collections."""
    collections = get_chroma_collections()
    if not collections:
        console.print("\n[dim]No ChromaDB collections found.[/dim]")
        return

    console.print("\n[bold yellow]SELECTIVE VECTOR CLEAR[/bold yellow]\n")
    for i, col in enumerate(collections):
        docs = count_chroma_docs(col)
        doc_str = f"{docs} docs" if docs >= 0 else "?"
        console.print(f"  [{i+1}] {col:<30} ({doc_str})")
    console.print("  [A] All collections")
    console.print("  [C] Cancel\n")

    choice = Prompt.ask("Choose", default="C").strip().upper()

    if choice == "C":
        console.print("[yellow]Cancelled.[/yellow]")
        return
    elif choice == "A":
        if Confirm.ask("Clear ALL vector collections?", default=False):
            clear_all_chroma()
    else:
        try:
            idx = int(choice) - 1
            col = collections[idx]
            if Confirm.ask(f"Clear collection '{col}'?", default=False):
                clear_collection(col)
        except (ValueError, IndexError):
            console.print("[red]Invalid choice.[/red]")


# ── Main menu ─────────────────────────────────

def main():
    console.print("\n[bold red]⚔  D&D ENGINE — World Reset Tool  ⚔[/bold red]")

    show_inventory()

    console.print("[bold]What do you want to reset?[/bold]\n")
    console.print("  [1] Full reset         — wipe everything (sessions + all vectors)")
    console.print("  [2] Campaign reset     — new world, keep D&D rules")
    console.print("  [3] Sessions only      — delete save files, keep RAG memory")
    console.print("  [4] Selective vectors  — clear specific collections")
    console.print("  [Q] Quit\n")

    choice = Prompt.ask("Choose", default="Q").strip().upper()

    if   choice == "1": mode_full_reset()
    elif choice == "2": mode_campaign_reset()
    elif choice == "3": mode_session_only()
    elif choice == "4": mode_vector_selective()
    else:
        console.print("[dim]Nothing changed.[/dim]")


if __name__ == "__main__":
    main()