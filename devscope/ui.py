from __future__ import annotations

from typing import List, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt


console = Console()


def prompt_intro(title: str, subtitle: str | None = None) -> None:
    text = title if subtitle is None else f"{title}\n{subtitle}"
    console.print(Panel(text, expand=False))


def prompt_choice(label: str, choices: List[str], default: str | None = None) -> str:
    return Prompt.ask(label, choices=choices, default=default)


def prompt_text(label: str) -> str:
    return Prompt.ask(label)


def prompt_app_with_autocomplete(label: str, apps: List[str]) -> str:
    try:
        from prompt_toolkit import prompt
        from prompt_toolkit.completion import WordCompleter

        console.print("[dim]Type to filter suggestions.[/dim]")
        completer = WordCompleter(apps, ignore_case=True, match_middle=True)
        return prompt(f"{label}: ", completer=completer)
    except Exception:
        return Prompt.ask(label)


def prompt_multi_select(label: str, choices: List[Tuple[str, str]]) -> List[str]:
    console.print(label)
    for value, display in choices:
        console.print(f"- [{value}] {display}")
    value = Prompt.ask("Enter ids (comma-separated)")
    selections = [item.strip() for item in value.split(",") if item.strip()]
    return selections
