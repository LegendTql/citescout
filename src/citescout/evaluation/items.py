"""Evaluation items: one query text plus its ground-truth references."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from citescout.index.db import title_key


class TruthRef(BaseModel):
    node: str | None = None
    doi: str | None = None
    key: str
    title: str


class EvalItem(BaseModel):
    id: str
    kind: Literal["topic", "paper", "sentence"]
    text: str
    truth: list[TruthRef]
    published_before: date | None = None
    exclude: list[str] = Field(default_factory=list)
    exclude_keys: list[str] = Field(default_factory=list)
    split: Literal["seen", "heldout", "none"] = "none"
    source: dict = Field(default_factory=dict)


def load_items(path: Path) -> list[EvalItem]:
    items = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(EvalItem.model_validate_json(line))
    return items


def save_items(items: list[EvalItem], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(item.model_dump_json() + "\n" for item in items)


def topic_items_from_bench(cases: list[dict]) -> list[EvalItem]:
    """Benchmark cases (`tests/regression/bench/*.json`) as topic items.

    Truth is matched by title key only; no cutoff, no split.
    """
    items = []
    for case in cases:
        truth = [
            TruthRef(key=title_key(p["title"]), title=p["title"])
            for p in case.get("papers", [])
            if p.get("title")
        ]
        items.append(
            EvalItem(
                id=case["name"],
                kind="topic",
                text=case["input"],
                truth=truth,
                split="none",
                source={"bench": case["name"]},
            )
        )
    return items
