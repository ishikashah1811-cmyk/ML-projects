"""Shared pieces for fetchers. Fetchers are the only code that creates `Fact`s."""

from datetime import datetime
from typing import Protocol

from app.planner import TradeQuery
from app.schemas import Fact


class FetchError(RuntimeError):
    """A data source could not be reached or returned something unusable."""


class FactBook:
    """Collects the facts for one request and gives them short ids: f1, f2, ...

    Short ids are easy for the LLM to copy exactly, and one book per request keeps
    ids unique across every fetcher that contributes.
    """

    def __init__(self) -> None:
        self._facts: dict[str, Fact] = {}

    def add(
        self,
        *,
        label: str,
        value: float,
        unit: str,
        source_name: str,
        url: str,
        data_period: str,
        retrieved_at: datetime,
        quote: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> Fact:
        fact = Fact(
            id=f"f{len(self._facts) + 1}",
            label=label,
            value=value,
            unit=unit,
            source_name=source_name,
            url=url,
            data_period=data_period,
            retrieved_at=retrieved_at,
            quote=quote,
            tags=tags or {},
        )
        self._facts[fact.id] = fact
        return fact

    @property
    def facts(self) -> dict[str, Fact]:
        return dict(self._facts)

    def __len__(self) -> int:
        return len(self._facts)


class TradeFetcher(Protocol):
    def fetch(self, query: TradeQuery, book: FactBook) -> list[str]:
        """Add facts for `query` to `book`. Returns gaps: things it could not find."""
        ...
