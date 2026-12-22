"""`citescout session`: list, show and clear paper sessions."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import typer

from citescout.session import SessionStore, describe, session_key

session_app = typer.Typer(help="Paper sessions: what CiteScout remembers per paper.")


def _key(arg: str) -> str:
    """A session key as given, or the key of a scanned main .tex (its absolute path)."""
    if re.fullmatch(r"[0-9a-f]{32}", arg):
        return arg
    return session_key(str(Path(arg).expanduser().resolve()))


@session_app.command("list")
def list_cmd() -> None:
    """Every stored session: key, title, spots, last update."""
    for s in SessionStore().list():
        typer.echo(f"{s.key}  {len(s.events):4} spots  {s.title or '(untitled)'}")


@session_app.command("show")
def show_cmd(
    paper: Annotated[
        str, typer.Argument(help="Session key, or the main .tex of a scan.")
    ],
) -> None:
    """What the session holds: counts, summary, the last spots."""
    store = SessionStore()
    p = store.path(_key(paper))
    if not p.exists():
        typer.echo("no session for that paper")
        raise typer.Exit(1)
    typer.echo(describe(store.open(_key(paper))))


@session_app.command("clear")
def clear_cmd(
    paper: Annotated[
        str, typer.Argument(help="Session key, or the main .tex of a scan.")
    ],
) -> None:
    """Forget the session (the next scan or Find starts fresh)."""
    typer.echo(
        "cleared" if SessionStore().clear(_key(paper)) else "no session for that paper"
    )
