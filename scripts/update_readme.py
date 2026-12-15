#!/usr/bin/env python3
"""Refresh the live-data snapshots in the lshtiaq profile README.

Run daily by .github/workflows/update-readme.yml (and manually from
Actions -> Daily README refresh -> Run workflow, or locally with
`python scripts/update_readme.py`).

What it updates in README.md:
  1. The `v=YYYYMMDD` cache-buster on the dynamic image URLs (stats,
     top-langs, heatmap, streak), so cached copies from GitHub's camo proxy
     and the image services cannot keep serving yesterday's picture.
  2. The stats fallback line between <!-- SNAPSHOT:START --> and
     <!-- SNAPSHOT:END -->, parsed from the live github-readme-stats card.
  3. The activity caption between <!-- ACTIVITY:START --> and
     <!-- ACTIVITY:END -->, computed from GitHub's public contribution calendar.

The script uses only the Python standard library. If one data source cannot
be parsed, that block is left unchanged (with a workflow warning) while the
other block and the cache-buster still update.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = "lshtiaq"
CONTRIBUTIONS_URL = f"https://github.com/users/{USER}/contributions"
DHAKA_TZ = timezone(timedelta(hours=6))  # UTC+6, no daylight saving
USER_AGENT = (
    "Mozilla/5.0 (compatible; lshtiaq-readme-updater/1.0; "
    "+https://github.com/lshtiaq/lshtiaq)"
)
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_README = ROOT / "README.md"

CACHEBUST_RE = re.compile(r"v=(?:__DATE__|\d{8})(?=[&\"])")


def fetch(url: str, attempts: int = 2, timeout: int = 30) -> str:
    """GET a URL as text, retrying once on transient failures."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,image/svg+xml,*/*;q=0.8",
                    "Cache-Control": "no-cache",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < attempts:
                time.sleep(2)
    raise RuntimeError(f"GET {url} failed: {last_error}")


def bump_cache_busters(text: str, stamp: str) -> str:
    """Replace v=YYYYMMDD (or the v=__DATE__ placeholder) with v=<stamp>."""
    return CACHEBUST_RE.sub(f"v={stamp}", text)


def build_stats_block(readme: str, date_str: str) -> str:
    """Parse the live github-readme-stats card and build the snapshot <p>."""
    # The first `api?` srcset in the README is the dark-theme stats card.
    match = re.search(
        r'srcset="(https://github-readme-stats\.vercel\.app/api\?[^"]+)"', readme
    )
    if not match:
        raise RuntimeError("stats card URL not found in README")
    svg = fetch(html.unescape(match.group(1)))
    if "Something went wrong" in svg:
        raise RuntimeError("github-readme-stats returned an error card")

    title_m = re.search(r"<title[^>]*>(.*?)</title>", svg, re.S)
    desc_m = re.search(r"<desc[^>]*>(.*?)</desc>", svg, re.S)
    if not title_m or not desc_m:
        raise RuntimeError("stats card title/description not found")
    title = html.unescape(title_m.group(1)).strip()
    desc = html.unescape(desc_m.group(1)).strip()

    def number(pattern: str) -> str:
        found = re.search(pattern, desc)
        if not found:
            raise RuntimeError(f"could not parse stats card ({pattern})")
        return found.group(1).strip(" ,")

    stars = number(r"Total Stars Earned:\s*([\d,]+)")
    commits = number(r"Total Commits[^:]*:\s*([\d,]+)")
    prs = number(r"Total PRs:\s*([\d,]+)")
    issues = number(r"Total Issues:\s*([\d,]+)")
    rank_m = re.search(r"Rank:\s*([^,]+)$", title)
    if not rank_m:
        raise RuntimeError(f"could not parse rank from card title: {title!r}")
    rank = rank_m.group(1).strip()

    text = (
        f"snapshot {date_str} · ★ {stars} · commits {commits} (last year) · "
        f"PRs {prs} · issues {issues} · rank {rank}"
    )
    return f'<p align="center"><sub><samp>{text}</samp></sub></p>'


def build_activity_block(date_str: str) -> str:
    """Read GitHub's public contribution calendar and build the caption <p>."""
    page = fetch(CONTRIBUTIONS_URL)

    tooltips = {
        found.group(1): html.unescape(re.sub(r"<[^>]+>", "", found.group(2))).strip()
        for found in re.finditer(
            r'<tool-tip\b[^>]*\bfor="([^"]+)"[^>]*>(.*?)</tool-tip>', page, re.S
        )
    }

    day_ids: dict[str, str] = {}
    for tag in re.findall(r"<td\b[^>]*>", page):
        date_m = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        id_m = re.search(r'id="(contribution-day-component-[^"]+)"', tag)
        if date_m and id_m:
            day_ids[date_m.group(1)] = id_m.group(1)

    if len(day_ids) < 365:
        raise RuntimeError(
            f"contribution calendar not found (only {len(day_ids)} days parsed)"
        )

    total = 0
    active_days = 0
    for day_id in day_ids.values():
        tip = tooltips.get(day_id, "")
        count_m = re.match(r"^([\d,]+)\s+contributions?\b", tip)
        count = int(count_m.group(1).replace(",", "")) if count_m else 0
        total += count
        if count > 0:
            active_days += 1

    if total <= 0:
        raise RuntimeError("contribution calendar parsed but total is zero")

    text = (
        f"{total} contributions · {active_days} active days in the last year "
        f"(snapshot {date_str}) · "
        f'<a href="{CONTRIBUTIONS_URL}">open live calendar ↗</a>'
    )
    return f'<p align="center"><sub>📅 {text}</sub></p>'


def replace_block(text: str, name: str, new_block: str) -> str:
    """Replace everything between <!-- NAME:START --> and <!-- NAME:END -->."""
    pattern = re.compile(rf"<!-- {name}:START -->.*?<!-- {name}:END -->", re.S)
    if not pattern.search(text):
        raise RuntimeError(f"markers for {name} not found in README")
    replacement = f"<!-- {name}:START -->\n{new_block}\n<!-- {name}:END -->"
    return pattern.sub(lambda _match: replacement, text, count=1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh README live-data snapshots.")
    parser.add_argument(
        "--readme",
        type=Path,
        default=DEFAULT_README,
        help="Path to README.md (default: repository root README.md)",
    )
    parser.add_argument(
        "--date",
        help="Override date as YYYY-MM-DD in Asia/Dhaka (for local testing only)",
    )
    args = parser.parse_args()

    now = datetime.now(DHAKA_TZ)
    if args.date:
        now = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=DHAKA_TZ)
    date_str = now.strftime("%Y-%m-%d")
    stamp = now.strftime("%Y%m%d")

    readme_path: Path = args.readme
    original = readme_path.read_text(encoding="utf-8")
    text = bump_cache_busters(original, stamp)

    try:
        text = replace_block(text, "SNAPSHOT", build_stats_block(text, date_str))
        print(f"stats snapshot refreshed ({date_str})")
    except Exception as exc:  # noqa: BLE001
        print(f"::warning title=README refresh::stats snapshot left unchanged: {exc}")

    try:
        text = replace_block(text, "ACTIVITY", build_activity_block(date_str))
        print(f"activity snapshot refreshed ({date_str})")
    except Exception as exc:  # noqa: BLE001
        print(f"::warning title=README refresh::activity snapshot left unchanged: {exc}")

    if text != original:
        with readme_path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"{readme_path.name} updated (cache-buster v={stamp})")
    else:
        print(f"{readme_path.name} already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
