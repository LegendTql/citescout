"""`citescout config`: install the configuration templates and check the APIs they name."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Annotated

import typer

from citescout.config import Settings, load_settings

config_app = typer.Typer(help="Set up and check the configuration (APIs, keys, index).")

EXAMPLE = Path("env") / "config.example.toml"


def install(dest: Path, force: bool = False, example: Path = EXAMPLE) -> list[str]:
    """Copy the example (env/config.example.toml) to `dest` (env/config.toml), mode 600
    since it will hold the API keys; an existing file is kept unless `force`."""
    if not example.is_file():
        raise FileNotFoundError(
            f"{example} not found: run this in the CiteScout repository, or copy the "
            "example from it"
        )
    if dest.exists() and not force:
        return [f"kept     {dest} (exists; --force replaces it)"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(example, dest)
    os.chmod(dest, 0o600)
    return [f"wrote    {dest}"]


def _probe(
    url: str, key: str | None, method: str = "GET", body: dict | None = None
) -> str:
    """'ok' or a short reason; never includes the key."""
    import httpx

    local = url.startswith(("http://127.0.0.1", "http://localhost"))
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        with httpx.Client(timeout=8, trust_env=not local) as c:
            r = c.request(method, url, headers=headers, json=body)
        return "ok" if r.status_code < 400 else f"HTTP {r.status_code}"
    except httpx.HTTPError as e:
        return type(e).__name__


def report(settings: Settings, online: bool = True) -> list[str]:
    """One line per API and data path: what is configured, whether its key variable is
    set, and (online) whether it answers. Keys are never shown."""

    def key_state(env: str | None) -> tuple[str, str | None]:
        if not env:
            return "no key needed", None
        val = os.environ.get(env)
        return (f"{env} set" if val else f"{env} MISSING"), val

    lines = []
    for role, cfg in (
        ("fast_llm", settings.fast_llm),
        ("judge_llm", settings.judge_llm),
        ("embedding", settings.embedding),
    ):
        state, key = key_state(cfg.api_key_env)
        reach = ""
        if online and cfg.provider == "openai":
            reach = " | " + _probe(cfg.base_url.rstrip("/") + "/models", key)
        lines.append(
            f"{role:10} {cfg.model} @ {cfg.base_url or cfg.provider} | {state}{reach}"
        )
    r = settings.reranker
    if not r.enabled:
        lines.append("reranker   off")
    elif r.backend == "local":
        lines.append(f"reranker   {r.model} on the CPU")
    else:
        base = r.api_base_url or settings.embedding.base_url
        env = r.api_key_env or (
            None if r.api_base_url else settings.embedding.api_key_env
        )
        state, key = key_state(env)
        reach = ""
        if online:
            reach = " | " + _probe(
                base.rstrip("/") + "/rerank",
                key,
                "POST",
                {"model": r.api_model or r.model, "query": "q", "documents": ["d"]},
            )
        lines.append(
            f"reranker   {r.api_model or r.model} @ {base} | {state}{reach} (CPU fallback)"
        )
    for name, env in (
        ("semantic scholar", settings.s2_api_key_env),
        ("openalex", "OPENALEX_API_KEY"),
    ):
        state, _ = key_state(env)
        lines.append(f"{name:16} {state} (optional)")
    idx = settings.index
    lines.append(
        f"index      {idx.path} | {'found' if idx.path.is_file() else 'MISSING'}"
    )
    vec = Path(idx.vectors) if idx.vectors else None
    lines.append(
        f"vectors    {vec} | "
        + ("found" if vec and (vec / "manifest.json").is_file() else "MISSING")
        + ("" if settings.ablation.use_vectors else " (vector search off)")
    )
    return lines


@config_app.command("init")
def init_cmd(
    dest: Annotated[
        Path, typer.Option("--to", help="The configuration file to write.")
    ] = Path("env") / "config.toml",
    force: Annotated[
        bool, typer.Option("--force", help="Replace an existing file.")
    ] = False,
) -> None:
    """Copy env/config.example.toml to env/config.toml (git-ignored, mode 600)."""
    try:
        lines = install(dest, force)
    except FileNotFoundError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    for line in lines:
        typer.echo(line)
    typer.echo(
        f"Next: fill in the [keys] table of {dest}, then run `citescout config check`."
    )


@config_app.command("check")
def check_cmd(
    config: Annotated[Path | None, typer.Option("--config")] = None,
    offline: Annotated[
        bool, typer.Option("--offline", help="Do not contact the APIs.")
    ] = False,
) -> None:
    """Show which APIs are configured, whether their keys are set and whether they
    answer (keys are never printed)."""
    for line in report(load_settings(config), online=not offline):
        typer.echo(line)
