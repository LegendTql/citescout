from __future__ import annotations

import functools
import xml.etree.ElementTree as ET
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeVar

from citescout.models import Paper


class SourceError(Exception):
    """A source (host) failed or rate-limited persistently."""

    def __init__(
        self, source: str, status: int | None = None, message: str = ""
    ) -> None:
        self.source = source
        self.status = status
        super().__init__(message or f"{source} failed (status={status})")


# Errors raised while parsing or mapping an API response with an unexpected shape.
PARSE_ERRORS = (ET.ParseError, AttributeError, KeyError, TypeError, ValueError)

F = TypeVar("F", bound=Callable[..., Awaitable[Any]])


def parse_errors_as_source_error(fn: F) -> F:
    """Turn response parse/mapping errors of a source method into SourceError.

    Callers then degrade that source instead of aborting the run.
    """

    @functools.wraps(fn)
    async def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return await fn(self, *args, **kwargs)
        except PARSE_ERRORS as e:
            raise SourceError(
                self.name, None, f"{self.name}: unexpected response: {e!r}"
            ) from e

    return wrapper  # type: ignore[return-value]


class PaperSource(Protocol):
    name: str

    async def search(self, query: str, limit: int) -> list[Paper]: ...

    async def references(self, paper: Paper, limit: int) -> list[Paper]: ...

    async def citations(self, paper: Paper, limit: int) -> list[Paper]: ...
