#!/usr/bin/env python3
# scripts/shutdown.py
# ─────────────────────────────────────────────
# Cleanly unload models from VRAM and optionally
# kill Ollama entirely. Run this between sessions
# or before switching models.
# ─────────────────────────────────────────────

import sys
import os
import requests
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)

try:
    from rich.console import Console
    from rich.prompt import Prompt, Confirm
    console = Console()
except ImportError:
    class Console:
        def print(self, *a, **k): print(*a)
    console = Console()

OLLAMA_URL = "http://localhost:11434"

import yaml as _yaml, os as _os
_os.chdir(ROOT)
with open("config/settings.yaml") as _f:
    _cfg = _yaml.safe_load(_f)
_m = _cfg["models"]
MODELS = list({_m["dm_orchestrator"], _m["fast_agent"], _m["embedder"],
               _m.get("cpu_extractor","")}.difference({""})  )


def ollama_running() -> bool:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def unload_model(model: str):
    """Set keep_alive=0 to evict model from VRAM immediately."""
    try:
        # Chat endpoint unload
        requests.post(f"{OLLAMA_URL}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=10)
        console.print(f"  [green]✓[/green] Unloaded: {model}")
    except Exception as e:
        console.print(f"  [yellow]~[/yellow] {model}: {e}")


def unload_all():
    console.print("\n[bold]Unloading all models from VRAM...[/bold]")
    for model in MODELS:
        unload_model(model)
    console.print("[green]VRAM freed.[/green]")


def kill_ollama():
    """Kill the Ollama process entirely (Windows)."""
    console.print("\n[bold]Stopping Ollama...[/bold]")
    try:
        result = subprocess.run(
            ["taskkill", "/f", "/im", "ollama.exe"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            console.print("  [green]✓[/green] Ollama stopped.")
        else:
            console.print(f"  [yellow]~[/yellow] {result.stderr.strip()}")
    except FileNotFoundError:
        # Linux/Mac fallback
        subprocess.run(["pkill", "-f", "ollama"], capture_output=True)
        console.print("  [green]✓[/green] Ollama stopped.")


def show_vram_status():
    """Show what models Ollama currently has loaded."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/ps", timeout=5)
        if r.status_code == 200:
            models = r.json().get("models", [])
            if models:
                console.print("\n[bold yellow]Models currently in VRAM:[/bold yellow]")
                for m in models:
                    size_mb = m.get("size", 0) // (1024*1024)
                    console.print(f"  • {m['name']:<45} {size_mb} MB")
            else:
                console.print("\n[dim]No models currently loaded in VRAM.[/dim]")
    except Exception:
        console.print("\n[dim]Could not query model status.[/dim]")


def main():
    console.print("\n[bold red]⚔  D&D ENGINE — Shutdown Tool  ⚔[/bold red]")

    if not ollama_running():
        console.print("\n[dim]Ollama is not running — nothing to do.[/dim]")
        sys.exit(0)

    show_vram_status()

    console.print("\n[bold]Options:[/bold]")
    console.print("  [1] Unload models from VRAM (keep Ollama running)")
    console.print("  [2] Unload models + kill Ollama entirely")
    console.print("  [3] Just show VRAM status")
    console.print("  [Q] Quit\n")

    choice = input("Choose [1/2/3/Q]: ").strip().upper()

    if choice == "1":
        unload_all()
        show_vram_status()

    elif choice == "2":
        unload_all()
        kill_ollama()
        console.print("\n[green]Clean shutdown complete.[/green]")
        console.print("[dim]To restart: ollama serve (or just run play.py — Ollama auto-starts)[/dim]")

    elif choice == "3":
        show_vram_status()

    else:
        console.print("[dim]Nothing done.[/dim]")


if __name__ == "__main__":
    main()
