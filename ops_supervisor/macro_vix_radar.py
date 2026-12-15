"""
Zero-API-Cost US Macro Red-News Calendar & CBOE VIX Shadow Radar.
Fetches free public feeds (ForexFactory weekly calendar JSON + CBOE VIX History CSV),
caches locally with configurable TTL, and computes pre-news countdowns in UTC+7.
Runs strictly in SHADOW_RADAR_ONLY mode unless explicitly armed by an operator.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

BKK_TZ = timezone(timedelta(hours=7))
HEADERS = {"User-Agent": "SAPUD-MacroRadar/1.0"}
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CBOE_VIX_CSV = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"


def _fetch_text(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def compute_alert_state(vix_val: float | None, usd_events: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure deterministic alert state classifier (unit-testable offline)."""
    red_upcoming = [e for e in usd_events if e.get("is_red") and e.get("mins_away", -9999) >= -30]
    nxt = red_upcoming[0] if red_upcoming else None
    in_30m = bool(nxt and -30 <= nxt["mins_away"] <= 30)
    pre_2h = bool(nxt and 30 < nxt["mins_away"] <= 120)

    if in_30m and nxt:
        level = "RED"
        label = f"USD RED-NEWS WINDOW (+/-30m): {nxt['title']}"
    elif pre_2h and nxt:
        level = "AMBER"
        label = f"PRE-NEWS ({nxt['mins_away']}m): {nxt['title']}"
    elif vix_val is not None and vix_val >= 28.0:
        level = "AMBER"
        label = f"CBOE VIX STRESS ({vix_val:.2f} >= 28)"
    elif vix_val is not None and vix_val >= 22.0:
        level = "ELEVATED"
        label = f"CBOE VIX ELEVATED ({vix_val:.2f})"
    else:
        level = "GREEN"
        label = "CALM"

    return {
        "alert_level": level,
        "alert_label": label,
        "in_red_window_30m": in_30m,
        "next_red_event": nxt,
        "upcoming_red_count": len(red_upcoming),
    }


def collect_radar(cache_path: Path | None = None, cache_ttl_sec: int = 600) -> dict[str, Any]:
    """Fetches live CBOE VIX + ForexFactory USD High-Impact events with local caching."""
    if cache_path and cache_path.exists() and (time.time() - cache_path.stat().st_mtime) < cache_ttl_sec:
        return json.loads(cache_path.read_text(encoding="utf-8"))

    vix_val: float | None = None
    try:
        raw_lines = _fetch_text(CBOE_VIX_CSV).splitlines()
        lines = [ln.strip() for ln in raw_lines if ln.strip() and not ln.startswith("DATE")]
        if lines:
            vix_val = round(float(lines[-1].split(",")[4]), 2)
    except (urllib.error.URLError, ValueError, IndexError, OSError) as exc:
        logger.warning("CBOE VIX feed unavailable: %s", exc)

    events: list[dict[str, Any]] = []
    now_bkk = datetime.now(BKK_TZ)
    try:
        for item in json.loads(_fetch_text(FF_URL)):
            if str(item.get("country", "")).upper() != "USD":
                continue
            impact = str(item.get("impact", "")).strip()
            if impact not in ("High", "Medium") or not item.get("date"):
                continue
            dt_bkk = datetime.fromisoformat(item["date"]).astimezone(BKK_TZ)
            events.append({
                "title": str(item.get("title", "")).strip(),
                "impact": impact,
                "is_red": impact == "High",
                "time_bkk": dt_bkk.strftime("%Y-%m-%d %H:%M"),
                "ts_utc": int(dt_bkk.timestamp()),
                "mins_away": round((dt_bkk - now_bkk).total_seconds() / 60.0),
            })
        events.sort(key=lambda x: x["ts_utc"])
    except (urllib.error.URLError, ValueError, KeyError, OSError) as exc:
        logger.warning("ForexFactory calendar feed unavailable: %s", exc)

    state = compute_alert_state(vix_val, events)
    payload = {
        "updated_at_bkk": now_bkk.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "SHADOW_RADAR_ONLY",
        "vix": vix_val,
        "usd_events": events,
        **state,
    }
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(cache_path)
    return payload
