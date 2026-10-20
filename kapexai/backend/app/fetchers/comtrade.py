"""UN Comtrade fetcher: one product's annual trade, in total and by partner country.

Uses the free public preview endpoint, which needs no key and returns at most 500 rows:
https://comtradeapi.un.org/public/v1/preview/C/A/HS
Values are kept exactly as Comtrade reports them: `primaryValue` in USD, `netWgt` in kg.
"""

import json
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

from app.catalog import COUNTRY_BY_CODE
from app.fetchers.base import FactBook, FetchError
from app.planner import TradeQuery

PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
SOURCE_NAME = "UN Comtrade"
WORLD = 0
# Partner codes that are not countries: World, Bunkers, Free Zones, Special Categories, Areas n.e.s.
NON_COUNTRY_PARTNERS = {WORLD, 837, 838, 839, 899}
FLOW_CODES = {"export": "X", "import": "M"}
QUOTE_KEYS = ("refYear", "reporterCode", "flowCode", "cmdCode", "partnerCode", "primaryValue", "netWgt")


def _number(row: dict, key: str) -> float | None:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _year(row: dict) -> int | None:
    for key in ("refYear", "period"):
        try:
            return int(row[key])
        except (KeyError, TypeError, ValueError):
            continue
    return None


def _is_total(row: dict) -> bool:
    """Keep only rows that are not split by second partner, customs regime or transport mode."""
    return (
        row.get("partner2Code") in (0, None)
        and row.get("customsCode") in ("C00", None)
        and row.get("motCode") in (0, None)
    )


def _quote(row: dict) -> str:
    return json.dumps({k: row.get(k) for k in QUOTE_KEYS if k in row})


class ComtradeFetcher:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        years: int = 4,
        top_n: int = 5,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.client = client or httpx.Client(timeout=30)
        self.years = years
        self.top_n = top_n
        self.now = now

    def fetch(self, query: TradeQuery, book: FactBook) -> list[str]:
        retrieved_at = self.now()
        # Comtrade lags by a year or more, so ask for several recent years and use the latest.
        periods = [retrieved_at.year - i for i in range(1, self.years + 1)]
        url = httpx.URL(
            PREVIEW_URL,
            params={
                "reporterCode": query.reporter.comtrade_code,
                "period": ",".join(map(str, periods)),
                "cmdCode": query.product.hs_code,
                "flowCode": FLOW_CODES[query.flow],
                "partner2Code": 0,
                "customsCode": "C00",
                "motCode": 0,
                "includeDesc": "true",
            },
        )
        by_year: dict[int, dict[int, dict]] = {}
        for row in self._get(url):
            year, partner = _year(row), row.get("partnerCode")
            if year is not None and isinstance(partner, int):
                by_year.setdefault(year, {})[partner] = row

        what = f"{query.reporter.name}'s {query.flow}s of {query.product.name} (HS {query.product.hs_code})"
        prep = "to" if query.flow == "export" else "from"
        years_with_total = sorted((y for y, rows in by_year.items() if WORLD in rows), reverse=True)
        if not years_with_total:
            return [f"UN Comtrade figures for {what} for {periods[-1]} to {periods[0]}"]

        year = years_with_total[0]
        rows = by_year[year]

        def add(row: dict, key: str, label: str, unit: str, period: int) -> None:
            value = _number(row, key)
            if value is not None:
                book.add(
                    label=label,
                    value=value,
                    unit=unit,
                    source_name=SOURCE_NAME,
                    url=str(url),
                    data_period=str(period),
                    retrieved_at=retrieved_at,
                    quote=_quote(row),
                )

        add(rows[WORLD], "primaryValue", f"Value of {what} {prep} all countries", "USD", year)
        previous = by_year.get(year - 1, {}).get(WORLD)
        if previous is not None:
            add(previous, "primaryValue", f"Value of {what} {prep} all countries", "USD", year - 1)
        add(rows[WORLD], "netWgt", f"Net weight of {what} {prep} all countries", "kg", year)

        partners = sorted(
            (r for code, r in rows.items()
             if code not in NON_COUNTRY_PARTNERS and _number(r, "primaryValue") is not None),
            key=lambda r: _number(r, "primaryValue"),
            reverse=True,
        )
        top = partners[: self.top_n]
        for row in top:
            add(row, "primaryValue", f"Value of {what} {prep} {self._partner_name(row)}", "USD", year)

        gaps = []
        focus = query.focus_partner
        if focus is not None and all(r["partnerCode"] != focus.comtrade_code for r in top):
            row = rows.get(focus.comtrade_code)
            if row is not None and _number(row, "primaryValue") is not None:
                add(row, "primaryValue", f"Value of {what} {prep} {focus.name}", "USD", year)
            else:
                gaps.append(f"UN Comtrade figures for {what} {prep} {focus.name} in {year}")
        return gaps

    def _get(self, url: httpx.URL) -> list[dict]:
        try:
            response = self.client.get(url)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as e:
            raise FetchError(f"UN Comtrade request failed: {e}") from e
        except ValueError as e:
            raise FetchError("UN Comtrade returned a response that is not JSON") from e

        if not isinstance(payload, dict):
            raise FetchError("UN Comtrade returned an unexpected response")
        if payload.get("error"):
            raise FetchError(f"UN Comtrade error: {payload['error']}")
        data = payload.get("data")
        if not isinstance(data, list):
            raise FetchError("UN Comtrade response has no data list")
        return [row for row in data if isinstance(row, dict) and _is_total(row)]

    @staticmethod
    def _partner_name(row: dict) -> str:
        desc = row.get("partnerDesc")
        if isinstance(desc, str) and desc.strip():
            return desc.strip()
        country = COUNTRY_BY_CODE.get(row["partnerCode"])
        return country.name if country else f"partner code {row['partnerCode']}"
