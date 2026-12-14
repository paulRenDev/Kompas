"""Official closing prices from Euronext, free and without a key.

14/12/2026: the scorecard needs closes, and Paul pays for no data ("ik ben
nog niet bereid om te betalen voor bronnen"). Alpha Vantage works in an
interactive session but can't be attached to a routine. Euronext's own
historical download can: live.euronext.com is allowed in the routines'
network settings since 14/12.

Coverage: everything listed on Euronext (Amsterdam XAMS, Paris XPAR,
Brussels XBRU, Lisbon, Dublin, Milan, Oslo). IWDA on Amsterdam is the
scorecard's benchmark. Not covered: Xetra and London. Those stay "onbekend"
unless another free source is available; never estimate a price.

Usage from a routine (curl, user agent "Mozilla/5.0"):
- find the ISIN and MIC: GET search_url("schneider") -> JSON list with
  "isin" and "mic"; pick the listing the call named (XPAR for Paris);
- GET history_url(isin, mic, start, end) -> CSV; parse_history(text) gives
  {date: close}; close_on_or_before(series, day) picks the horizon close.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import quote

BASE = "https://live.euronext.com/en"
IWDA = ("IE00B4L5Y983", "XAMS")  # iShares Core MSCI World, Euronext Amsterdam, EUR


def search_url(query: str) -> str:
    return f"{BASE}/instrumentSearch/searchJSON?q={quote(query)}"


def history_url(isin: str, mic: str, start: str, end: str) -> str:
    """CSV of daily prices between start and end (YYYY-MM-DD), newest first."""
    return (f"{BASE}/ajax/AwlHistoricalPrice/getFullDownloadAjax/{isin}-{mic}"
            f"?format=csv&decimal_separator=.&date_form=d/m/Y&op=&adjusted=Y&base100="
            f"&startdate={start}&enddate={end}")


def parse_history(text: str) -> dict[date, float]:
    """{trading day: close} from the CSV. Header lines are skipped; a row
    without a usable close is left out, never filled in."""
    out: dict[date, float] = {}
    for line in text.lstrip("﻿").splitlines():
        parts = line.strip().split(";")
        if len(parts) < 6 or parts[0].count("/") != 2:
            continue
        try:
            d, m, y = (int(x) for x in parts[0].split("/"))
            close = float(parts[5])
        except ValueError:
            continue
        out[date(y, m, d)] = close
    return out


def close_on_or_before(series: dict[date, float], day: date) -> tuple[date, float] | None:
    """The close on `day`, or on the last trading day before it."""
    earlier = [d for d in series if d <= day]
    if not earlier:
        return None
    d = max(earlier)
    return d, series[d]
