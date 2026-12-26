#!/usr/bin/env python3
"""Generate GitHub profile README patch board and Afterflare-inspired SVG art.

Standard library only. Reads GITHUB_TOKEN from the environment (never printed or
stored) unless --sample <file.json> is provided. Deterministic for a given
input dataset and build date.
"""

from __future__ import annotations

import argparse
import bisect
import datetime as dt
import hashlib
import html
import json
import math
import os
import random
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

DEFAULT_USER = "fluffydans"
BOARD_START = "<!-- board:start -->"
BOARD_END = "<!-- board:end -->"
MAX_PATCH_BOARD_ITEMS = 6
WING_WEEKS = 53
WING_BANDS = 7
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
GITHUB_SEARCH_URL = "https://api.github.com/search/issues"
USER_AGENT = "fluffydans-profile-builder/2.0"

FONT_SERIF = (
    "'Didot', 'Bodoni MT', 'Bodoni 72', 'Palatino Linotype', 'Book Antiqua', Georgia, serif"
)
FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
)

MONTH_ABBR = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

# Palette sampled from Firefly • Afterflare:
# Near-black #040814, navy #101d39 / #1c3463, cobalt #27518e / #3c71b1,
# cyan #4da1d4 / #79c5e4, ice #c0e8f5 / #d1e8f5, silver-ivory #f4f5ef,
# mauve-grey #8d96b9, teal wings, and warm gold reserved solely for data & light.
THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg_top": "#040814",
        "bg_mid": "#0c1730",
        "bg_bottom": "#101d39",
        "border": "#1d355f",
        "text_primary": "#f4f5ef",
        "text_secondary": "#c0e8f5",
        "text_muted": "#9cb4cf",
        "navy_deep": "#081126",
        "navy": "#101d39",
        "navy_mid": "#1c3463",
        "cobalt": "#27518e",
        "cobalt_bright": "#3c71b1",
        "cyan": "#4da1d4",
        "cyan_bright": "#79c5e4",
        "teal_deep": "#0f4b5e",
        "teal": "#1e858c",
        "teal_bright": "#48cfc6",
        "ice": "#c0e8f5",
        "ice_pale": "#d1e8f5",
        "ivory": "#f4f5ef",
        "mauve": "#8d96b9",
        "vein": "#6ec2df",
        "vein_dim": "#33689a",
        "glass_inner": "#13294f",
        "glass_mid": "#1b5978",
        "glass_outer": "#2c8c9e",
        "glass_tip": "#53bec6",
        "gold_1": "#9d6a1d",
        "gold_2": "#c98b27",
        "gold_3": "#ebb347",
        "gold_4": "#fce08b",
        "gold_core": "#fff7d9",
        "gold_shaft": "#f6c967",
        "gold_warm": "#d9942a",
        "glass_stroke": "#c0e8f5",
        "prism_gold": "#f6c967",
        "prism_cyan": "#79c5e4",
        "dawn_low": "#c78334",
        "dawn_mid": "#e8b45c",
        "dawn_high": "#f6dfb0",
        "meadow_back": "#0b1630",
        "meadow_front": "#060d1f",
        "lens_stroke": "#4da1d4",
        "lens_inner": "#c0e8f5",
        "state_open": "#79c5e4",
        "state_merged": "#f5c258",
        "pane_mint": "#6fe3d2",
        "pane_teal": "#13888f",
        "pane_cobalt": "#1d5c9c",
        "pane_navy": "#102a58",
        "pane_lilac": "#b7a4e6",
        "vein_root": "#e6fbf6",
        "vein_mid": "#8df0e0",
        "vein_far": "#3fc6d0",
        "vein_tip": "#cfeef5",
        "membrane_op": "0.92",
        "pane_op": "0.86",
        "star": "#d1e8f5",
        "meteor_head": "#f4f5ef",
        "silk": "#f2fffb",
        "sand": "#f7c65c",
        "sand_deep": "#dd8b2e",
        "irid_lilac": "#c3a9f0",
        "irid_peach": "#ffc9a8",
        "glass_edge": "#8fb6e8",
        "glass_line": "#ffffff",
        "cap_dark": "#141c3a",
        "cap_top": "#26345f",
        "cap_edge": "#4a6296",
        "cap_line": "#a9c4ee",
        "vine": "#4fd8e0",
        "vine_leaf": "#a5f3ea",
        "flare": "#e9fffb",
        "flare_mid": "#58d6ff",
        "vein_gold": "#fbf1c4",
        "spark": "#c9fff0",
        "pane_lime": "#dcf58f",
        "flutter": "#f4ee7c",
        "planet": "#081a46",
        "planet_deep": "#050c24",
        "air": "#4aa6ff",
        "neb_violet": "#5a35d6",
        "neb_teal": "#0fa6a0",
        "ray": "#eaf3a6",
    },
    "light": {
        "bg_top": "#f4f5ef",
        "bg_mid": "#ebf2f7",
        "bg_bottom": "#ddebf3",
        "border": "#b9cfe0",
        "text_primary": "#101d39",
        "text_secondary": "#1c3463",
        "text_muted": "#2d4c78",
        "navy_deep": "#101d39",
        "navy": "#1c3463",
        "navy_mid": "#27518e",
        "cobalt": "#27518e",
        "cobalt_bright": "#3c71b1",
        "cyan": "#2b7fa8",
        "cyan_bright": "#4da1d4",
        "teal_deep": "#155d6e",
        "teal": "#1e7c85",
        "teal_bright": "#33a3a0",
        "ice": "#c0e8f5",
        "ice_pale": "#e6f2f8",
        "ivory": "#f4f5ef",
        "mauve": "#667494",
        "vein": "#27518e",
        "vein_dim": "#5888b2",
        "glass_inner": "#c9dfee",
        "glass_mid": "#a9d3e4",
        "glass_outer": "#84c3d1",
        "glass_tip": "#5faeb8",
        "gold_1": "#f0d484",
        "gold_2": "#e3ae35",
        "gold_3": "#c98112",
        "gold_4": "#9e5705",
        "gold_core": "#fff4cc",
        "gold_shaft": "#d68d18",
        "gold_warm": "#a66208",
        "glass_stroke": "#27518e",
        "prism_gold": "#c98316",
        "prism_cyan": "#1e7c85",
        "dawn_low": "#dfb05b",
        "dawn_mid": "#edd08e",
        "dawn_high": "#f8eccd",
        "meadow_back": "#27518e",
        "meadow_front": "#1c3463",
        "lens_stroke": "#3c71b1",
        "lens_inner": "#27518e",
        "state_open": "#27518e",
        "state_merged": "#a8670a",
        "pane_mint": "#d3f3ec",
        "pane_teal": "#8ed3d3",
        "pane_cobalt": "#8fbfe0",
        "pane_navy": "#6f9fcb",
        "pane_lilac": "#d8ccf0",
        "vein_root": "#1e7c85",
        "vein_mid": "#23888f",
        "vein_far": "#27688e",
        "vein_tip": "#3c71b1",
        "membrane_op": "0.86",
        "pane_op": "0.94",
        "star": "#27518e",
        "meteor_head": "#1e7c85",
        "silk": "#ffffff",
        "sand": "#f3bd4f",
        "sand_deep": "#dc8a2c",
        "irid_lilac": "#cdb8f2",
        "irid_peach": "#ffcdae",
        "glass_edge": "#5a7fb5",
        "glass_line": "#ffffff",
        "cap_dark": "#1b2750",
        "cap_top": "#34467c",
        "cap_edge": "#5b77b3",
        "cap_line": "#c3d6f5",
        "vine": "#1e8f98",
        "vine_leaf": "#6fd3cf",
        "flare": "#ffffff",
        "flare_mid": "#6cc9ee",
        "vein_gold": "#b98a35",
        "spark": "#ffffff",
        "pane_lime": "#eef6bb",
        "flutter": "#e8bd35",
        "planet": "#c3dcf0",
        "planet_deep": "#a9cbe6",
        "air": "#6fb4e6",
        "neb_violet": "#b7a2f0",
        "neb_teal": "#7fd6cf",
        "ray": "#f4d589",
    },
}

_CONTROL_OR_BIDI_RE = re.compile(
    r"[\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]"
)
_WHITESPACE_RE = re.compile(r"\s+")
_PR_PATH_RE = re.compile(r"^/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[0-9]+$")
_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_WWW_RE = re.compile(r"(?i)\bwww\.")

_README_CHAR_MAP: dict[str, str] = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
    "@": "&#64;&#8203;",
    "#": "&#35;&#8203;",
    "[": "&#91;",
    "]": "&#93;",
    "(": "&#40;",
    ")": "&#41;",
    "|": "&#124;",
    "`": "&#96;",
    "*": "&#42;",
    "_": "&#95;",
    "~": "&#126;",
    "\\": "&#92;",
}


class BuildError(RuntimeError):
    """Raised when fetching, parsing, or validating profile data fails."""


def sanitize_plain_text(value: Any, max_len: int | None = None) -> str:
    """Normalize arbitrary untrusted text into a single safe line."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = _CONTROL_OR_BIDI_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if max_len is not None and len(text) > max_len:
        cut = text[: max_len - 1]
        if " " in cut and cut.rfind(" ") >= max_len // 2:
            cut = cut[: cut.rfind(" ")]
        text = cut.rstrip(" ,;:-([") + "\u2026"
    return text


def escape_xml_text(value: Any, max_len: int | None = None) -> str:
    """Sanitize and XML-escape text for safe insertion into SVG elements/attrs."""
    clean = sanitize_plain_text(value, max_len=max_len)
    return xml_escape(clean, {'"': "&quot;", "'": "&apos;"})


def sanitize_readme_html_text(value: Any, max_len: int | None = 76) -> str:
    """Escape untrusted API text for GitHub README HTML/Markdown contexts.

    Single-pass character escaping prevents double-escaping entities while
    neutralizing HTML, Markdown delimiters, @mentions, #references, and URLs.
    """
    clean = sanitize_plain_text(value, max_len=max_len)
    clean = clean.replace("://", ":\u200b//")
    clean = _WWW_RE.sub("www\u200b.", clean)
    out = "".join(_README_CHAR_MAP.get(ch, ch) for ch in clean)
    return out.replace("\u200b", "&#8203;")


def sanitize_pr_url(url: Any) -> str | None:
    """Allow only canonical https://github.com/<owner>/<repo>/pull/<num> URLs."""
    if not isinstance(url, str):
        return None
    clean = sanitize_plain_text(url)
    parts = urllib.parse.urlsplit(clean)
    if parts.scheme != "https" or parts.netloc.lower() != "github.com":
        return None
    if parts.username or parts.password or parts.query or parts.fragment:
        return None
    if not _PR_PATH_RE.match(parts.path):
        return None
    return f"https://github.com{parts.path}"


def sanitize_repo_url(repo: str) -> str | None:
    """Return canonical https://github.com/<owner>/<repo> URL if valid."""
    clean = sanitize_plain_text(repo)
    if not _REPO_NAME_RE.match(clean):
        return None
    return f"https://github.com/{clean}"


def parse_iso_date(date_str: str) -> dt.date:
    try:
        return dt.date.fromisoformat(date_str)
    except ValueError as exc:
        raise BuildError(f"Invalid ISO date: {date_str!r}") from exc


def lerp_hex(color_a: str, color_b: str, t: float) -> str:
    """Linearly interpolate two #rrggbb hex colors with t clamped to [0, 1]."""
    k = max(0.0, min(1.0, t))
    ha = color_a.lstrip("#")
    hb = color_b.lstrip("#")
    ra, ga, ba = int(ha[0:2], 16), int(ha[2:4], 16), int(ha[4:6], 16)
    rb, gb, bb = int(hb[0:2], 16), int(hb[2:4], 16), int(hb[4:6], 16)
    r = int(round(ra + (rb - ra) * k))
    g = int(round(ga + (gb - ga) * k))
    b = int(round(ba + (bb - ba) * k))
    return f"#{r:02x}{g:02x}{b:02x}"


def dawn_progress(merged_last_year: int) -> float:
    """Map merged external PR count in the last year onto [0, 1) dawn horizon."""
    n = max(0, int(merged_last_year))
    if n == 0:
        return 0.0
    return 1.0 - math.exp(-n / 4.0)


def _github_request(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 20,
) -> Any:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise BuildError(f"GitHub API HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise BuildError(f"GitHub API network error: {exc.reason}") from exc
    except TimeoutError as exc:
        raise BuildError("GitHub API request timed out") from exc

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise BuildError("GitHub API returned invalid JSON") from exc


def fetch_github_data(username: str, token: str) -> dict[str, Any]:
    """Fetch public contribution calendar (GraphQL) and external PRs (Search API)."""
    if not token or not token.strip():
        raise BuildError("GITHUB_TOKEN environment variable is missing or empty.")

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                weekday
              }
            }
          }
        }
      }
    }
    """
    gql_resp = _github_request(
        GITHUB_GRAPHQL_URL,
        token=token,
        method="POST",
        payload={"query": query, "variables": {"login": username}},
    )
    if not isinstance(gql_resp, dict):
        raise BuildError("Unexpected GraphQL response structure.")
    if gql_resp.get("errors"):
        first = gql_resp["errors"][0]
        msg = sanitize_plain_text(first.get("message", "GraphQL error"), max_len=160)
        raise BuildError(f"GitHub GraphQL error: {msg}")

    user_obj = (gql_resp.get("data") or {}).get("user")
    if not user_obj:
        raise BuildError(f"GitHub user {username!r} not found.")
    calendar = (user_obj.get("contributionsCollection") or {}).get(
        "contributionCalendar"
    )
    if not isinstance(calendar, dict) or "weeks" not in calendar:
        raise BuildError("Missing contributionCalendar in GraphQL response.")

    search_q = f"author:{username} type:pr is:public -user:{username}"
    params = urllib.parse.urlencode(
        {"q": search_q, "sort": "updated", "order": "desc", "per_page": "100"}
    )
    search_resp = _github_request(
        f"{GITHUB_SEARCH_URL}?{params}",
        token=token,
        method="GET",
    )
    if not isinstance(search_resp, dict) or not isinstance(
        search_resp.get("items"), list
    ):
        raise BuildError("Missing items list in GitHub Search API response.")

    return {
        "username": username,
        "calendar": calendar,
        "pull_requests": search_resp["items"],
    }


def normalize_calendar(raw_calendar: Any) -> dict[str, Any]:
    """Validate and normalize contributionCalendar into a 53x7 wing matrix."""
    if not isinstance(raw_calendar, dict):
        raise BuildError("Calendar data must be an object.")
    raw_weeks = raw_calendar.get("weeks")
    if not isinstance(raw_weeks, list):
        raise BuildError("Calendar data missing 'weeks' list.")

    weeks: list[list[dict[str, Any]]] = []
    all_days: list[dict[str, Any]] = []
    for week in raw_weeks:
        if not isinstance(week, dict):
            continue
        raw_days = week.get("contributionDays")
        if not isinstance(raw_days, list):
            continue
        norm_days: list[dict[str, Any]] = []
        for day in raw_days:
            if not isinstance(day, dict):
                continue
            d_str = day.get("date")
            if not isinstance(d_str, str):
                continue
            d_obj = parse_iso_date(d_str)
            count = max(0, int(day.get("contributionCount", 0)))
            weekday = int(day.get("weekday", (d_obj.weekday() + 1) % 7)) % 7
            item = {"date": d_obj.isoformat(), "count": count, "weekday": weekday}
            norm_days.append(item)
            all_days.append(item)
        if norm_days:
            weeks.append(norm_days)

    # Align to exact 53-week x 7-weekday grid (371 cells) for wing symmetry.
    if len(weeks) > WING_WEEKS:
        weeks = weeks[-WING_WEEKS:]
    elif len(weeks) < WING_WEEKS:
        pad_needed = WING_WEEKS - len(weeks)
        first_date = (
            parse_iso_date(weeks[0][0]["date"]) if weeks else dt.date(2026, 1, 4)
        )
        pad_weeks: list[list[dict[str, Any]]] = []
        for w_off in range(pad_needed, 0, -1):
            sun = first_date - dt.timedelta(days=w_off * 7)
            pad_weeks.append(
                [
                    {
                        "date": (sun + dt.timedelta(days=wd)).isoformat(),
                        "count": 0,
                        "weekday": wd,
                    }
                    for wd in range(WING_BANDS)
                ]
            )
        weeks = pad_weeks + weeks

    grid: list[list[dict[str, Any]]] = []
    for w_days in weeks:
        by_wd = {d["weekday"]: d for d in w_days}
        anchor = parse_iso_date(w_days[0]["date"]) - dt.timedelta(
            days=w_days[0]["weekday"]
        )
        col: list[dict[str, Any]] = []
        for wd in range(WING_BANDS):
            if wd in by_wd:
                col.append(by_wd[wd])
            else:
                col.append(
                    {
                        "date": (anchor + dt.timedelta(days=wd)).isoformat(),
                        "count": 0,
                        "weekday": wd,
                    }
                )
        grid.append(col)

    total = sum(d["count"] for d in all_days)
    active_days = sum(1 for d in all_days if d["count"] > 0)
    return {
        "weeks": weeks,
        "grid": grid,  # Always 53 x 7 = 371 cells
        "days": all_days,
        "total": total,
        "active_days": active_days,
        "start_date": all_days[0]["date"] if all_days else "",
        "end_date": all_days[-1]["date"] if all_days else "",
    }


def _extract_external_prs(raw_items: Any, username: str) -> list[dict[str, Any]]:
    """Parse external public PR records (merged or open; drops closed-unmerged)."""
    if not isinstance(raw_items, list):
        raise BuildError("pull_requests must be a list.")

    owner_lower = username.lower()
    cleaned: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue

        repo = item.get("repo")
        if not repo and isinstance(item.get("repository_url"), str):
            prefix = "https://api.github.com/repos/"
            if item["repository_url"].startswith(prefix):
                repo = item["repository_url"][len(prefix) :]
        repo_str = sanitize_plain_text(repo)
        if not _REPO_NAME_RE.match(repo_str):
            continue
        if repo_str.split("/", 1)[0].lower() == owner_lower:
            continue

        pr_url = sanitize_pr_url(item.get("html_url"))
        if not pr_url:
            continue

        merged_at = item.get("merged_at")
        if merged_at is None and isinstance(item.get("pull_request"), dict):
            merged_at = item["pull_request"].get("merged_at")
        merged_at_str = sanitize_plain_text(merged_at) if merged_at else ""

        raw_state = sanitize_plain_text(item.get("state", "")).lower()
        is_merged = bool(merged_at_str) or raw_state == "merged"
        if is_merged:
            state = "merged"
        elif raw_state == "open":
            state = "open"
        else:
            continue

        cleaned.append(
            {
                "repo": repo_str,
                "repo_url": sanitize_repo_url(repo_str),
                "number": int(item.get("number", 0)),
                "title": "" if item.get("title") is None else str(item.get("title")),
                "state": state,
                "merged_at": merged_at_str,
                "updated_at": sanitize_plain_text(item.get("updated_at", "")),
                "html_url": pr_url,
            }
        )
    return cleaned


def normalize_pull_requests(raw_items: Any, username: str) -> list[dict[str, Any]]:
    """Return up to 6 external public PRs: merged first, then open."""
    cleaned = _extract_external_prs(raw_items, username)
    cleaned.sort(key=lambda p: (p["repo"].lower(), -p["number"]))
    cleaned.sort(key=lambda p: p["updated_at"], reverse=True)
    cleaned.sort(
        key=lambda p: p["merged_at"] if p["state"] == "merged" else p["updated_at"],
        reverse=True,
    )
    cleaned.sort(key=lambda p: 0 if p["state"] == "merged" else 1)
    return cleaned[:MAX_PATCH_BOARD_ITEMS]


def count_merged_last_year(
    raw_items: Any, username: str, build_date: dt.date
) -> int:
    """Count external public PRs merged within the last 365 days."""
    cleaned = _extract_external_prs(raw_items, username)
    count = 0
    for pr in cleaned:
        if pr["state"] != "merged":
            continue
        ts = pr["merged_at"] or pr["updated_at"]
        if len(ts) >= 10:
            try:
                m_date = parse_iso_date(ts[:10])
            except BuildError:
                continue
            delta = (build_date - m_date).days
            if -1 <= delta <= 365:
                count += 1
        else:
            count += 1
    return count


def deterministic_rng(tag: str, build_date: dt.date, extra: str = "") -> random.Random:
    seed_bytes = hashlib.sha256(
        f"{tag}|{build_date.isoformat()}|{extra}".encode("utf-8")
    ).digest()
    return random.Random(int.from_bytes(seed_bytes[:8], "big"))


def _cubic(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    mt = 1.0 - t
    return (
        mt * mt * mt * p0
        + 3.0 * mt * mt * t * p1
        + 3.0 * mt * t * t * p2
        + t * t * t * p3
    )


# --- Flowing glass wings -------------------------------------------------------
# A wing is a ribbon around a curved spine: broad near the body, then a thin
# filament that ends in a teardrop. Panes are a staggered hexagon tiling in
# ribbon space, which reads as insect-wing venation once it is bent.


def _smooth_keys(keys: list[tuple[float, float]], u: float) -> float:
    """Cosine interpolation through (u, value) keys."""
    if u <= keys[0][0]:
        return keys[0][1]
    for (u0, a), (u1, b) in zip(keys, keys[1:]):
        if u <= u1:
            k = 0.5 - 0.5 * math.cos(math.pi * (u - u0) / (u1 - u0))
            return a + (b - a) * k
    return keys[-1][1]


class Ribbon:
    """Curved ribbon with arc-length parameter u in [0, 1] and side v in [-1, 1]."""

    def __init__(
        self,
        spine: list[tuple[float, float]],
        width: list[tuple[float, float]],
        mirror_x: float | None = None,
    ) -> None:
        self.width = width
        self.mirror_x = mirror_x
        pts: list[tuple[float, float]] = []
        for i in range(0, len(spine) - 3, 3):
            p0, p1, p2, p3 = spine[i : i + 4]
            for s in range(0 if i == 0 else 1, 61):
                k = s / 60
                pts.append(
                    (
                        _cubic(p0[0], p1[0], p2[0], p3[0], k),
                        _cubic(p0[1], p1[1], p2[1], p3[1], k),
                    )
                )
        dist = [0.0]
        for a, b in zip(pts, pts[1:]):
            dist.append(dist[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.pts = pts
        self.dist = [d / dist[-1] for d in dist]

    def _spine_at(self, u: float) -> tuple[float, float]:
        u = min(1.0, max(0.0, u))
        i = min(max(bisect.bisect_left(self.dist, u), 1), len(self.dist) - 1)
        d0, d1 = self.dist[i - 1], self.dist[i]
        k = (u - d0) / (d1 - d0) if d1 > d0 else 0.0
        (x0, y0), (x1, y1) = self.pts[i - 1], self.pts[i]
        return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k

    def at(self, u: float, v: float) -> tuple[float, float]:
        x, y = self._spine_at(u)
        xa, ya = self._spine_at(u - 0.02)
        xb, yb = self._spine_at(u + 0.02)
        n = math.hypot(xb - xa, yb - ya) or 1.0
        h = _smooth_keys(self.width, u) * v
        x, y = x - (yb - ya) / n * h, y + (xb - xa) / n * h
        return (x if self.mirror_x is None else 2 * self.mirror_x - x), y

    def outline(self, steps: int = 34) -> str:
        us = [i / steps for i in range(steps + 1)]
        return _smooth_path(
            [self.at(u, -1.0) for u in us] + [self.at(u, 1.0) for u in reversed(us)]
        )

    def line(self, u0: float, u1: float, v: float, steps: int = 10) -> str:
        return _smooth_line([self.at(u0 + (u1 - u0) * i / steps, v) for i in range(steps + 1)])

    def branch(self, u0: float, u1: float, v0: float, v1: float) -> str:
        """A vein that leaves the line v0 and bends toward v1."""
        return _smooth_line([self.at(u0 + (u1 - u0) * i / 6, v0 + (v1 - v0) * (i / 6) ** 1.6) for i in range(7)])

    def drop(self, u0: float, u1: float, v: float) -> str:
        us = [u0 + (u1 - u0) * i / 8 for i in range(9)]
        return _smooth_path([self.at(u, -v) for u in us] + [self.at(u, v) for u in reversed(us)])

    def pane(self, u0: float, du: float, lane: int, lanes: int, inset: float = 0.92, lift: float = 0.3) -> str:
        """One rounded hexagonal pane; odd lanes are shifted by half a pane."""
        dv = 2.0 / lanes
        cu = u0 + du * (0.75 if lane % 2 else 0.25)
        cv = -1.0 + dv * (lane + 0.5)
        corners = []
        for ku, kv in (
            (-0.5, -0.5 + lift), (0.0, -0.5 - lift), (0.5, -0.5 + lift),
            (0.5, 0.5 - lift), (0.0, 0.5 + lift), (-0.5, 0.5 - lift),
        ):
            v = max(-0.93, min(0.93, cv + dv * kv * inset))
            corners.append(self.at(cu + du * ku * inset, v))
        # Relative tenths of a pixel keep 371 panes small in the file.
        out: list[str] = []
        here = (0, 0)
        n = len(corners)
        for i, (px, py) in enumerate(corners):
            ax, ay = corners[i - 1]
            bx, by = corners[(i + 1) % n]
            k = 0.22
            start, turn, end = (
                (round(10 * x), round(10 * y))
                for x, y in (
                    (px + (ax - px) * k, py + (ay - py) * k), (px, py), (px + (bx - px) * k, py + (by - py) * k)
                )
            )

            def step(to: tuple[int, int], base: tuple[int, int]) -> str:
                dx, dy = (to[0] - base[0]) / 10, (to[1] - base[1]) / 10
                return f"{dx:g}{',' if dy >= 0 else ''}{dy:g}"

            out.append(f"{'l' if out else 'M'}{step(start, here)}q{step(turn, start)} {step(end, start)}")
            here = end
        return "".join(out) + "z"


def _smooth_line(pts: list[tuple[float, float]]) -> str:
    """Open curve: each inner point is a control point, the curve meets the midpoints."""
    mid = [((x0 + x1) / 2, (y0 + y1) / 2) for (x0, y0), (x1, y1) in zip(pts[1:], pts[2:])]
    return (
        f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
        + "".join(f"Q{cx:.1f},{cy:.1f} {x:.1f},{y:.1f}" for (cx, cy), (x, y) in zip(pts[1:], mid))
        + f"L{pts[-1][0]:.1f},{pts[-1][1]:.1f}"
    )


def _smooth_path(pts: list[tuple[float, float]]) -> str:
    """Closed Catmull-Rom curve as cubic Beziers."""
    n = len(pts)
    out = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        out.append(
            f"C{p1[0] + (p2[0] - p0[0]) / 6:.1f},{p1[1] + (p2[1] - p0[1]) / 6:.1f} "
            f"{p2[0] - (p3[0] - p1[0]) / 6:.1f},{p2[1] - (p3[1] - p1[1]) / 6:.1f} "
            f"{p2[0]:.1f},{p2[1]:.1f}"
        )
    return "".join(out) + "Z"


def _month_spot(
    wing: Ribbon, u: float, sides: tuple[float, ...],
    taken: list[tuple[float, float]], ribbons: list[tuple[float, float]],
) -> tuple[float, float]:
    """Center of a month label beside the wing: the nearest free spot along the edge.

    The half size (28 x 17) includes room for the wings to flap. Wings are never touched;
    the dim ribbons behind them only cost extra.
    """
    best: tuple[float, float, float] | None = None
    for shift in (0.0, 0.03, -0.03, 0.06, -0.06):
        for rank, side in enumerate(sides):
            (x0, y0), (x1, y1) = wing.at(u + shift, 0.0), wing.at(u + shift, side)
            reach = math.hypot(x1 - x0, y1 - y0) or 1.0
            near = [p for p in taken if abs(p[0] - x1) < 100 and abs(p[1] - y1) < 90]
            for step in range(12, 70, 2):
                cx, cy = x1 + (x1 - x0) / reach * step, y1 + (y1 - y0) / reach * step
                if not (40 <= cx <= 806 and 20 <= cy <= 492):
                    break
                if not any(abs(px - cx) < 28 and abs(py - cy) < 17 for px, py in near):
                    behind = any(abs(px - cx) < 22 and abs(py - cy) < 11 for px, py in ribbons)
                    cost = step + 14 * rank + 260 * abs(shift) + 30 * behind
                    if best is None or cost < best[0]:
                        best = (cost, cx, cy)
                    break
    if best is None:
        raise BuildError("No free spot for a month label.")
    return best[1], best[2]


def _pane_color(t: dict[str, str], tag: str, along: float, across: float) -> str:
    """Iridescent glass: pale at the root, teal inside, cobalt at the edge, some lilac.

    The hash keeps every pane's tint stable from day to day.
    """
    r = hashlib.sha256(tag.encode()).digest()
    a, b = r[0] / 255, r[1] / 255
    if a < 0.10:
        return lerp_hex(t["pane_lilac"], t["pane_mint"], b * 0.35)
    root = lerp_hex(t["pane_lime"], t["pane_mint"], min(1.0, along * 3.2 + b * 0.3))
    base = lerp_hex(root, t["pane_teal"], min(1.0, along * 1.7 + a * 0.35))
    edge = lerp_hex(t["pane_cobalt"], t["pane_navy"], b * 0.8)
    return lerp_hex(base, edge, min(1.0, abs(across) ** 1.3 * 0.75 + max(0.0, along - 0.45) * 0.55 + (a - 0.5) * 0.4))


def _merge_panes(panes: list[tuple[str, str]], limit: int = 12) -> str:
    """Draw (color, path) panes as a few combined paths.

    The browser repaints the whole image each frame, so 371 separate elements cost far
    more than a dozen. Colors are reduced to the `limit` most typical ones.
    """
    def rgb(c: str) -> tuple[int, ...]:
        return tuple(int(c[i : i + 2], 16) for i in (1, 3, 5))

    ordered = sorted(panes, key=lambda p: (sum(rgb(p[0])), p[0]))
    size = max(1, math.ceil(len(ordered) / limit))
    out = []
    for i in range(0, len(ordered), size):
        chunk = ordered[i : i + size]
        out.append(f'<path d="{"".join(d for _, d in chunk)}" fill="{chunk[len(chunk) // 2][0]}"/>')
    return "".join(out)


def _wing_defs(t: dict[str, str], cx: float, cy: float, r: float) -> str:
    return f"""<radialGradient id="membrane" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{r}">
      <stop offset="0" stop-color="{t["flare"]}"/><stop offset="0.16" stop-color="{t["pane_lime"]}"/><stop offset="0.38" stop-color="{t["vein_mid"]}"/>
      <stop offset="0.72" stop-color="{t["vein_far"]}"/><stop offset="1" stop-color="{t["vein_tip"]}"/>
    </radialGradient>"""


# Right-hand wing pair of the contribution panel; the left pair is mirrored.
WING_CX = 423.0
UPPER_SPINE = [(433, 230), (520, 214), (536, 72), (676, 112), (742, 132), (790, 170), (806, 236)]
UPPER_WIDTH = [(0, 2), (0.09, 17), (0.24, 47), (0.38, 60), (0.66, 26), (0.82, 2.4), (0.89, 1.8), (0.955, 9), (1, 0.4)]
LOWER_SPINE = [(433, 236), (520, 244), (640, 232), (662, 306), (680, 368), (604, 398), (640, 450), (668, 486), (740, 462), (800, 486)]
LOWER_WIDTH = [(0, 2), (0.09, 17), (0.2, 36), (0.32, 47), (0.60, 28), (0.75, 2.6), (0.84, 2.0), (0.94, 13), (1, 0.4)]
UPPER_DATA, LOWER_DATA = 0.71, 0.61
# Reads like two lines of text: upper wings left to right, then lower wings left to right.
HEADER_WINGS = (
    ([(572, 184), (536, 96), (440, 92), (370, 150), (318, 193), (262, 176), (196, 180), (130, 184), (92, 196), (44, 236)],
     [(0, 2), (0.06, 17), (0.2, 42), (0.36, 40), (0.54, 15), (0.68, 2.6), (0.84, 2), (0.94, 11), (1, 0.4)], 6, 0.55),
    ([(572, 196), (520, 196), (450, 190), (412, 224), (378, 256), (330, 238), (282, 244), (226, 250), (190, 262), (138, 258)],
     [(0, 2), (0.08, 15), (0.24, 28), (0.42, 21), (0.56, 7), (0.66, 2.2), (0.82, 1.8), (0.94, 8), (1, 0.4)], 5, 0.52),
)
WING_ORDER = (("upper", True, 13), ("upper", False, 13), ("lower", True, 13), ("lower", False, 14))


# --- Motion ----------------------------------------------------------------------
# An SVG shown through <img> is repainted as a whole whenever anything in it moves, so
# the number of repaints is what costs. All motion therefore advances on one shared beat
# of 30 steps per second: easing is baked into ten linear pieces per cycle, and _on_beat
# rounds every duration and delay to that beat. Nothing that moves carries a filter.
BEAT = 30
PIECES = 10


def _swing(x: float) -> float:
    """Ease from 0 to 1 and back over x in [0, 2]."""
    return (1 - math.cos(math.pi * x)) / 2


def _frames(name: str, css: Callable[[float], str]) -> str:
    stops = "".join(f"{100 * k // PIECES}%{{{css(k / PIECES)}}}" for k in range(PIECES + 1))
    return f"@keyframes {name}{{{stops}}}"


def _between(prop: str, a: float, b: float, unit: str) -> Callable[[float], str]:
    return lambda x: f"transform:{prop}({a + (b - a) * _swing(x):.2f}{unit})"


def _pulse(low: float) -> Callable[[float], str]:
    return lambda x: f"opacity:{low + (1 - low) * _swing(2 * x):.3f}"


def _on_beat(svg: str) -> str:
    """Round all animation times so that every step of every animation falls on the beat."""

    def cycle(seconds: str) -> tuple[str, int]:
        steps = max(1, round(float(seconds) * BEAT / PIECES))
        return f"{steps * PIECES / BEAT:.6f}".rstrip("0").rstrip("."), steps

    def inline(m: re.Match[str]) -> str:
        length, steps = cycle(m[1])
        return f"animation-duration:{length}s;animation-timing-function:steps({steps})"

    def rule(m: re.Match[str]) -> str:
        length, steps = cycle(m[2])
        return f"animation: {m[1]} {length}s steps({steps}) {m[3]}"

    svg = re.sub(r"(\d)\.0(?!\d)", r"\1", svg)  # 12.0 is 12: about 5% smaller
    svg = re.sub(r"animation-duration:([\d.]+)s", inline, svg)
    svg = re.sub(r"animation: (\w+) ([\d.]+)s (infinite|both)", rule, svg)
    return re.sub(r"animation-delay:(-?[\d.]+)s", lambda m: f"animation-delay:{round(float(m[1]) * BEAT) / BEAT:.4f}s", svg)


AMBIENT_CSS = """
    .fx { animation: driftX 7.3s infinite alternate; }
    .fy { animation: driftY 5.3s infinite alternate; }
    .fb { animation: breathe 3.7s infinite; }
    .tw { animation: shine 3.7s infinite; }
    .beat { animation: beat .66s infinite alternate; }
    .meteor { opacity: 0; }
    """ + "\n    ".join(
    (
        _frames("driftX", _between("translateX", -26, 26, "px")),
        _frames("driftY", _between("translateY", 15, -15, "px")),
        _frames("beat", _between("scaleX", 1, 0.42, "")),
        _frames("shine", _pulse(0.45)),
        _frames("breathe", _pulse(0.38)),
    )
)


def _firefly(x: float, y: float, r: float, i: int, t: dict[str, str]) -> str:
    dx, dy, db = 6.1 + i * 1.3 % 5.0, 4.3 + i * 1.7 % 4.0, 2.9 + i * 0.7 % 2.6
    return (
        f'<g transform="translate({x},{y})"><g class="fx" style="animation-duration:{dx:.1f}s;animation-delay:-{i * 2.3 % 11:.1f}s">'
        f'<g class="fy" style="animation-duration:{dy:.1f}s;animation-delay:-{i * 3.1 % 9:.1f}s">'
        f'<circle r="{r * 4.6:.1f}" fill="url(#goldOrb)" class="fb" style="animation-duration:{db:.1f}s;animation-delay:-{i * 1.9 % 7:.1f}s"/><circle r="{r}" fill="{t["gold_core"]}"/></g></g></g>'
    )


def _sparkle(x: float, y: float, r: float) -> str:
    """Path of a four-point star."""
    k = r * 0.13
    return (
        f"M{x:.1f},{y - r:.1f}L{x + k:.1f},{y - k:.1f}L{x + r:.1f},{y:.1f}L{x + k:.1f},{y + k:.1f}"
        f"L{x:.1f},{y + r:.1f}L{x - k:.1f},{y + k:.1f}L{x - r:.1f},{y:.1f}L{x - k:.1f},{y - k:.1f}Z"
    )


def _twinkles(spots: list[tuple[float, float, float]], color: str) -> str:
    """Star dust: half of it twinkles, half stays still, which halves the repaint cost."""
    still, alive = ("".join(_sparkle(*s) for s in spots[i::2]) for i in range(2))
    pace = 3.7 + len(spots) % 5 * 0.4 + spots[0][0] % 7 * 0.2
    return (
        f'<path d="{still}" fill="{color}" opacity="0.7"/>'
        f'<path d="{alive}" fill="{color}" class="tw" style="animation-duration:{pace:.1f}s"/>'
    )


def _wing_dust(wings: list[Ribbon], end: float, count: int, rng: random.Random) -> list[tuple[float, float, float]]:
    return [
        (*wing.at(rng.uniform(0.1, end), rng.uniform(-0.85, 0.85)), rng.choice((2.2, 2.6, 3.2, 3.2, 4.6)))
        for wing in wings
        for _ in range(count)
    ]


def _butterfly(x: float, y: float, scale: float, tilt: float, i: int, t: dict[str, str]) -> str:
    """Butterfly of light in side view: only the blade-like forewings beat, the tailed fans stay open."""
    near, far, fan_a, fan_b = ((48, -12, 118, -112), (62, -28, 128, -132))[i % 2]
    pace = f"animation-delay:-{i * 0.23:.2f}s"
    wings = "".join(
        f'<g transform="rotate({fore}) scale({s},1)"><use href="#fore" class="beat" style="{pace}"/></g>'
        f'<use href="#hind" transform="rotate({hind}) scale({s},1)"/>'
        for fore, hind, s in ((near, fan_a, 1), (far, fan_b, -0.8))
    )
    trail = "".join(_sparkle(*s) for s in ((-12, 48, 2.6), (-4, 60, 3.6), (-18, 67, 2.2), (-9, 78, 2.6)))
    return (
        f'<g transform="translate({x},{y}) rotate({tilt}) scale({scale * 0.88:.2f})"><g class="fx" style="animation-duration:{6.7 + i * 1.1 % 4:.1f}s;animation-delay:-{i * 2.9 % 11:.1f}s">'
        f'<g class="fy" style="animation-duration:{4.3 + i * 0.7 % 3:.1f}s"><circle cy="-8" r="42" fill="url(#goldOrb)" opacity="0.45"/>'
        f'<path d="{trail}" fill="{t["flutter"]}" opacity="0.8"/><g fill="url(#flit)">{wings}</g></g></g></g>'
    )


def _rays(cx: float, top: float, length: float, spread: float) -> str:
    """Two fans of light falling from above; one breathes, the other is still."""
    fans: list[list[str]] = [[], []]
    for i, (a, w) in enumerate(((-0.95, 0.10), (-0.62, 0.16), (-0.3, 0.09), (-0.06, 0.2), (0.27, 0.1), (0.55, 0.17), (0.92, 0.11))):
        x0, x1, half = cx + a * spread * 0.18, cx + a * spread, w * spread
        for k in (1.6, 1.0, 0.5):
            h = half * k
            fans[i % 2].append(f"M{x0 - h * 0.12:.0f},{top}h{h * 0.24:.0f}L{x1 + h / 2:.0f},{top + length:.0f}h{-h:.0f}Z")
    still, alive = ("".join(f'<path d="{d}"/>' for d in fan) for fan in fans)
    return f'<g fill="url(#ray)">{still}<g class="tw" style="animation-duration:6.1s">{alive}</g></g>'


def _flare(x: float, y: float, scale: float) -> str:
    """The burning core where the wings meet."""
    return f'<g transform="translate({x},{y}) scale({scale})"><circle r="150" fill="url(#flare)" class="glowing"/></g>'


def _bokeh(spots: tuple[tuple[int, int, int], ...]) -> str:
    return "".join(
        f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#bokeh{i % 2})"/>'
        for i, (x, y, r) in enumerate(spots)
    )


def _meteor(x: float, y: float, scale: float, period: int, first: float) -> str:
    """Falling star: invisible most of its period; `first` is seconds until it first shows."""
    total = period * BEAT
    stops = ((0, 0, 0, 5), (5, 0.12, 1, 23), (28, 0.72, 0.9, 12), (40, 1, 0, 1))
    frames = "".join(
        f"{100 * tick / total:.5f}%{{transform:translate({-300 * far:.0f}px,{176 * far:.0f}px);opacity:{light};animation-timing-function:steps({steps})}}"
        for tick, far, light, steps in stops
    )
    return (
        f"<style>@keyframes fall{period}{{{frames}100%{{transform:translate(-300px,176px);opacity:0}}}}</style>"
        f'<g transform="translate({x},{y}) scale({scale})"><g class="meteor" '
        f'style="animation:fall{period} {period}s infinite;animation-delay:{first - period:.1f}s">'
        f'<path d="M0,0Q50,-32 128,-75Q54,-26 0,0Z" fill="url(#meteorTail)"/>'
        f'<circle r="5.5" fill="url(#goldOrb)"/><circle r="1.5" fill="url(#meteorTail)"/></g></g>'
    )


def _ambient_defs(t: dict[str, str]) -> str:
    def glow(name: str, color: str, op: float) -> str:
        return (
            f'<radialGradient id="{name}"><stop offset="0" stop-color="{color}" stop-opacity="{op}"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
        )

    bokeh = "".join(
        f'<radialGradient id="bokeh{i}"><stop offset="0" stop-color="{c}" stop-opacity="0.16"/><stop offset="0.72" stop-color="{c}" stop-opacity="0.34"/>'
        f'<stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
        for i, c in enumerate((t["neb_teal"], t["pane_lime"]))
    )
    return f"""{bokeh}{glow("nebA", t["neb_violet"], 0.42)}{glow("nebB", t["neb_teal"], 0.36)}
    <path id="fore" d="M0,1C-6,-14 -7,-36 3,-64C7,-52 13,-44 13,-33C20,-30 21,-20 15,-14C15,-6 8,0 0,1Z"/>
    <path id="hind" d="M0,0C-8,-6 -10,-14 -7,-19C-5,-22 -2,-21 -1,-19.5C1,-24 6,-23 7,-19C11,-19 12,-14 9,-10C7,-5 3,-1 0,0ZM-1,-18C1,-30 9,-37 21,-37C12,-33 7,-27 5,-17Z"/>
    <radialGradient id="flit" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="60">
      <stop offset="0" stop-color="{t["gold_core"]}"/><stop offset="0.28" stop-color="{t["flutter"]}"/><stop offset="1" stop-color="{t["flutter"]}" stop-opacity="0.6"/>
    </radialGradient>
    <radialGradient id="flare">
      <stop offset="0" stop-color="{t["flare"]}"/><stop offset="0.14" stop-color="{t["flare"]}" stop-opacity="0.8"/>
      <stop offset="0.4" stop-color="{t["flare_mid"]}" stop-opacity="0.34"/><stop offset="1" stop-color="{t["flare_mid"]}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="ray" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{t["ray"]}" stop-opacity="0.16"/><stop offset="0.45" stop-color="{t["ray"]}" stop-opacity="0.05"/>
      <stop offset="1" stop-color="{t["ray"]}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="goldOrb">
      <stop offset="0" stop-color="{t["gold_core"]}" stop-opacity="0.85"/>
      <stop offset="0.3" stop-color="{t["gold_shaft"]}" stop-opacity="0.42"/>
      <stop offset="1" stop-color="{t["gold_warm"]}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="meteorTail" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="128" y2="-75">
      <stop offset="0" stop-color="{t["meteor_head"]}"/><stop offset="0.25" stop-color="{t["cyan_bright"]}" stop-opacity="0.75"/>
      <stop offset="1" stop-color="{t["cyan"]}" stop-opacity="0"/>
    </linearGradient>"""


REDUCED_CSS = "@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }"


def sand_level(day: dt.date) -> float:
    """How much of the calendar year has run through the hourglass, 0 to 1.

    Full above on 1 January, empty above on 31 December, then it is turned over.
    """
    return day.timetuple().tm_yday / dt.date(day.year, 12, 31).timetuple().tm_yday


def _vine(turns: float, y0: float, y1: float) -> tuple[str, str, list[tuple[float, float, float]]]:
    """A vine wound around the hourglass: (front path, back path, leaf spots).

    It is a real helix: the strand passes behind the glass on every half turn.
    """
    curve = [((5, 0), (6, 13), (25, 20), (38, 40)), ((38, 40), (54, 64), (49, 82), (41, 92))]
    side = [
        (_cubic(a[1], b[1], c[1], d[1], k / 20), _cubic(a[0], b[0], c[0], d[0], k / 20))
        for a, b, c, d in curve
        for k in range(21)
    ]

    def radius(y: float) -> float:
        return min(side, key=lambda s: abs(s[0] - abs(y)))[1] + 2.5

    steps = 150
    pts = []
    for i in range(steps + 1):
        k = i / steps
        a = 2 * math.pi * turns * k + 0.5
        y = y0 + (y1 - y0) * k
        pts.append((radius(y) * math.cos(a), y + 7 * math.sin(a), math.sin(a) >= 0))
    front, back = [], []
    for i in range(0, steps):
        (x0, ya, f0), (x1, yb, _) = pts[i], pts[i + 1]
        target = front if f0 else back
        joined = i > 0 and pts[i - 1][2] == f0
        target.append(f"L{x1:.1f},{yb:.1f}" if joined else f"M{x0:.1f},{ya:.1f}L{x1:.1f},{yb:.1f}")
    leaves = []
    for n, i in enumerate(range(6, steps - 4, 11)):
        if pts[i][2]:
            slope = math.degrees(math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0]))
            leaves.append((pts[i][0], pts[i][1], slope + (-42 if n % 2 else 62)))
    return "".join(front), "".join(back), leaves


def _hourglass(t: dict[str, str], level: float) -> str:
    """Hourglass of iridescent glass centred on (0, 0), filled with liquid light.

    `level` (0 to 1) of the light lies below, the rest is still above. On load it settles
    from just short of that level, so a quick look already tells the truth. The shimmer is two sliding wave layers and
    two drifting color clouds behind a clip: gradients only, no filters.
    """
    upper = "M-5,0C-6,-13 -25,-20 -38,-40C-54,-64 -49,-82 -41,-92Q0,-84 41,-92C49,-82 54,-64 38,-40C25,-20 6,-13 5,0Z"
    lower = "M-5,0C-6,13 -25,20 -38,40C-54,64 -49,82 -41,92Q0,102 41,92C49,82 54,64 38,40C25,20 6,13 5,0Z"
    rim = upper[:-1] + lower[:-1]
    low = 97 - 82 * level
    top = -76 + 74 * level
    wave = "M-150,0" + "q12.5,-5 25,0t25,0" * 6 + "V130H-150Z"

    def light(y: float, cls: str, var: str) -> str:
        return (
            f'<g transform="translate(0,{y:.1f})"><g class="{cls}" style="{var}">'
            f'<path d="{wave}" class="slide" fill="{t["sand_deep"]}" opacity="0.6" transform="translate(0,-3)"/>'
            f'<path d="{wave}" class="slide" style="animation-duration:5.3s;animation-direction:reverse" fill="url(#liquid)"/>'
            f'<ellipse rx="46" ry="9" fill="url(#goldOrb)"/></g></g>'
        )

    grains = "".join(
        f'<circle cx="{(-1.2, 0.9, -0.3, 1.3, -0.8)[i % 5]}" r="{(1.5, 1.1, 1.7, 1.2, 1.4)[i % 5]}" class="grain" style="animation-delay:-{i * 0.4:.1f}s"/>'
        for i in range(6)
    )
    vine_front, vine_back, spots = _vine(2.4, 86, -34)
    leaves = "".join(
        f'<path d="M0,0C3,-7 10,-10 17,-8C15,-1 8,4 0,0Z" transform="translate({x:.1f},{y:.1f}) rotate({r:.0f}) scale({0.72 + 0.12 * (i % 3):.2f})"/>'
        for i, (x, y, r) in enumerate(spots)
    )

    def cap(sign: int) -> str:
        """Layered dark band that closes the glass."""
        y = 90 if sign > 0 else -106
        rows = "".join(
            f'<path d="M-{w},{y + dy}Q0,{y + dy + 11} {w},{y + dy}" stroke="{c}" stroke-width="{sw}" opacity="{o}"/>'
            for w, dy, c, sw, o in ((44, 4, t["cap_line"], 1.1, 0.75), (44, 8, t["cap_edge"], 2.2, 0.8), (44, 12, t["cap_line"], 0.9, 0.5))
        )
        lid = "" if sign > 0 else f'<ellipse cy="{y}" rx="43" ry="7" fill="{t["cap_top"]}" stroke="{t["cap_line"]}" stroke-width="1.2"/>'
        return (
            f'<path d="M-43,{y}Q-46,{y + 8} -43,{y + 16}Q0,{y + 27} 43,{y + 16}Q46,{y + 8} 43,{y}Q0,{y + 11} -43,{y}Z" fill="url(#capFill)"/>'
            f'<g fill="none" stroke-linecap="round">{rows}'
            f'<path d="M-36,{y + 4}L-35,{y + 17}" stroke="#ffffff" stroke-width="3" opacity="0.4"/></g>{lid}'
        )

    return f"""
      <clipPath id="upperBulb"><path d="{upper}"/></clipPath><clipPath id="lowerBulb"><path d="{lower}"/></clipPath>
      <ellipse rx="112" ry="150" fill="url(#aura)" class="glowing"/>
      <path d="{upper}{lower}" fill="{t["bg_mid"]}" opacity="0.7"/>
      <path d="{vine_back}" fill="none" stroke="{t["vine"]}" stroke-width="2" opacity="0.6"/>
      <path d="{upper}{lower}" fill="url(#irid)"/>
      <g clip-path="url(#upperBulb)"><circle cx="16" cy="-58" r="42" fill="url(#cloudA)" class="fx"/>{light(top, "drain", f"--up:{-9 * level:.1f}px")}</g>
      <g clip-path="url(#lowerBulb)"><circle cx="-12" cy="52" r="46" fill="url(#cloudB)" class="fx" style="animation-duration:9.1s"/>
        <path d="M-1.3,0H1.3L3,104H-3Z" fill="{t["gold_core"]}" opacity="0.55"/><g fill="{t["gold_core"]}">{grains}</g>
        <ellipse cy="{low:.1f}" rx="34" ry="24" fill="url(#goldOrb)" class="glowing"/>{light(low, "fill", f"--from:{10 * level:.1f}px")}</g>
      <circle r="17" fill="url(#goldOrb)" class="glowing"/>
      <g fill="none" stroke-linecap="round">
        <path d="{rim}" stroke="{t["cyan_bright"]}" stroke-width="7" opacity="0.16"/>
        <path d="{rim}" stroke="{t["glass_edge"]}" stroke-width="2.6" opacity="0.75"/>
        <path d="{rim}" stroke="{t["glass_line"]}" stroke-width="1.1"/>
        <path d="M-42,-76C-45,-64 -38,-48 -27,-35M-40,56C-45,68 -43,78 -39,86" stroke="#ffffff" stroke-width="3.4" opacity="0.75"/>
        <path d="M41,-80C43,-72 41,-62 36,-52M31,44C39,54 42,64 41,74" stroke="#ffffff" stroke-width="1.6" opacity="0.6"/>
      </g>
      {cap(-1)}{cap(1)}
      <path d="{vine_front}" fill="none" stroke="{t["vine"]}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="{vine_front}" fill="none" stroke="{t["vine_leaf"]}" stroke-width="0.9" stroke-linecap="round" transform="translate(-0.4,-0.6)"/>
      <g fill="{t["vine_leaf"]}" stroke="{t["vine"]}" stroke-width="0.8">{leaves}</g>"""


def _hourglass_defs(t: dict[str, str]) -> str:
    def cloud(name: str, color: str) -> str:
        return (
            f'<radialGradient id="{name}"><stop offset="0" stop-color="{color}" stop-opacity="0.75"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
        )

    return f"""<linearGradient id="capFill" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{t["cap_dark"]}"/><stop offset="0.3" stop-color="{t["cap_edge"]}"/><stop offset="0.62" stop-color="{t["cap_dark"]}"/><stop offset="1" stop-color="{t["cap_top"]}"/>
    </linearGradient>
    <linearGradient id="irid" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{t["cyan_bright"]}" stop-opacity="0.5"/><stop offset="0.35" stop-color="{t["irid_lilac"]}" stop-opacity="0.42"/>
      <stop offset="0.6" stop-color="{t["irid_peach"]}" stop-opacity="0.42"/><stop offset="1" stop-color="{t["cyan_bright"]}" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="liquid" gradientUnits="userSpaceOnUse" x1="0" y1="-4" x2="0" y2="84">
      <stop offset="0" stop-color="{t["gold_core"]}"/><stop offset="0.16" stop-color="{t["sand"]}"/><stop offset="1" stop-color="{t["sand_deep"]}"/>
    </linearGradient>
    <radialGradient id="aura">
      <stop offset="0" stop-color="{t["gold_shaft"]}" stop-opacity="0.5"/><stop offset="0.45" stop-color="{t["cyan_bright"]}" stop-opacity="0.2"/>
      <stop offset="1" stop-color="{t["cyan"]}" stop-opacity="0"/>
    </radialGradient>
    {cloud("cloudA", t["irid_lilac"])}{cloud("cloudB", t["irid_peach"])}"""


HOURGLASS_CSS = """
    .grain { animation: pour 2.4s infinite; }
    .slide { animation: slide 3.7s infinite; }
    .fill { animation: fillUp 7s both; }
    .drain { animation: drain 7s both; }
    .glowing { animation: glow 3.9s infinite; }
    """ + "\n    ".join(
    (
        _frames("glow", _pulse(0.72)),
        _frames("slide", lambda x: f"transform:translateX({50 * x - 50:g}px)"),
        _frames("pour", lambda x: f"transform:translateY({108 * x - 4:.1f}px);opacity:{min(1, x * 10):g}"),
        _frames("fillUp", lambda x: f"transform:translateY(calc(var(--from)*{(1 - x) ** 2:.2f}))"),
        _frames("drain", lambda x: f"transform:translateY(calc(var(--up)*{(1 - x) ** 2:.2f}))"),
    )
)


def render_header_svg(
    username: str,
    build_date: dt.date,
    merged_last_year: int,
    theme_name: str,
) -> str:
    """Render composed Afterflare-inspired header scene (846x320).

    Sky shifts from deep cobalt night (0 merged PRs) toward warm golden dawn
    as merged external pull requests in the last year increase.
    """
    t = THEMES[theme_name]
    dawn = dawn_progress(merged_last_year)
    rng = deterministic_rng("header-af", build_date, f"{theme_name}:{merged_last_year}")
    safe_user = escape_xml_text(username)
    # The hook of a serif "f" touches a following "l" even without ligatures.
    wordmark = safe_user.replace("fl", 'f<tspan dx="4">l</tspan>')

    # Interpolate sky stops toward warm dawn along the horizon.
    if theme_name == "dark":
        sky_top = lerp_hex(t["bg_top"], "#0b1936", dawn * 0.65)
        sky_mid = lerp_hex(t["navy"], "#233c68", dawn * 0.72)
        sky_low = lerp_hex(t["navy_mid"], t["dawn_low"], dawn * 0.78)
        horizon_glow_col = lerp_hex(t["cobalt_bright"], t["dawn_mid"], dawn)
        horizon_core_col = lerp_hex(t["cyan_bright"], t["dawn_high"], dawn)
        horizon_op = 0.24 + 0.56 * dawn
        star_scale = max(0.28, 1.0 - 0.65 * dawn)
    else:
        sky_top = lerp_hex(t["bg_top"], "#faf6ea", dawn * 0.65)
        sky_mid = lerp_hex(t["bg_mid"], "#f5ecda", dawn * 0.70)
        sky_low = lerp_hex(t["bg_bottom"], t["dawn_mid"], dawn * 0.68)
        horizon_glow_col = lerp_hex(t["cyan_bright"], t["dawn_low"], dawn)
        horizon_core_col = lerp_hex(t["ice"], t["dawn_high"], dawn)
        horizon_op = 0.22 + 0.48 * dawn
        star_scale = max(0.18, 0.55 - 0.35 * dawn)

    # Quiet stars in the upper night sky (restrained).
    stars: list[list[str]] = [[], [], []]
    for i in range(40):
        sx = rng.uniform(30.0, 816.0)
        sy = rng.uniform(16.0, 175.0)
        if sx < 320 and 95 < sy < 195:
            continue
        sr = rng.uniform(0.6, 1.35)
        op = rng.uniform(0.20, 0.58) * star_scale
        stars[i % 3].append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.2f}" '
            f'fill="{t["ice"] if theme_name == "dark" else t["cobalt"]}" '
            f'opacity="{op:.2f}"/>'
        )

    # Meadow grass in three groups that sway at different speeds.
    grass: list[list[str]] = [[], [], []]
    for i in range(62):
        rx = 12.0 + i * 13.6 + rng.uniform(-3.0, 3.0)
        rh = rng.uniform(12.0, 38.0)
        lean = rng.uniform(-6.0, 9.0)
        grass[i % 3].append(f"M{rx:.1f},320Q{rx + lean * 0.4:.1f},{320 - rh * 0.55:.1f} {rx + lean:.1f},{320 - rh:.1f}")
    reeds = "".join(
        f'<path d="{"".join(blades)}" class="sway" style="animation-duration:{(4.7, 5.9, 6.7)[i]}s;animation-delay:-{i * 1.7:.1f}s"/>'
        for i, blades in enumerate(grass)
    )

    # Two flowing glass wings; a glint runs through the panes from root to tip.
    wings: list[str] = []
    for idx, (spine, width, count, end) in enumerate(HEADER_WINGS):
        wing = Ribbon(spine, width)
        du = (end - 0.04) / (count + 0.25)
        panes = _merge_panes(
            [
                (_pane_color(t, f"h{idx}:{c}:{lane}", c / count, (lane - 2) / 2), wing.pane(0.04 + du * c, du, lane, 5, lift=0.4))
                for c in range(count)
                for lane in range(5)
            ]
        )
        glint = "".join(
            f'<path d="{"".join(wing.pane(0.04 + du * c, du, lane, 5, lift=0.4) for lane in range(5))}" class="glint" style="animation-delay:{c * 0.42 - 9 + idx * 1.6:.2f}s"/>'
            for c in range(count)
        )
        veins = [wing.line(0.02, end + 0.1, v) for v in (-0.5, 0.06, 0.55)]
        veins += [wing.branch(u, u + 0.16, v, v + d) for u, v, d in ((0.12, -0.5, -0.4), (0.24, 0.06, -0.4), (0.3, 0.55, 0.36))]
        silk = f'<path d="{"".join(veins)}"/>'
        dust = _wing_dust([wing], end, 18, deterministic_rng("hdust", build_date, str(idx)))
        wings.append(
            f'<g class="wave" style="animation-duration:{(6.7, 5.3)[idx]}s;animation-delay:-{(0, 2.9)[idx]}s">'
            f'<path d="{wing.outline(40)}" fill="url(#membrane)" fill-opacity="{t["membrane_op"]}" stroke="{t["vein_root"]}" stroke-width="1.1" stroke-opacity="0.7"/>'
            f'<g fill-opacity="{t["pane_op"]}">{panes}</g><g fill="{t["silk"]}">{glint}</g>'
            f'<g fill="none" stroke="{t["vein_gold"]}" stroke-width="1.3" stroke-linecap="round" stroke-opacity="0.8">{silk}</g>{_twinkles(dust, t["spark"])}'
            f'<path d="{wing.drop(0.89, 0.985, 0.55)}" fill="{t["pane_cobalt"]}" opacity="0.8"/></g>'
        )

    back = Ribbon(
        [(572, 190), (500, 150), (430, 176), (360, 214), (300, 244), (240, 214), (170, 222), (120, 228), (70, 262), (10, 270)],
        [(0, 3), (0.22, 30), (0.45, 13), (0.62, 2.4), (0.82, 2), (0.93, 7), (1, 0.4)],
    )
    wings.append(
        f'<g class="wave" style="animation-duration:8.3s;animation-delay:-4s"><path d="{back.outline()}" '
        f'fill="{t["pane_navy"]}" stroke="{t["vein_far"]}" opacity="0.7"/></g>'
    )
    flies = "".join(
        _firefly(x, y, r, i, t)
        for i, (x, y, r) in enumerate(
            [(410, 116, 3.0), (372, 268, 2.2), (480, 262, 2.6), (704, 238, 3.2), (762, 176, 2.1), (668, 60, 2.4), (262, 284, 2.3), (120, 268, 1.8), (806, 262, 2.6), (512, 70, 1.7)]
        )
    )
    meteors = _meteor(800, 26, 1.0, 13, 1.5) + _meteor(560, 14, 0.75, 19, 7) + _meteor(836, 96, 0.6, 29, 14)

    butterflies = "".join(
        _butterfly(x, y, s, tilt, i, t)
        for i, (x, y, s, tilt) in enumerate(((752, 112, 0.8, 24), (398, 58, 0.42, -20), (690, 226, 0.5, -26), (316, 262, 0.55, 18), (806, 212, 0.38, 14), (64, 236, 0.42, -22)))
    )

    # Subtle horizon state whisper (plain sentence case, no tracked caps, no middle dots).
    if merged_last_year == 0:
        sky_caption = "Cobalt night"
    elif dawn < 0.35:
        sky_caption = "First ember of dawn"
    elif dawn < 0.72:
        sky_caption = "Horizon warming toward dawn"
    else:
        sky_caption = "Afterflare dawn"

    lens_op = "0.64" if theme_name == "dark" else "0.56"
    prism_op = "0.90" if theme_name == "dark" else "0.86"

    return _on_beat(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 846 320" width="846" height="320" role="img" aria-labelledby="hdr-title hdr-desc">
  <title id="hdr-title">{safe_user}</title>
  <desc id="hdr-desc">Composed scene for {safe_user} featuring an optical lens ring, thin prismatic crescent, hourglass with a pouring shaft of warm gold light, a sweeping translucent teal butterfly wing, and a cobalt meadow sky ({escape_xml_text(sky_caption)}).</desc>
  <defs>
    <linearGradient id="skyGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{sky_top}"/>
      <stop offset="56%" stop-color="{sky_mid}"/>
      <stop offset="100%" stop-color="{sky_low}"/>
    </linearGradient>
    <radialGradient id="horizonGlow" cx="64%" cy="86%" r="54%">
      <stop offset="0%" stop-color="{horizon_core_col}" stop-opacity="{horizon_op:.2f}"/>
      <stop offset="48%" stop-color="{horizon_glow_col}" stop-opacity="{horizon_op * 0.55:.2f}"/>
      <stop offset="100%" stop-color="{sky_mid}" stop-opacity="0"/>
    </radialGradient>
    {_ambient_defs(t)}
    {_wing_defs(t, 572, 188, 640)}
    <linearGradient id="lensBand" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t["glass_stroke"]}" stop-opacity="0.52"/>
      <stop offset="38%" stop-color="{t["cyan"]}" stop-opacity="0.28"/>
      <stop offset="70%" stop-color="{t["cobalt"]}" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="{t["cyan_bright"]}" stop-opacity="0.46"/>
    </linearGradient>
    <linearGradient id="prismArc" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t["prism_gold"]}" stop-opacity="0.94"/>
      <stop offset="30%" stop-color="{t["gold_shaft"]}" stop-opacity="0.82"/>
      <stop offset="56%" stop-color="{t["ice"] if theme_name == "dark" else t["ivory"]}" stop-opacity="0.92"/>
      <stop offset="78%" stop-color="{t["prism_cyan"]}" stop-opacity="0.82"/>
      <stop offset="100%" stop-color="{t["cobalt_bright"]}" stop-opacity="0.22"/>
    </linearGradient>
    {_hourglass_defs(t)}
    <linearGradient id="goldShaft" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["gold_shaft"]}" stop-opacity="0"/>
      <stop offset="16%" stop-color="{t["gold_shaft"]}" stop-opacity="0.84"/>
      <stop offset="52%" stop-color="{t["gold_core"]}" stop-opacity="0.98"/>
      <stop offset="84%" stop-color="{t["gold_shaft"]}" stop-opacity="0.88"/>
      <stop offset="100%" stop-color="{t["gold_warm"]}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="mistPath" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["ice"]}" stop-opacity="0"/>
      <stop offset="32%" stop-color="{horizon_core_col}" stop-opacity="{0.26 + 0.34 * dawn:.2f}"/>
      <stop offset="66%" stop-color="{t["gold_core"] if dawn > 0.25 else t["ice"]}" stop-opacity="{0.36 + 0.34 * dawn:.2f}"/>
      <stop offset="100%" stop-color="{t["cyan"]}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="textRule" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["gold_shaft"]}" stop-opacity="0.94"/>
      <stop offset="56%" stop-color="{t["cyan_bright"]}" stop-opacity="0.68"/>
      <stop offset="100%" stop-color="{t["cyan"]}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="hdrFrame">
      <rect x="0.5" y="0.5" width="845" height="319" rx="8"/>
    </clipPath>
  </defs>
  <style>
    .wordmark {{ font: 400 65px {FONT_SERIF}; fill: {t["text_primary"]}; letter-spacing: 0.022em; font-variant-ligatures: none; }}
    .sky-note {{ font: 400 20px {FONT_SERIF}; fill: {t["text_secondary"]}; font-style: italic; font-variant-ligatures: none; }}
    .wave {{ transform-origin: 572px 188px; animation: wave 6.7s infinite alternate; }}
    .glint {{ opacity: 0; animation: glint 9s infinite; }}
    .beam {{ animation: glow 5.9s infinite; }}
    .pulse {{ animation: pulse 4.7s infinite; }}
    .orbit {{ transform-origin: 576px 176px; animation: spin 23s infinite; }}
    .sway {{ transform-origin: 0 320px; animation: sway 5.9s infinite alternate; }}
    .tw-0 {{ animation: shine 4.2s infinite; }}
    .tw-1 {{ animation: shine 5.8s infinite; }}
    .tw-2 {{ animation: shine 6.8s infinite; }}
    {_frames("wave", lambda x: f"transform:rotate({3.2 * _swing(x) - 1.5:.2f}deg) scaleY({0.95 + 0.11 * _swing(x):.3f})")}
    {_frames("glint", lambda x: f"opacity:{0.5 if x == 0.1 else 0}")}
    {_frames("pulse", lambda x: f"transform:translateY({-215 + 380 * min(1, x / 0.7) ** 1.5:.0f}px)")}
    {_frames("spin", lambda x: f"transform:rotate({360 * x:g}deg)")}
    {_frames("sway", _between("skewX", -5, 6, "deg"))}{AMBIENT_CSS}{HOURGLASS_CSS}
    {REDUCED_CSS}
  </style>

  <g clip-path="url(#hdrFrame)">
    <!-- Sky & data-driven dawn horizon -->
    <rect x="0" y="0" width="846" height="320" fill="url(#skyGrad)"/>
    <rect x="0" y="0" width="846" height="320" fill="url(#horizonGlow)"/>
    <ellipse cx="190" cy="120" rx="330" ry="190" fill="url(#nebA)"/><ellipse cx="640" cy="200" rx="330" ry="210" fill="url(#nebB)"/>
    {"".join(f'<g class="tw-{i}">{"".join(s)}</g>' for i, s in enumerate(stars))}
    {_rays(590, -10, 330, 300)}

    <!-- Grand optical lens ring (cropped by top and bottom edges) -->
    <g opacity="{lens_op}">
      <circle cx="576" cy="176" r="244" fill="none" stroke="url(#lensBand)" stroke-width="26"/>
      <circle cx="576" cy="176" r="258" fill="none" stroke="{t["lens_stroke"]}" stroke-width="1.3" opacity="0.68"/>
      <circle cx="576" cy="176" r="230" fill="none" stroke="{t["lens_inner"]}" stroke-width="1.15" opacity="0.56"/>
      <circle cx="576" cy="176" r="196" fill="none" stroke="{t["lens_stroke"]}" stroke-width="0.9" stroke-dasharray="3 10" opacity="0.46"/>
      <circle cx="576" cy="176" r="244" fill="none" stroke="{t["silk"]}" stroke-width="3" stroke-linecap="round" stroke-dasharray="130 1403" class="orbit"/>
      <path d="M 366,48 A 244,244 0 0,0 364,302" fill="none" stroke="{t["glass_stroke"]}" stroke-width="3.0" opacity="0.42" stroke-linecap="round"/>
      <path d="M 784,56 A 244,244 0 0,1 786,292" fill="none" stroke="{t["cyan_bright"]}" stroke-width="2.6" opacity="0.38" stroke-linecap="round"/>
    </g>

    <!-- Thin prismatic crescent arc sweeping behind the hourglass -->
    <g opacity="{prism_op}">
      <path d="M 418,16 C 550,24 684,116 724,284 C 682,132 562,46 418,16 Z" fill="url(#prismArc)" stroke="url(#prismArc)" stroke-width="7" stroke-opacity="0.16"/>
      <path d="M 422,18 C 554,30 676,124 716,282" fill="none" stroke="{t["prism_gold"]}" stroke-width="1.75" opacity="0.80" stroke-linecap="round"/>
      <path d="M 442,26 C 566,42 670,134 706,282" fill="none" stroke="{t["prism_cyan"]}" stroke-width="1.35" opacity="0.68" stroke-linecap="round"/>
      <circle cx="634" cy="82" r="46" fill="url(#goldOrb)" opacity="{0.60 + 0.35 * dawn:.2f}"/>
    </g>

    <g>{meteors}</g>
    <g transform="translate(0, -20)">{"".join(reversed(wings))}</g>

    {_flare(574, 162, 0.92)}

    <!-- Hourglass with piercing warm gold light shaft (tilted subtly) -->
    <g transform="translate(576, 158) rotate(13) scale(0.92)">
      <g class="beam">
        <ellipse cy="-30" rx="44" ry="215" fill="url(#goldOrb)" opacity="0.62"/>
        <path d="M -6,-200 L 6,-200 L 2,-2 L 9,96 L -9,96 L -2,-2 Z" fill="url(#goldShaft)"/>
        <path d="M -2,-200 L 2,-200 L 0.8,-2 L 3,94 L -3,94 L -0.8,-2 Z" fill="{t["gold_core"]}" opacity="0.94"/>
      </g>
      <clipPath id="shaft"><path d="M -9,-200 L 9,-200 L 3,-2 L 12,96 L -12,96 L -3,-2 Z"/></clipPath>
      <g clip-path="url(#shaft)"><ellipse rx="26" ry="46" fill="url(#goldOrb)" class="pulse"/></g>
      {_hourglass(t, sand_level(build_date))}
    </g>

    <!-- Meadow silhouette & luminous path -->
    <path d="M 0,278 C 165,264 335,286 508,266 C 638,252 752,258 846,272 L 846,320 L 0,320 Z"
          fill="{t["meadow_back"]}" opacity="0.92"/>
    <path d="M 110,308 C 280,294 460,282 612,286 C 698,288 768,298 836,314"
          fill="none" stroke="url(#mistPath)" stroke-width="12" stroke-linecap="round"/>
    <path d="M 0,296 C 210,286 410,300 620,288 C 728,282 796,288 846,294 L 846,320 L 0,320 Z"
          fill="{t["meadow_front"]}"/>
    <g fill="none" stroke="{t["meadow_front"]}" stroke-width="1.4" stroke-linecap="round">{reeds}</g>

    <!-- Floating soft gold firefly orbs -->
    {_bokeh(((24, 292, 24), (74, 306, 12), (828, 286, 22), (786, 306, 10), (816, 40, 8)))}
    <g>{flies}</g><g>{butterflies}</g>

    <!-- Left typography set cleanly in unobstructed upper-left sky -->
    <text x="46" y="102" class="wordmark">{wordmark}</text>
    <path d="M 48,122 L 194,122 C 208,122 216,115 228,122 C 240,129 250,122 268,122"
          fill="none" stroke="url(#textRule)" stroke-width="1.6" stroke-linecap="round"/>
    <text x="48" y="152" class="sky-note">{escape_xml_text(sky_caption)}</text>
  </g>
  <rect x="0.5" y="0.5" width="845" height="319" rx="8" fill="none" stroke="{t["border"]}" stroke-width="1"/>
</svg>
''')


def render_wings_svg(
    calendar: dict[str, Any], build_date: dt.date, theme_name: str
) -> str:
    """Render the contribution wings: 371 glass panes on four flowing wings (846x560)."""
    t = THEMES[theme_name]
    grid: list[list[dict[str, Any]]] = calendar["grid"]
    active_days: int = calendar["active_days"]

    wings: list[str] = []
    ribbons: list[Ribbon] = []
    backs: list[tuple[float, float]] = []
    months: dict[tuple[int, int], dict[int, list[float]]] = {}
    week = 0
    for idx, (kind, left, weeks) in enumerate(WING_ORDER):
        spine, width, data_len = (
            (UPPER_SPINE, UPPER_WIDTH, UPPER_DATA) if kind == "upper" else (LOWER_SPINE, LOWER_WIDTH, LOWER_DATA)
        )
        wing = Ribbon(spine, width, WING_CX if left else None)
        start = 0.085
        du = (data_len - start) / (weeks + 0.25)
        quiet: list[tuple[str, str]] = []
        lit: list[str] = []
        for w in range(weeks):
            slot = weeks - 1 - w if left else w  # slot 0 touches the body
            for day in range(WING_BANDS):
                count = grid[week + w][day]["count"]
                d = wing.pane(start + du * (slot + 0.25), du, day, WING_BANDS)
                along = slot / weeks
                across = (day - 3) / 3
                if count == 0:
                    quiet.append((_pane_color(t, f"{idx}:{slot}:{day}", along, across), d))
                    continue
                level = 1 if count <= 2 else 2 if count <= 5 else 3 if count <= 9 else 4
                gx, gy = wing.at(start + du * (slot + (1.0 if day % 2 else 0.5)), -1 + (2 * day + 1) / WING_BANDS)
                lit.append(
                    f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{(12, 17, 23, 31)[level - 1]}" fill="url(#goldOrb)"/>'
                    f'<path d="{d}" fill="{t[f"gold_{level}"]}" stroke="{t["gold_core"]}" stroke-width="0.9"/>'
                )
        for w in range(weeks):
            day = parse_iso_date(grid[week + w][3]["date"])
            months.setdefault((day.year, day.month), {}).setdefault(idx, []).append(
                start + du * ((weeks - 1 - w if left else w) + 0.5)
            )
        ribbons.append(wing)
        week += weeks
        back = Ribbon(
            [(436, 230), (530, 196), (610, 170), (690, 196), (728, 210), (760, 214), (792, 198)]
            if kind == "upper"
            else [(436, 240), (520, 280), (548, 350), (530, 408), (524, 446), (560, 470), (604, 508)],
            [(0, 8), (0.3, 21), (0.62, 9), (0.8, 1.6), (0.93, 5), (1, 0.4)],
            WING_CX if left else None,
        )
        backs += [back.at(i / 60, v) for i in range(61) for v in (-1.0, 0.0, 1.0)]
        trunk = "".join(wing.line(0.02, data_len + 0.1, v) for v in (-0.5, 0.06, 0.55))
        twigs = "".join(
            wing.branch(u, u + 0.2, v, v + d)
            for u, v, d in ((0.14, -0.5, -0.42), (0.3, -0.5, 0.4), (0.2, 0.06, -0.4), (0.38, 0.06, 0.38), (0.26, 0.55, 0.38), (0.46, 0.55, -0.34))
        )
        dust = _wing_dust([wing], data_len + 0.04, 22, deterministic_rng("dust", build_date, str(idx)))
        turn = "flapL" if left else "flapR"
        wings.append(
            f'<g class="{turn}" style="animation-duration:{(6.1, 6.1, 7.1, 7.1)[idx]}s;animation-delay:-{(0, 0, 2.6, 2.6)[idx]}s">'
            f'<path d="{back.outline(18)}" fill="{t["pane_navy"]}" stroke="{t["vein_far"]}" stroke-width="1" opacity="0.62"/>'
            f'<path d="{wing.outline()}" fill="url(#membrane)" fill-opacity="{t["membrane_op"]}" stroke="{t["vein_root"]}" stroke-width="1.1" stroke-opacity="0.75"/>'
            f'<g fill-opacity="{t["pane_op"]}">{_merge_panes(quiet)}</g>'
            f'<g fill="none" stroke="{t["vein_gold"]}" stroke-linecap="round"><path d="{trunk}" stroke-width="1.5" stroke-opacity="0.85"/>'
            f'<path d="{twigs}" stroke-width="0.8" stroke-opacity="0.7"/></g>{_twinkles(dust, t["spark"])}'
            f'<path d="{wing.drop(0.9, 0.985, 0.55)}" fill="{t["pane_cobalt"]}" opacity="0.8"/>'
            f'<g class="lit">{"".join(lit)}</g></g>'
        )

    # Each month is written once, on the wing that holds most of it, along the outer edge.
    labels: list[str] = []
    taken = [r.at(i / 90, v / 4) for r in ribbons for i in range(91) for v in range(-4, 5)]
    taken += [(105.0 + x, 30.0) for x in range(-70, 71, 14)]  # heading
    taken += [(WING_CX + x, y) for x in range(-36, 37, 12) for y in range(142, 325, 12)]
    for (year, month), where in months.items():
        idx, spots = max(where.items(), key=lambda kv: (len(kv[1]), kv[0]))
        if len(spots) < 2:
            continue
        u = sum(spots) / len(spots)
        lower = WING_ORDER[idx][0] == "lower"
        # Upper wings are labelled above. Lower ones outside, or inside near the body.
        sides = (-1.0,) if not lower else (1.0, -1.0) if u < 0.27 else (-1.0, 1.0)
        cx, cy = _month_spot(ribbons[idx], u if lower else max(u, 0.27), sides, taken, backs)
        taken += [(cx + x, cy + y) for x in (-14, 0, 14) for y in (-5, 5)]
        now = " now" if (year, month) == max(months) else ""
        labels.append(
            f'<text x="{cx:.1f}" y="{cy + 6:.1f}" text-anchor="middle" class="month{now}">{MONTH_ABBR[month - 1]}</text>'
        )

    if active_days == 0:
        status_note = "Quiet year"
    elif active_days == 1:
        status_note = "1 active day in the past year"
    else:
        status_note = f"{active_days} active days in the past year"

    rng = deterministic_rng("wings-af", build_date, theme_name)
    stars = "".join(
        f'<circle cx="{rng.uniform(20, 826):.1f}" cy="{rng.uniform(56, 500):.1f}" r="{rng.uniform(0.6, 1.4):.2f}" '
        f'fill="{t["star"]}" opacity="{rng.uniform(0.15, 0.5):.2f}"/>'
        for _ in range(46)
    )
    flies = "".join(
        _firefly(x, y, r, i, t)
        for i, (x, y, r) in enumerate(
            [(96, 118, 2.0), (560, 74, 1.4), (300, 440, 2.2), (742, 384, 1.9)]
        )
    )
    flies += "".join(
        _butterfly(x, y, s, tilt, i, t)
        for i, (x, y, s, tilt) in enumerate(((60, 330, 0.62, 24), (786, 330, 0.5, -28), (352, 432, 0.4, -18), (500, 446, 0.5, 30)))
    )
    legend = "".join(
        f'<circle cx="{x}" cy="-1" r="{r}" fill="url(#goldOrb)"/><path d="M{x - 8},-1 Q{x - 7},-9 {x},-9 Q{x + 7},-9 {x + 8},-1 Q{x + 7},7 {x},7 Q{x - 7},7 {x - 8},-1Z" fill="{fill}"/>'
        f'<text x="{x + 15}" y="7" class="leg">{label}</text>'
        for x, r, fill, label in (
            (0, 0, t["pane_teal"], "0"), (62, 0, t["gold_1"], "1-2"), (146, 0, t["gold_2"], "3-5"),
            (230, 16, t["gold_3"], "6-9"), (314, 20, t["gold_4"], "10+"),
        )
    )

    return _on_beat(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 846 560" width="846" height="560" role="img" aria-labelledby="wng-title wng-desc">
  <title id="wng-title">Contribution wings: 53 weeks of public GitHub activity</title>
  <desc id="wng-desc">Four flowing glass wings made of 371 panes, one per day. {escape_xml_text(status_note)}.</desc>
  <defs>
    <linearGradient id="wBg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{t["bg_top"]}"/><stop offset="0.55" stop-color="{t["bg_mid"]}"/><stop offset="1" stop-color="{t["bg_bottom"]}"/>
    </linearGradient>
    <radialGradient id="heart">
      <stop offset="0" stop-color="{t["gold_shaft"]}" stop-opacity="0.34"/><stop offset="0.3" stop-color="{t["cyan"]}" stop-opacity="0.2"/>
      <stop offset="1" stop-color="{t["cobalt"]}" stop-opacity="0"/>
    </radialGradient>
    {_wing_defs(t, WING_CX, 232, 400)}
    {_ambient_defs(t)}
    {_hourglass_defs(t)}
    <radialGradient id="globe" gradientUnits="userSpaceOnUse" cx="423" cy="1560" r="1130">
      <stop offset="0.93" stop-color="{t["planet_deep"]}"/><stop offset="0.955" stop-color="{t["planet"]}"/><stop offset="0.963" stop-color="{t["air"]}"/>
      <stop offset="0.966" stop-color="{t["flare"]}" stop-opacity="0.9"/><stop offset="0.972" stop-color="{t["air"]}" stop-opacity="0.4"/><stop offset="1" stop-color="{t["air"]}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="wFrame"><rect x="0.5" y="0.5" width="845" height="559" rx="8"/></clipPath>
  </defs>
  <style>
    .w-heading {{ font: 400 26px {FONT_SERIF}; fill: {t["text_primary"]}; font-variant-ligatures: none; }}
    .month {{ font: italic 400 21px {FONT_SERIF}; fill: {t["text_muted"]}; font-variant-ligatures: none; }}
    .now {{ fill: {t["text_primary"]}; }}
    .leg {{ font: 400 21px {FONT_SANS}; fill: {t["text_secondary"]}; }}
    .flapL, .flapR {{ transform-origin: {WING_CX}px 232px; animation: flapR 6.1s infinite alternate; }}
    .flapL {{ animation-name: flapL; }}
    .lit {{ animation: warm 3.9s infinite; }}
    {_frames("flapR", lambda x: f"transform:rotate({2.8 * _swing(x) - 1.3:.2f}deg) scaleX({1 - 0.035 * _swing(x):.4f})")}
    {_frames("flapL", lambda x: f"transform:rotate({1.3 - 2.8 * _swing(x):.2f}deg) scaleX({1 - 0.035 * _swing(x):.4f})")}
    {_frames("warm", _pulse(0.78))}{AMBIENT_CSS}{HOURGLASS_CSS}
    {REDUCED_CSS}
  </style>
  <g clip-path="url(#wFrame)">
    <rect width="846" height="560" fill="url(#wBg)"/>
    <ellipse cx="{WING_CX}" cy="232" rx="330" ry="210" fill="url(#heart)"/>
    <ellipse cx="150" cy="190" rx="330" ry="250" fill="url(#nebA)"/><ellipse cx="700" cy="240" rx="330" ry="250" fill="url(#nebB)"/>
    <g>{stars}</g>
    {_rays(WING_CX, -10, 470, 420)}
    <circle cx="423" cy="1560" r="1130" fill="url(#globe)"/>
    {_bokeh(((22, 470, 26), (70, 505, 13), (826, 446, 20), (796, 500, 11), (820, 96, 9)))}
    {_meteor(800, 40, 0.9, 17, 4)}{_meteor(420, 20, 0.7, 23, 11)}
    <ellipse cx="{WING_CX}" cy="150" rx="20" ry="190" fill="url(#goldOrb)" class="glowing" transform="rotate(7 {WING_CX} 232)"/>
    {"".join(wings)}
    {_flare(WING_CX, 232, 0.9)}
    <g transform="translate({WING_CX}, 232) scale(0.78)">{_hourglass(t, sand_level(build_date))}</g>
    <g>{flies}</g>
    <text x="34" y="38" class="w-heading">Contribution</text>
    {"".join(labels)}
    <g transform="translate(252, 530)">{legend}</g>
  </g>
  <rect x="0.5" y="0.5" width="845" height="559" rx="8" fill="none" stroke="{t["border"]}"/>
</svg>
''')


def render_state_icon_svg(state: str, theme_name: str) -> str:
    """Render a crisp 12x12 semantic emblem: warm gold flare (merged) or cobalt ring (open)."""
    t = THEMES[theme_name]
    if state == "merged":
        col = t["state_merged"]
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12" width="12" height="12" role="img" aria-label="merged">'
            f'<path d="M6,0.8 L7.4,4.6 L11.2,6 L7.4,7.4 L6,11.2 L4.6,7.4 L0.8,6 L4.6,4.6 Z" fill="{col}"/>'
            "</svg>\n"
        )
    col = t["state_open"]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12" width="12" height="12" role="img" aria-label="open">'
        f'<circle cx="6" cy="6" r="3.8" fill="none" stroke="{col}" stroke-width="1.6"/>'
        "</svg>\n"
    )


def render_patch_board_html(prs: list[dict[str, Any]]) -> str:
    """Render sanitized HTML table for the README patch board section."""
    if not prs:
        return "<p>No public pull requests to external repositories yet.</p>"

    rows: list[str] = []
    for pr in prs:
        safe_repo = sanitize_readme_html_text(pr["repo"], max_len=48).replace(
            "/", "/<wbr>", 1
        )
        safe_title = sanitize_readme_html_text(pr["title"], max_len=74)
        safe_pr_url = html.escape(pr["html_url"], quote=True)
        repo_url = pr["repo_url"]
        if repo_url:
            safe_repo_url = html.escape(repo_url, quote=True)
            project_cell = f'<a href="{safe_repo_url}"><code>{safe_repo}</code></a>'
        else:
            project_cell = f"<code>{safe_repo}</code>"

        state = "merged" if pr["state"] == "merged" else "open"
        icon_html = (
            f"<picture>"
            f'<source media="(prefers-color-scheme: dark)" srcset="assets/state-{state}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="assets/state-{state}-light.svg">'
            f'<img src="assets/state-{state}-light.svg" width="11" height="11" alt="{state}">'
            f"</picture>"
        )
        rows.append(
            "  <tr>\n"
            f"    <td>{project_cell}</td>\n"
            f'    <td><a href="{safe_pr_url}">{safe_title}</a></td>\n'
            f"    <td>{icon_html}&nbsp;{state}</td>\n"
            "  </tr>"
        )

    return (
        "<table>\n"
        "  <thead>\n"
        "    <tr>\n"
        '      <th align="left">Project</th>\n'
        '      <th align="left">Pull request</th>\n'
        '      <th align="left">State</th>\n'
        "    </tr>\n"
        "  </thead>\n"
        "  <tbody>\n"
        + "\n".join(rows)
        + "\n  </tbody>\n"
        "</table>"
    )


def update_board_section(readme_text: str, board_html: str) -> str:
    """Replace ONLY the slice between <!-- board:start --> and <!-- board:end -->."""
    start_idx = readme_text.find(BOARD_START)
    end_idx = readme_text.find(BOARD_END)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        raise BuildError(
            f"README.md must contain {BOARD_START!r} followed by {BOARD_END!r}."
        )
    before = readme_text[: start_idx + len(BOARD_START)]
    after = readme_text[end_idx:]
    return f"{before}\n{board_html}\n{after}"


def atomic_write_files(outputs: dict[Path, str]) -> None:
    """Write all outputs to temp files first, then replace targets atomically."""
    staged: list[tuple[Path, Path]] = []
    try:
        for target, content in outputs.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(content)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise
            staged.append((tmp_path, target))

        for tmp_path, target in staged:
            os.replace(tmp_path, target)
    except Exception:
        for tmp_path, _ in staged:
            tmp_path.unlink(missing_ok=True)
        raise


def build_from_data(
    raw_data: dict[str, Any],
    root: Path,
    build_date: dt.date,
    username: str = DEFAULT_USER,
) -> dict[Path, str]:
    """Generate all output file contents in memory and write atomically."""
    readme_path = root / "README.md"
    if not readme_path.exists():
        raise BuildError(f"Missing README.md at {readme_path}")

    existing_readme = readme_path.read_text(encoding="utf-8")
    calendar = normalize_calendar(raw_data.get("calendar"))
    raw_prs = raw_data.get("pull_requests", [])
    prs = normalize_pull_requests(raw_prs, username=username)
    merged_last_year = count_merged_last_year(raw_prs, username=username, build_date=build_date)

    board_html = render_patch_board_html(prs)
    updated_readme = update_board_section(existing_readme, board_html)

    assets = root / "assets"
    outputs: dict[Path, str] = {
        readme_path: updated_readme,
        assets / "header-dark.svg": render_header_svg(
            username, build_date, merged_last_year, "dark"
        ),
        assets / "header-light.svg": render_header_svg(
            username, build_date, merged_last_year, "light"
        ),
        assets / "wings-dark.svg": render_wings_svg(calendar, build_date, "dark"),
        assets / "wings-light.svg": render_wings_svg(calendar, build_date, "light"),
        assets / "state-open-dark.svg": render_state_icon_svg("open", "dark"),
        assets / "state-open-light.svg": render_state_icon_svg("open", "light"),
        assets / "state-merged-dark.svg": render_state_icon_svg("merged", "dark"),
        assets / "state-merged-light.svg": render_state_icon_svg("merged", "light"),
    }
    atomic_write_files(outputs)
    return outputs


def load_sample_file(sample_path: Path) -> dict[str, Any]:
    try:
        text = sample_path.read_text(encoding="utf-8")
        data = json.loads(text)
    except OSError as exc:
        raise BuildError(f"Could not read sample file {sample_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise BuildError(f"Invalid JSON in sample file {sample_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise BuildError("Sample JSON root must be an object.")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build GitHub profile SVG artwork and README patch board."
    )
    parser.add_argument(
        "--sample",
        type=Path,
        default=None,
        help="Build from a local JSON file without network calls.",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Override UTC build date (YYYY-MM-DD) for deterministic builds.",
    )
    parser.add_argument(
        "--user",
        type=str,
        default=DEFAULT_USER,
        help=f"GitHub username (default: {DEFAULT_USER}).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Repository root directory.",
    )
    args = parser.parse_args(argv)

    try:
        if args.sample is not None:
            raw_data = load_sample_file(args.sample)
            username = sanitize_plain_text(raw_data.get("username") or args.user)
            if args.date:
                build_date = parse_iso_date(args.date)
            elif isinstance(raw_data.get("generated_date"), str):
                build_date = parse_iso_date(raw_data["generated_date"])
            else:
                build_date = dt.datetime.now(dt.timezone.utc).date()
        else:
            username = sanitize_plain_text(args.user)
            token = os.environ.get("GITHUB_TOKEN", "")
            raw_data = fetch_github_data(username=username, token=token)
            build_date = (
                parse_iso_date(args.date)
                if args.date
                else dt.datetime.now(dt.timezone.utc).date()
            )

        build_from_data(raw_data, root=args.root, build_date=build_date, username=username)
    except BuildError as exc:
        print(f"build.py error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"build.py unexpected error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
