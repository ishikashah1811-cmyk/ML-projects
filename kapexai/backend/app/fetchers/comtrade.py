"""UN Comtrade fetcher: one product's annual trade, in total and by partner country.

Without a key it uses the free public preview endpoint (at most 500 rows per call). With
COMTRADE_API_KEY set it uses the subscription endpoint, which has higher limits; the key
is sent as a header and never appears in a fact's URL. COMTRADE_DATA_URL overrides either.
Values are kept exactly as Comtrade reports them: `primaryValue` in USD, `netWgt` in kg.
"""

import json
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import datetime, timezone

import httpx

from app.fetchers.base import FactBook, FetchError
from app.planner import TradeQuery
from app.reference import NON_COUNTRY_CODES

log = logging.getLogger(__name__)

PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
KEYED_URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
KEY_HEADER = "Ocp-Apim-Subscription-Key"
SOURCE_NAME = "UN Comtrade"
WORLD = 0
NON_COUNTRY_PARTNERS = NON_COUNTRY_CODES
FLOW_CODES = {"export": "X", "import": "M"}
MEASURES = {"primaryValue": "trade_value", "netWgt": "net_weight"}
ALL = "all countries"
QUOTE_KEYS = ("refYear", "reporterCode", "flowCode", "cmdCode", "partnerCode", "primaryValue", "netWgt")
RETRY_HINT_RE = re.compile(r"try again in (\d+(?:\.\d+)?) second", re.IGNORECASE)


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


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds Comtrade asks us to wait: the Retry-After header, or "Try again in 2 seconds"."""
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        pass
    match = RETRY_HINT_RE.search(response.text)
    return float(match.group(1)) if match else None


class ComtradeFetcher:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        years: int = 4,
        top_n: int = 5,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        api_key: str | None = None,
        url: str | None = None,
        retries: int = 3,
        max_wait: float = 10,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """`retries` and `max_wait` (seconds) cover Comtrade's short rate-limit pauses (429)."""
        self.client = client or httpx.Client(timeout=30)
        self.years = years
        self.top_n = top_n
        self.now = now
        self.retries = retries
        self.max_wait = max_wait
        self.sleep = sleep
        self.api_key = api_key if api_key is not None else os.environ.get("COMTRADE_API_KEY") or None
        self.url = url or os.environ.get("COMTRADE_DATA_URL") or (KEYED_URL if self.api_key else PREVIEW_URL)

    def fetch(self, query: TradeQuery, book: FactBook) -> list[str]:
        retrieved_at = self.now()
        # Comtrade lags by a year or more, so look at several recent years and use the latest.
        periods = [retrieved_at.year - i for i in range(1, self.years + 1)]
        by_year: dict[int, dict[int, dict]] = {}
        source: dict[int, httpx.URL] = {}

        def load(years: list[int]) -> None:
            url = self._url(query, years)
            for row in self._get(url):
                year, partner = _year(row), row.get("partnerCode")
                if year is not None and isinstance(partner, int):
                    by_year.setdefault(year, {})[partner] = row
                    source[year] = url

        if self.api_key:
            load(periods)  # the subscription endpoint takes several years in one request
        else:
            # The free preview takes one year per request ("Maximum number of periods for
            # preview is 1"): newest first, then the year before the first one with data.
            for year in periods:
                load([year])
                if WORLD in by_year.get(year, {}):
                    load([year - 1])
                    break

        desc = query.product.description
        product = f"{desc[:1].lower()}{desc[1:]} (HS {query.product.code})"
        what = f"{query.reporter.name}'s {query.flow}s of {product}"
        prep = "to" if query.flow == "export" else "from"
        years_with_total = sorted((y for y, rows in by_year.items() if WORLD in rows), reverse=True)
        if not years_with_total:
            return [f"UN Comtrade figures for {what} for {periods[-1]} to {periods[0]}"]

        year = years_with_total[0]
        rows = by_year[year]

        focus = query.focus_partner
        # product_name: the page shows beside each figure what product group it counts.
        common = {"source": "comtrade", "reporter": query.reporter.name, "flow": query.flow,
                  "product": query.product.code, "product_name": desc}

        def add(row: dict, key: str, label: str, unit: str, period: int, partner: str) -> None:
            value = _number(row, key)
            if value is not None:
                tags = {**common, "measure": MEASURES[key], "partner": partner}
                if focus is not None and row.get("partnerCode") == focus.code:
                    tags["focus"] = "yes"
                book.add(
                    label=label,
                    value=value,
                    unit=unit,
                    source_name=SOURCE_NAME,
                    url=str(source[period]),
                    data_period=str(period),
                    retrieved_at=retrieved_at,
                    quote=_quote(row),
                    tags=tags,
                )

        add(rows[WORLD], "primaryValue", f"Value of {what} {prep} all countries", "USD", year, ALL)
        previous = by_year.get(year - 1, {}).get(WORLD)
        if previous is not None:
            add(previous, "primaryValue", f"Value of {what} {prep} all countries", "USD", year - 1, ALL)
        add(rows[WORLD], "netWgt", f"Net weight of {what} {prep} all countries", "kg", year, ALL)

        partners = sorted(
            (r for code, r in rows.items()
             if code not in NON_COUNTRY_PARTNERS and _number(r, "primaryValue") is not None),
            key=lambda r: _number(r, "primaryValue"),
            reverse=True,
        )
        top = partners[: self.top_n]
        for row in top:
            name = self._partner_name(row)
            add(row, "primaryValue", f"Value of {what} {prep} {name}", "USD", year, name)

        gaps = []
        if focus is not None and all(r["partnerCode"] != focus.code for r in top):
            row = rows.get(focus.code)
            if row is not None and _number(row, "primaryValue") is not None:
                add(row, "primaryValue", f"Value of {what} {prep} {focus.name}", "USD", year, focus.name)
            else:
                gaps.append(f"UN Comtrade figures for {what} {prep} {focus.name} in {year}")
        return gaps

    def _url(self, query: TradeQuery, years: list[int]) -> httpx.URL:
        return httpx.URL(
            self.url,
            params={
                "reporterCode": query.reporter.code,
                "period": ",".join(map(str, years)),
                "cmdCode": query.product.code,
                "flowCode": FLOW_CODES[query.flow],
                "partner2Code": 0,
                "customsCode": "C00",
                "motCode": 0,
                "includeDesc": "true",
            },
        )

    def _send(self, url: httpx.URL) -> httpx.Response:
        """Waits and asks again when Comtrade asks for a short pause; a long one is left as an error."""
        headers = {KEY_HEADER: self.api_key} if self.api_key else {}
        response = self.client.get(url, headers=headers)
        for attempt in range(self.retries):
            if response.status_code != 429:
                break
            wait = _retry_after(response) or 2.0**attempt
            if wait > self.max_wait:
                break  # a quota, not a pause: report it rather than hang
            log.info("UN Comtrade rate limit; trying again in %g seconds", wait)
            self.sleep(wait)
            response = self.client.get(url, headers=headers)
        return response

    def _get(self, url: httpx.URL) -> list[dict]:
        try:
            response = self._send(url)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as e:
            # Comtrade explains a rejected request in the body; without it a 400 is undiagnosable.
            reason = " ".join(e.response.text.split())[:300] or "no details given"
            raise FetchError(
                f"UN Comtrade rejected the request ({e.response.status_code}): {reason}. URL: {e.request.url}"
            ) from e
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
        return f"partner code {row['partnerCode']}"
