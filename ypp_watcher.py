#!/usr/bin/env python3
"""
YouTube Monetization Watcher

Tracks a channel's progress toward YouTube Partner Program (YPP) thresholds.

- Subscribers and public uploads in the last 90 days come from the
  YouTube Data API v3 (needs an API key and channel ID), or from config.
- Qualified watch hours (365 days) and qualified Shorts views (90 days) are not
  available from the public Data API, so you copy them from YouTube Studio
  (Earn tab) into config.json or pass them on the command line.

Thresholds live in thresholds.json and are chosen by date, so the tool switches
to the new rules automatically when they take effect.

Standard library only. Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = "https://www.googleapis.com/youtube/v3"


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

@dataclass
class Stats:
    subscribers: int | None = None
    public_uploads_90d: int | None = None
    watch_hours_365d: float | None = None
    shorts_views_90d: int | None = None
    channel_title: str | None = None


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def active_tiers(thresholds: dict, on: date) -> list[dict]:
    """For each tier id, return the rule with the latest effective_from <= on."""
    chosen: dict[str, dict] = {}
    for tier in thresholds["tiers"]:
        start = date.fromisoformat(tier["effective_from"])
        if start > on:
            continue
        current = chosen.get(tier["id"])
        if current is None or start > date.fromisoformat(current["effective_from"]):
            chosen[tier["id"]] = tier
    return list(chosen.values())


def upcoming_changes(thresholds: dict, on: date) -> list[dict]:
    return sorted(
        (t for t in thresholds["tiers"] if date.fromisoformat(t["effective_from"]) > on),
        key=lambda t: t["effective_from"],
    )


# --------------------------------------------------------------------------
# YouTube Data API (optional)
# --------------------------------------------------------------------------

def _get(endpoint: str, params: dict) -> dict:
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"YouTube API error {exc.code}: {detail}") from None


def fetch_api_stats(api_key: str, channel_id: str, today: date) -> Stats:
    data = _get("channels", {
        "part": "snippet,statistics,contentDetails",
        "id": channel_id,
        "key": api_key,
    })
    items = data.get("items") or []
    if not items:
        raise SystemExit(f"No channel found for ID {channel_id!r}.")
    ch = items[0]
    stats = ch["statistics"]
    subs = None if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0))
    uploads_playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]

    cutoff = datetime.combine(today - timedelta(days=90), datetime.min.time(), tzinfo=timezone.utc)
    count, page = 0, None
    while True:
        params = {"part": "contentDetails", "playlistId": uploads_playlist,
                  "maxResults": 50, "key": api_key}
        if page:
            params["pageToken"] = page
        resp = _get("playlistItems", params)
        older_found = False
        for item in resp.get("items", []):
            published = item["contentDetails"].get("videoPublishedAt")
            if not published:
                continue  # private or deleted
            when = datetime.fromisoformat(published.replace("Z", "+00:00"))
            if when >= cutoff:
                count += 1
            else:
                older_found = True
        page = resp.get("nextPageToken")
        if not page or older_found:
            break

    return Stats(subscribers=subs, public_uploads_90d=count,
                 channel_title=ch["snippet"]["title"])


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------

def pct(value: float | None, target: float) -> float | None:
    if value is None or target <= 0:
        return None
    return min(100.0, 100.0 * value / target)


def bar(p: float | None, width: int = 20) -> str:
    if p is None:
        return "[" + "?" * width + "]"
    filled = round(width * p / 100)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def evaluate(tier: dict, s: Stats) -> dict:
    checks = []

    def add(label, value, target, unit=""):
        if target <= 0:
            return
        checks.append({
            "label": label, "value": value, "target": target, "unit": unit,
            "pct": pct(value, target),
            "met": None if value is None else value >= target,
        })

    add("Subscribers", s.subscribers, tier["subscribers"])
    add("Public uploads (last 90 days)", s.public_uploads_90d, tier["public_uploads_90d"])
    base_met = all(c["met"] for c in checks) if all(c["met"] is not None for c in checks) else None

    routes = []
    for label, value, target in (
        ("Qualified watch hours (last 365 days)", s.watch_hours_365d, tier["watch_hours_365d"]),
        ("Qualified Shorts views (last 90 days)", s.shorts_views_90d, tier["shorts_views_90d"]),
    ):
        routes.append({"label": label, "value": value, "target": target,
                       "pct": pct(value, target),
                       "met": None if value is None else value >= target})
    known_routes = [r for r in routes if r["met"] is not None]
    route_met = True if any(r["met"] for r in known_routes) else (None if len(known_routes) < len(routes) else False)

    if base_met is True and route_met is True:
        eligible = True
    elif base_met is False or route_met is False:
        eligible = False
    else:
        eligible = None
    return {"tier": tier, "checks": checks, "routes": routes, "eligible": eligible}


def fmt(v) -> str:
    if v is None:
        return "unknown"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:,.1f}"
    return f"{int(v):,}"


def render(results: list[dict], s: Stats, today: date, changes: list[dict]) -> str:
    out = []
    title = s.channel_title or "your channel"
    out.append(f"# YouTube monetization status: {title}")
    out.append("")
    out.append(f"_Checked {today.isoformat()}. Watch hours and Shorts views come from YouTube Studio; "
               f"YouTube makes the final eligibility decision._")
    for r in results:
        t = r["tier"]
        status = {True: "ELIGIBLE", False: "not yet", None: "incomplete data"}[r["eligible"]]
        out.append("")
        out.append(f"## {t['name']}: {status}")
        out.append(f"Rules in force since {t['effective_from']}.")
        out.append("")
        out.append("```")
        for c in r["checks"]:
            out.append(f"{c['label']:<40} {bar(c['pct'])} {fmt(c['value']):>12} / {fmt(c['target'])}")
        out.append("Plus ONE of:")
        for c in r["routes"]:
            out.append(f"  {c['label']:<38} {bar(c['pct'])} {fmt(c['value']):>12} / {fmt(c['target'])}")
        out.append("```")
    if changes:
        out.append("")
        out.append("## Upcoming rule changes")
        for t in changes:
            out.append(f"- From {t['effective_from']}, {t['name']}: {t['subscribers']:,} subscribers and "
                       f"{t['watch_hours_365d']:,} watch hours (365 days) or "
                       f"{t['shorts_views_90d']:,} Shorts views (90 days).")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Track progress toward YouTube Partner Program thresholds.")
    p.add_argument("--config", default=str(ROOT / "config.json"), help="Path to config.json")
    p.add_argument("--thresholds", default=str(ROOT / "thresholds.json"))
    p.add_argument("--date", help="Evaluate as of this date (YYYY-MM-DD). Default: today.")
    p.add_argument("--subscribers", type=int)
    p.add_argument("--uploads-90d", type=int)
    p.add_argument("--watch-hours", type=float, help="Qualified watch hours, last 365 days")
    p.add_argument("--shorts-views", type=int, help="Qualified Shorts views, last 90 days")
    p.add_argument("--no-api", action="store_true", help="Do not call the YouTube Data API")
    p.add_argument("--output", help="Also write the report to this Markdown file")
    args = p.parse_args(argv)

    today = date.fromisoformat(args.date) if args.date else date.today()
    cfg_path = Path(args.config)
    cfg = load_json(cfg_path) if cfg_path.exists() else {}
    manual = cfg.get("manual", {})

    s = Stats(
        subscribers=manual.get("subscribers"),
        public_uploads_90d=manual.get("public_uploads_90d"),
        watch_hours_365d=manual.get("watch_hours_365d"),
        shorts_views_90d=manual.get("shorts_views_90d"),
        channel_title=cfg.get("channel_title"),
    )

    api_key = os.environ.get("YT_API_KEY")
    channel_id = os.environ.get("YT_CHANNEL_ID") or cfg.get("channel_id")
    if api_key and channel_id and not args.no_api:
        live = fetch_api_stats(api_key, channel_id, today)
        s.subscribers = live.subscribers if live.subscribers is not None else s.subscribers
        s.public_uploads_90d = live.public_uploads_90d
        s.channel_title = live.channel_title

    # Command-line values win.
    for attr, val in (("subscribers", args.subscribers), ("public_uploads_90d", args.uploads_90d),
                      ("watch_hours_365d", args.watch_hours), ("shorts_views_90d", args.shorts_views)):
        if val is not None:
            setattr(s, attr, val)

    thresholds = load_json(Path(args.thresholds))
    tiers = sorted(active_tiers(thresholds, today), key=lambda t: t["subscribers"])
    results = [evaluate(t, s) for t in tiers]
    report = render(results, s, today, upcoming_changes(thresholds, today))
    print(report)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
