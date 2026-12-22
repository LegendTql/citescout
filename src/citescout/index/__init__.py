"""Local paper index."""

from dataclasses import dataclass
from datetime import date

TIERS = frozenset({"A", "B", "C"})
AREAS = frozenset(
    {
        "arch",
        "network",
        "se",
        "db",
        "security",
        "theory",
        "graphics",
        "ai",
        "hci",
        "cross",
    }
)


@dataclass
class SearchFilters:
    """Optional restrictions shared by the keyword, vector and graph searches.

    `tiers` must be CCF tiers (A, B, C) and `areas` CCF areas (see AREAS); anything
    else raises ValueError naming the bad value.
    """

    tiers: list[str] | None = None
    areas: list[str] | None = None
    year_min: int | None = None
    year_max: int | None = None
    published_before: date | None = None

    def __post_init__(self) -> None:
        for name, values, allowed in (
            ("tier", self.tiers, TIERS),
            ("area", self.areas, AREAS),
        ):
            for v in values or ():
                if v not in allowed:
                    raise ValueError(
                        f"unknown {name} {v!r}; expected one of {', '.join(sorted(allowed))}"
                    )

    def key(self) -> tuple:
        """Hashable form, e.g. for caching per filter value."""
        return (
            tuple(sorted(set(self.tiers))) if self.tiers else None,
            tuple(sorted(set(self.areas))) if self.areas else None,
            self.year_min,
            self.year_max,
            self.published_before,
        )
