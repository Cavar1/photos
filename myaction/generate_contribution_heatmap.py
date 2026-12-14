#!/usr/bin/env python3
"""Generate a Windows 95-inspired SVG from a GitHub user's contribution calendar."""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any


GRAPHQL_URL = "https://api.github.com/graphql"
GRAPHQL_QUERY = """
query ($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_COLORS = {
    "NONE": "#f8f8f0",
    "FIRST_QUARTILE": "#b6ff00",
    "SECOND_QUARTILE": "#ffe600",
    "THIRD_QUARTILE": "#ff8a00",
    "FOURTH_QUARTILE": "#ff2e63",
}

CELL_SIZE = 12
CELL_GAP = 4
CELL_STEP = CELL_SIZE + CELL_GAP
GRID_X = 106
GRID_Y = 136
SVG_WIDTH = 1040
SVG_HEIGHT = 380


def fetch_calendar(username: str, token: str) -> dict[str, Any]:
    request_body = json.dumps(
        {"query": GRAPHQL_QUERY, "variables": {"login": username}}
    ).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=request_body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "contribution-heatmap-generator",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"GitHub GraphQL request failed with HTTP {error.code}."
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach GitHub GraphQL: {error.reason}") from error
    except json.JSONDecodeError as error:
        raise RuntimeError("GitHub returned an invalid JSON response.") from error

    if result.get("errors"):
        messages = "; ".join(
            item.get("message", "Unknown GraphQL error") for item in result["errors"]
        )
        raise RuntimeError(f"GitHub GraphQL query failed: {messages}")

    user = result.get("data", {}).get("user")
    if user is None:
        raise RuntimeError(f"GitHub user '{username}' was not found or is inaccessible.")

    return user["contributionsCollection"]["contributionCalendar"]


def render_svg(calendar: dict[str, Any], username: str) -> str:
    weeks = calendar.get("weeks", [])
    if not weeks:
        raise ValueError("The contribution calendar did not contain any weeks.")

    safe_username = html.escape(username, quote=True)
    total = int(calendar["totalContributions"])
    days: list[tuple[date, int, str]] = []
    for week in weeks:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            count = int(item["contributionCount"])
            level = item["contributionLevel"]
            if count < 0 or level not in LEVEL_COLORS:
                raise ValueError(f"Invalid contribution data for {item['date']}.")
            days.append((day, count, level))

    days.sort(key=lambda item: item[0])
    week_by_date: dict[date, int] = {}
    for week_index, week in enumerate(weeks):
        for item in week["contributionDays"]:
            week_by_date[date.fromisoformat(item["date"])] = week_index

    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" role="img" aria-labelledby="title description">',
        "<title id=\"title\">GitHub contribution heatmap for " + safe_username + "</title>",
        f'<desc id="description">{total} contributions during the past year, shown as a Windows 95-inspired calendar.</desc>',
        '<rect x="22" y="22" width="1016" height="356" fill="#000000"/>',
        '<rect x="12" y="12" width="1016" height="356" fill="#c0c0c0" stroke="#000000" stroke-width="2"/>',
        '<path d="M14 14h1012v3H14zM14 14v352h3V14z" fill="#ffffff"/>',
        '<path d="M1026 14v352h-3V14zM14 365h1012v-3H14z" fill="#606060"/>',
        '<rect x="24" y="24" width="992" height="34" fill="#000080"/>',
        '<rect x="34" y="32" width="17" height="17" fill="#c0c0c0" stroke="#000000"/>',
        '<path d="M37 35h11v11H37z" fill="#00a0d4"/><path d="M38 36h9v2h-9z" fill="#ffffff"/>',
        f'<text x="60" y="47" fill="#ffffff" font-family="Arial, sans-serif" font-size="17" font-weight="700">{safe_username} - Contributions</text>',
        '<rect x="968" y="31" width="20" height="19" fill="#c0c0c0" stroke="#000000"/>',
        '<path d="M972 46l12-12M972 34l12 12" stroke="#000000" stroke-width="2"/>',
        f'<text x="42" y="91" fill="#111111" font-family="Arial, sans-serif" font-size="25" font-weight="700">{total:,} contributions</text>',
        '<text x="42" y="113" fill="#333333" font-family="Arial, sans-serif" font-size="13">Your activity over the past year</text>',
        '<path d="M38 122h964" stroke="#808080" stroke-width="2"/>',
        '<path d="M38 124h964" stroke="#ffffff" stroke-width="1"/>',
    ]

    previous_month: int | None = None
    for day, _, _ in days:
        if day.day == 1 and day.month != previous_month:
            week_index = week_by_date[day]
            month_name = day.strftime("%b")
            pieces.append(
                f'<text x="{GRID_X + week_index * CELL_STEP}" y="130" '
                f'fill="#222222" font-family="Arial, sans-serif" font-size="12">'
                f"{month_name}</text>"
            )
            previous_month = day.month

    for label, weekday in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        pieces.append(
            f'<text x="48" y="{GRID_Y + weekday * CELL_STEP + 10}" fill="#333333" font-family="Arial, sans-serif" font-size="11">{label}</text>'
        )

    for day, count, level in days:
        week_index = week_by_date[day]
        x = GRID_X + week_index * CELL_STEP
        weekday = (day.weekday() + 1) % 7
        y = GRID_Y + weekday * CELL_STEP
        accessible_label = html.escape(
            f"{count} contributions on {day.isoformat()}", quote=True
        )
        pieces.extend(
            [
                f'<g aria-label="{accessible_label}">',
                f'<title>{accessible_label}</title>',
                f'<rect x="{x + 2}" y="{y + 2}" width="{CELL_SIZE}" height="{CELL_SIZE}" fill="#000000"/>',
                f'<rect x="{x}" y="{y}" width="{CELL_SIZE}" height="{CELL_SIZE}" fill="{LEVEL_COLORS[level]}" stroke="#111111" stroke-width="1"/>',
                "</g>",
            ]
        )

    pieces.extend(
        [
            '<path d="M38 267h964" stroke="#808080" stroke-width="2"/>',
            '<path d="M38 269h964" stroke="#ffffff" stroke-width="1"/>',
            '<text x="42" y="300" fill="#222222" font-family="Arial, sans-serif" font-size="12">More</text>',
        ]
    )
    legend_x = 82
    for level in (
        "NONE",
        "FIRST_QUARTILE",
        "SECOND_QUARTILE",
        "THIRD_QUARTILE",
        "FOURTH_QUARTILE",
    ):
        pieces.extend(
            [
                f'<rect x="{legend_x + 2}" y="289" width="{CELL_SIZE}" height="{CELL_SIZE}" fill="#000000"/>',
                f'<rect x="{legend_x}" y="287" width="{CELL_SIZE}" height="{CELL_SIZE}" '
                f'fill="{LEVEL_COLORS[level]}" stroke="#111111" stroke-width="1"/>',
            ]
        )
        legend_x += 20
    pieces.extend(
        [
            '<text x="193" y="300" fill="#222222" font-family="Arial, sans-serif" font-size="12">Less</text>',
            '<text x="42" y="337" fill="#444444" font-family="Arial, sans-serif" font-size="11">Generated from GitHub contribution activity</text>',
            '<rect x="921" y="319" width="81" height="27" fill="#808080"/>',
            '<rect x="917" y="315" width="81" height="27" fill="#c0c0c0" stroke="#000000"/>',
            '<path d="M919 317h77v3h-77zM919 317v23h3v-23z" fill="#ffffff"/>',
            '<text x="932" y="333" fill="#111111" font-family="Arial, sans-serif" font-size="11" font-weight="700">REFRESH</text>',
            "</svg>",
        ]
    )
    return "\n".join(pieces) + "\n"


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "Cavar1")
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is required to fetch contribution data.", file=sys.stderr)
        return 1

    try:
        calendar = fetch_calendar(username, token)
        svg = render_svg(calendar, username)
    except (RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f"Heatmap generation failed: {error}", file=sys.stderr)
        return 1

    output = Path(__file__).with_name("contribution-heatmap.svg")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
