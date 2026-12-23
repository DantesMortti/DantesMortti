#!/usr/bin/env python3
"""
Smart GitHub Profile & Bento SVG Engine for DantesMortti (Klein).

1. Fetches live public profile, repositories, language distribution, recent
   activity, and real commit timestamps (converted to UTC+8) from GitHub API.
2. Dynamically renders crisp, Retina-ready Bento Grid SVG cards (Dark & Light)
   into `assets/` so the profile never suffers from third-party downtime or
   stale WakaTime metrics.
3. Updates marked sections inside `README.md`.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "DantesMortti")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
ROOT_DIR = Path(__file__).resolve().parent.parent
README_PATH = ROOT_DIR / "README.md"
ASSETS_DIR = ROOT_DIR / "assets"
HK_TZ = timezone(timedelta(hours=8))

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Shell": "#89E051",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Markdown": "#083FA1",
    "Jupyter Notebook": "#DA5B0B",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
}

FALLBACK_DESCRIPTIONS = {
    "a-share-quant": "A-share quantitative analysis, multi-factor backtesting & strategy research lab",
    "daily_stock_analysis": "LLM-driven multi-market equity analyzer with Gemini decision dashboard",
    "vnpy": "Python-based open-source quantitative trading platform framework",
    "open-documentation-academy": "Open-source software documentation engineering & best practices",
}

THEMES = {
    "dark": {
        "bg": "#0D1117",
        "card_bg": "#11161F",
        "border": "#262E3D",
        "pill_bg": "#1A2230",
        "pill_border": "#2D3748",
        "text_primary": "#F0F6FC",
        "text_secondary": "#8B949E",
        "text_muted": "#6E7681",
        "accent": "#58A6FF",
        "accent2": "#A371F7",
        "accent3": "#3FB950",
        "accent4": "#F59E0B",
        "bar_track": "#1F2937",
        "glow_opacity": "0.22",
    },
    "light": {
        "bg": "#FFFFFF",
        "card_bg": "#F8FAFC",
        "border": "#DCE3EC",
        "pill_bg": "#FFFFFF",
        "pill_border": "#D0D7DE",
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#64748B",
        "accent": "#0969DA",
        "accent2": "#8250DF",
        "accent3": "#1A7F37",
        "accent4": "#D97706",
        "bar_track": "#E2E8F0",
        "glow_opacity": "0.14",
    },
}


def github_get(endpoint: str) -> Any:
    url = f"https://api.github.com{endpoint}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-bento-profile-engine",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"[warn] GitHub API HTTP {exc.code} for {endpoint}", file=sys.stderr)
        return None
    except Exception as exc:
        print(f"[warn] GitHub API error for {endpoint}: {exc}", file=sys.stderr)
        return None


def format_date(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return iso_str[:10]


def collect_commit_rhythm(repos: list[dict[str, Any]]) -> dict[str, Any]:
    """Fetch real commit timestamps from original repos and analyze in UTC+8."""
    timestamps: list[datetime] = []
    seen_shas: set[str] = set()

    target_repos = [
        r for r in repos
        if not r.get("fork")
    ]

    for repo in target_repos:
        full_name = repo.get("full_name")
        if not full_name:
            continue
        is_profile_repo = repo.get("name", "").lower() == USERNAME.lower()
        commits = github_get(f"/repos/{full_name}/commits?per_page=100") or []
        if not isinstance(commits, list):
            continue

        for item in commits:
            sha = item.get("sha")
            if not sha or sha in seen_shas:
                continue
            commit_obj = item.get("commit", {})
            msg = (commit_obj.get("message") or "").lower()
            author_name = (commit_obj.get("author", {}).get("name") or "").lower()

            # Exclude automated bot commits
            if "bot" in author_name or "github-actions" in author_name:
                continue
            if is_profile_repo and any(
                k in msg for k in ("dev metrics", "auto-sync", "waka", "snake")
            ):
                continue

            date_iso = commit_obj.get("author", {}).get("date")
            if not date_iso:
                continue
            try:
                dt_utc = datetime.fromisoformat(date_iso.replace("Z", "+00:00"))
                timestamps.append(dt_utc.astimezone(HK_TZ))
                seen_shas.add(sha)
            except ValueError:
                continue

    # Time of day buckets (UTC+8)
    slots = [
        ("Morning", "06–12", 0),
        ("Afternoon", "12–18", 0),
        ("Evening", "18–24", 0),
        ("Late Night", "00–06", 0),
    ]
    slot_counts = [0, 0, 0, 0]
    weekday_counts = [0] * 7  # Mon=0 .. Sun=6

    for dt in timestamps:
        h = dt.hour
        if 6 <= h < 12:
            slot_counts[0] += 1
        elif 12 <= h < 18:
            slot_counts[1] += 1
        elif 18 <= h < 24:
            slot_counts[2] += 1
        else:
            slot_counts[3] += 1
        weekday_counts[dt.weekday()] += 1

    total = len(timestamps)
    slot_results = []
    for idx, (label, hours, _) in enumerate(slots):
        cnt = slot_counts[idx]
        pct = (cnt / total * 100.0) if total > 0 else 0.0
        slot_results.append((label, hours, cnt, pct))

    personas = [
        "Morning Builder",
        "Afternoon Strategist",
        "Evening Architect",
        "Night Owl",
    ]
    if total > 0:
        peak_slot_idx = max(range(4), key=lambda i: slot_counts[i])
        persona = personas[peak_slot_idx]
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        peak_day_idx = max(range(7), key=lambda i: weekday_counts[i])
        peak_day = day_names[peak_day_idx]
    else:
        persona = "Active Builder"
        peak_day = "—"

    return {
        "total_commits": total,
        "slots": slot_results,
        "weekdays": weekday_counts,
        "persona": persona,
        "peak_day": peak_day,
    }


def render_hero_svg(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    repos_count = stats["public_repos"]
    followers = stats["followers"]
    stars = stats["total_stars"]
    synced = stats["synced_date"]

    return f"""<svg width="860" height="224" viewBox="0 0 860 224" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="accentGrad_{theme_name}" x1="0" y1="0" x2="860" y2="224" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t['accent']}" />
      <stop offset="55%" stop-color="{t['accent2']}" />
      <stop offset="100%" stop-color="{t['accent3']}" />
    </linearGradient>
    <radialGradient id="glow1_{theme_name}" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(760 40) rotate(135) scale(260 180)">
      <stop stop-color="{t['accent']}" stop-opacity="{t['glow_opacity']}" />
      <stop offset="1" stop-color="{t['accent']}" stop-opacity="0" />
    </radialGradient>
    <radialGradient id="glow2_{theme_name}" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(120 210) rotate(-25) scale(240 150)">
      <stop stop-color="{t['accent2']}" stop-opacity="{t['glow_opacity']}" />
      <stop offset="1" stop-color="{t['accent2']}" stop-opacity="0" />
    </radialGradient>
    <clipPath id="cardClip_{theme_name}">
      <rect x="1" y="1" width="858" height="222" rx="18" />
    </clipPath>
    <style>
      .f-sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}
      .f-mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
      @keyframes pulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      .dot-pulse {{ animation: pulse 2.4s ease-in-out infinite; }}
    </style>
  </defs>

  <g clip-path="url(#cardClip_{theme_name})">
    <rect x="1" y="1" width="858" height="222" rx="18" fill="{t['card_bg']}" />
    <rect x="1" y="1" width="858" height="222" rx="18" fill="url(#glow1_{theme_name})" />
    <rect x="1" y="1" width="858" height="222" rx="18" fill="url(#glow2_{theme_name})" />
    <rect x="1" y="1" width="858" height="3" fill="url(#accentGrad_{theme_name})" />
  </g>
  <rect x="1" y="1" width="858" height="222" rx="18" stroke="{t['border']}" stroke-width="1.5" />

  <!-- Top Status Row -->
  <rect x="34" y="28" width="218" height="26" rx="13" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
  <circle cx="49" cy="41" r="4" fill="{t['accent3']}" class="dot-pulse" />
  <text x="61" y="45" class="f-mono" font-size="11.5" fill="{t['text_secondary']}">Hong Kong · UTC+8 · Active</text>

  <text x="826" y="45" text-anchor="end" class="f-mono" font-size="11" fill="{t['text_muted']}">@DantesMortti · synced {html.escape(synced)}</text>

  <!-- Main Heading -->
  <text x="34" y="102" class="f-sans" font-size="38" font-weight="700" fill="{t['text_primary']}" letter-spacing="-0.8">Klein</text>
  <text x="142" y="102" class="f-sans" font-size="22" font-weight="500" fill="{t['accent']}">/ Technical Writer &amp; Data Analyst</text>

  <!-- One-line Positioning -->
  <text x="34" y="135" class="f-sans" font-size="15.5" fill="{t['text_secondary']}">Turning complex quantitative data &amp; engineering systems into crisp narratives, models, and AI workflows.</text>

  <!-- Bottom Live Metric Pills -->
  <g transform="translate(34, 162)">
    <rect x="0" y="0" width="142" height="34" rx="10" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
    <text x="14" y="21" class="f-mono" font-size="12" fill="{t['text_muted']}">REPOS</text>
    <text x="128" y="21" text-anchor="end" class="f-mono" font-size="13.5" font-weight="700" fill="{t['text_primary']}">{repos_count}</text>

    <rect x="154" y="0" width="158" height="34" rx="10" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
    <text x="168" y="21" class="f-mono" font-size="12" fill="{t['text_muted']}">FOLLOWERS</text>
    <text x="298" y="21" text-anchor="end" class="f-mono" font-size="13.5" font-weight="700" fill="{t['text_primary']}">{followers}</text>

    <rect x="324" y="0" width="136" height="34" rx="10" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
    <text x="338" y="21" class="f-mono" font-size="12" fill="{t['text_muted']}">STARS</text>
    <text x="446" y="21" text-anchor="end" class="f-mono" font-size="13.5" font-weight="700" fill="{t['text_primary']}">{stars}</text>

    <rect x="472" y="0" width="320" height="34" rx="10" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
    <text x="486" y="21" class="f-mono" font-size="12" fill="{t['accent']}">&gt;_</text>
    <text x="508" y="21" class="f-mono" font-size="12" fill="{t['text_secondary']}">Python · Quant · Docs · AI Agents</text>
  </g>
</svg>
"""


def render_focus_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    return f"""<svg width="424" height="196" viewBox="0 0 424 196" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .f-sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}
    .f-mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
  </style>
  <rect x="1" y="1" width="422" height="194" rx="16" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1.5" />

  <text x="24" y="34" class="f-mono" font-size="11.5" font-weight="600" fill="{t['accent']}" letter-spacing="0.8">CURRENT FOCUS</text>
  <line x1="24" y1="46" x2="400" y2="46" stroke="{t['border']}" stroke-width="1" />

  <!-- Item 1 -->
  <circle cx="32" cy="74" r="4" fill="{t['accent']}" />
  <text x="46" y="78" class="f-sans" font-size="13.5" font-weight="600" fill="{t['text_primary']}">Quantitative Research</text>
  <text x="46" y="96" class="f-sans" font-size="12" fill="{t['text_secondary']}">A-share factor modeling, backtesting &amp; risk analytics</text>

  <!-- Item 2 -->
  <circle cx="32" cy="122" r="4" fill="{t['accent2']}" />
  <text x="46" y="126" class="f-sans" font-size="13.5" font-weight="600" fill="{t['text_primary']}">Technical Writing &amp; Docs</text>
  <text x="46" y="144" class="f-sans" font-size="12" fill="{t['text_secondary']}">Clarity-first developer guides &amp; architecture specs</text>

  <!-- Item 3 -->
  <circle cx="32" cy="169" r="4" fill="{t['accent3']}" />
  <text x="46" y="173" class="f-sans" font-size="13.5" font-weight="600" fill="{t['text_primary']}">AI-Powered Decision Tools</text>
</svg>
"""


def render_telemetry_svg(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    lang_items: list[tuple[str, float, str]] = stats["lang_breakdown"]
    recent_active = stats["latest_repo"]
    member_since = stats["member_since"]

    bar_width = 376.0
    segments_svg = []
    legend_svg = []
    cursor_x = 24.0

    for idx, (lang, pct, color) in enumerate(lang_items[:4]):
        seg_w = max(8.0, bar_width * (pct / 100.0))
        if idx == len(lang_items[:4]) - 1:
            seg_w = max(4.0, (24.0 + bar_width) - cursor_x)
        segments_svg.append(
            f'<rect x="{cursor_x:.1f}" y="66" width="{seg_w:.1f}" height="10" fill="{color}" />'
        )
        cursor_x += seg_w

        col = idx % 2
        row = idx // 2
        lx = 24 + col * 190
        ly = 104 + row * 24
        legend_svg.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}" />'
            f'<text x="{lx + 16}" y="{ly}" class="f-sans" font-size="12.5" font-weight="500" fill="{t["text_primary"]}">{html.escape(lang)}</text>'
            f'<text x="{lx + 170}" y="{ly}" text-anchor="end" class="f-mono" font-size="12" fill="{t["text_secondary"]}">{pct:.0f}%</text>'
        )

    if not segments_svg:
        segments_svg.append(
            f'<rect x="24" y="66" width="376" height="10" fill="{t["accent"]}" />'
        )

    return f"""<svg width="424" height="196" viewBox="0 0 424 196" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <clipPath id="barClip_{theme_name}">
      <rect x="24" y="66" width="376" height="10" rx="5" />
    </clipPath>
  </defs>
  <style>
    .f-sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}
    .f-mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
  </style>
  <rect x="1" y="1" width="422" height="194" rx="16" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1.5" />

  <text x="24" y="34" class="f-mono" font-size="11.5" font-weight="600" fill="{t['accent2']}" letter-spacing="0.8">LANGUAGE &amp; TELEMETRY</text>
  <text x="400" y="34" text-anchor="end" class="f-mono" font-size="11" fill="{t['text_muted']}">since {html.escape(member_since)}</text>
  <line x1="24" y1="46" x2="400" y2="46" stroke="{t['border']}" stroke-width="1" />

  <!-- Language Distribution Bar -->
  <rect x="24" y="66" width="376" height="10" rx="5" fill="{t['bar_track']}" />
  <g clip-path="url(#barClip_{theme_name})">
    {''.join(segments_svg)}
  </g>

  <!-- Language Legend -->
  {''.join(legend_svg)}

  <!-- Footer Highlight -->
  <line x1="24" y1="150" x2="400" y2="150" stroke="{t['border']}" stroke-width="1" />
  <text x="24" y="174" class="f-mono" font-size="11.5" fill="{t['text_muted']}">LATEST ACTIVE</text>
  <text x="400" y="174" text-anchor="end" class="f-mono" font-size="12" font-weight="600" fill="{t['accent']}">{html.escape(recent_active)}</text>
</svg>
"""


def render_rhythm_svg(theme_name: str, rhythm: dict[str, Any]) -> str:
    """Render full-width 860x192 Bento card with real UTC+8 commit rhythm."""
    t = THEMES[theme_name]
    slots = rhythm["slots"]
    weekdays = rhythm["weekdays"]
    total = rhythm["total_commits"]
    persona = rhythm["persona"]
    peak_day = rhythm["peak_day"]

    slot_colors = [t["accent4"], t["accent"], t["accent2"], t["accent3"]]
    slot_rows = []
    for idx, (label, hours, cnt, pct) in enumerate(slots):
        y = 74 + idx * 27
        bar_w = max(4.0, 175.0 * (pct / 100.0)) if cnt > 0 else 0.0
        fill_bar = (
            f'<rect x="172" y="{y - 9}" width="{bar_w:.1f}" height="8" rx="4" fill="{slot_colors[idx]}" />'
            if bar_w > 0
            else ""
        )
        slot_rows.append(
            f'<text x="26" y="{y}" class="f-sans" font-size="12" font-weight="500" fill="{t["text_primary"]}">{label}</text>'
            f'<text x="108" y="{y}" class="f-mono" font-size="11" fill="{t["text_muted"]}">{hours}</text>'
            f'<rect x="172" y="{y - 9}" width="175" height="8" rx="4" fill="{t["bar_track"]}" />'
            f'{fill_bar}'
            f'<text x="404" y="{y}" text-anchor="end" class="f-mono" font-size="11.5" fill="{t["text_secondary"]}">{pct:4.0f}%</text>'
        )

    # Weekly bar chart on the right half (x: 468..820)
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    max_day_val = max(weekdays) if any(weekdays) else 1
    chart_bars = []
    base_y = 148
    max_h = 74.0

    for idx, val in enumerate(weekdays):
        bx = 478 + idx * 50
        bh = max(6.0, (val / max_day_val) * max_h) if val > 0 else 4.0
        by = base_y - bh
        is_peak = val > 0 and val == max_day_val
        bar_color = t["accent"] if is_peak else (t["accent2"] if val > 0 else t["bar_track"])
        val_label = (
            f'<text x="{bx + 13}" y="{by - 6:.1f}" text-anchor="middle" class="f-mono" font-size="10.5" font-weight="600" fill="{t["text_primary"] if is_peak else t["text_muted"]}">{val}</text>'
            if val > 0
            else ""
        )
        chart_bars.append(
            f'{val_label}'
            f'<rect x="{bx}" y="{by:.1f}" width="26" height="{bh:.1f}" rx="6" fill="{bar_color}" />'
            f'<text x="{bx + 13}" y="168" text-anchor="middle" class="f-mono" font-size="11" fill="{t["text_primary"] if is_peak else t["text_muted"]}">{day_labels[idx]}</text>'
        )

    return f"""<svg width="860" height="192" viewBox="0 0 860 192" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .f-sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}
    .f-mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
  </style>
  <rect x="1" y="1" width="858" height="190" rx="16" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1.5" />

  <!-- Header -->
  <text x="26" y="33" class="f-mono" font-size="11.5" font-weight="600" fill="{t['accent3']}" letter-spacing="0.8">CODING RHYTHM · ASIA/HONG KONG (UTC+8)</text>
  <text x="834" y="33" text-anchor="end" class="f-mono" font-size="11" fill="{t['text_secondary']}">{html.escape(persona)} · Peak {html.escape(peak_day)} · {total} commits analyzed</text>
  <line x1="26" y1="46" x2="834" y2="46" stroke="{t['border']}" stroke-width="1" />

  <!-- Vertical Divider -->
  <line x1="436" y1="60" x2="436" y2="170" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 3" />

  <!-- Left: Time of Day -->
  {''.join(slot_rows)}

  <!-- Right: Weekly Distribution -->
  {''.join(chart_bars)}
</svg>
"""


def compute_stats(user: dict[str, Any], repos: list[dict[str, Any]]) -> dict[str, Any]:
    lang_counter: Counter[str] = Counter()
    total_stars = 0
    latest_repo = "a-share-quant"

    public_non_profile = [
        r for r in repos if r.get("name", "").lower() != USERNAME.lower()
    ]
    if public_non_profile:
        public_non_profile.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)
        latest_repo = public_non_profile[0].get("name", latest_repo)

    for r in public_non_profile:
        total_stars += int(r.get("stargazers_count", 0))
        lang = r.get("language")
        if lang:
            weight = 3 if not r.get("fork") else 1
            lang_counter[lang] += weight

    if not lang_counter:
        lang_counter["Python"] = 3
        lang_counter["TypeScript"] = 1

    total_weight = sum(lang_counter.values())
    lang_breakdown = [
        (lang, (cnt / total_weight) * 100.0, LANG_COLORS.get(lang, "#58A6FF"))
        for lang, cnt in lang_counter.most_common(4)
    ]

    created_at = user.get("created_at") or "2024-08-08T00:00:00Z"
    return {
        "public_repos": user.get("public_repos", len(repos)),
        "followers": user.get("followers", 0),
        "total_stars": total_stars,
        "lang_breakdown": lang_breakdown,
        "latest_repo": latest_repo,
        "member_since": created_at[:4],
        "synced_date": datetime.now(HK_TZ).strftime("%Y-%m-%d"),
    }


def make_lang_badge(lang: str | None) -> str:
    if not lang:
        return "`Docs`"
    color = LANG_COLORS.get(lang, "#58A6FF").lstrip("#")
    safe_lang = lang.replace(" ", "%20")
    return f"![{lang}](https://img.shields.io/badge/{safe_lang}-{color}?style=flat-square&logoColor=white)"


def build_projects_section(repos: list[dict[str, Any]]) -> str:
    if not repos:
        return "_No public repositories synced yet._"

    originals = [
        r for r in repos
        if not r.get("fork") and r.get("name", "").lower() != USERNAME.lower()
    ]
    forks = [r for r in repos if r.get("fork")]

    originals.sort(
        key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at", "")),
        reverse=True,
    )
    forks.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)

    featured = originals[:4]
    if len(featured) < 4:
        featured.extend(forks[: 4 - len(featured)])

    lines = [
        "| Repository | Stack | Overview | Updated |",
        "|:---|:---:|:---|:---:|",
    ]

    for repo in featured:
        name = repo.get("name", "")
        url = repo.get("html_url", f"https://github.com/{USERNAME}/{name}")
        is_fork = repo.get("fork", False)
        stars = repo.get("stargazers_count", 0)
        lang = repo.get("language")
        desc = (
            repo.get("description")
            or FALLBACK_DESCRIPTIONS.get(name)
            or "Exploring engineering, data & documentation workflows."
        ).strip()
        desc = desc.replace("|", "·").replace("\n", " ")
        if len(desc) > 88:
            desc = desc[:85].rstrip() + "..."
        updated = format_date(repo.get("pushed_at"))

        icon = "🔀" if is_fork else "⚡"
        star_text = f" · ⭐ `{stars}`" if stars > 0 else ""
        lines.append(
            f"| {icon} [**{name}**]({url}){star_text} | {make_lang_badge(lang)} | {desc} | `{updated}` |"
        )

    return "\n".join(lines)


def build_activity_section(events: list[dict[str, Any]]) -> str:
    if not events:
        return "- 🌱 Quietly building behind the scenes — stay tuned for upcoming commits."

    items: list[str] = []
    for ev in events:
        ev_type = ev.get("type", "")
        repo_name = ev.get("repo", {}).get("name", "")
        repo_url = f"https://github.com/{repo_name}"
        date_str = format_date(ev.get("created_at"))
        payload = ev.get("payload", {})

        if repo_name.lower() == f"{USERNAME}/{USERNAME}".lower() and ev_type == "PushEvent":
            continue

        if ev_type == "PushEvent":
            count = payload.get("size") or len(payload.get("commits", [])) or 1
            branch = (payload.get("ref") or "main").replace("refs/heads/", "")
            items.append(
                f"- 🔨 Pushed **{count} commit(s)** to [`{repo_name}`]({repo_url}) (`{branch}`) · `{date_str}`"
            )
        elif ev_type == "CreateEvent":
            ref_type = payload.get("ref_type", "repository")
            ref = payload.get("ref") or ""
            detail = f" `{ref}` in" if ref else ""
            items.append(
                f"- ✨ Created {ref_type}{detail} [`{repo_name}`]({repo_url}) · `{date_str}`"
            )
        elif ev_type == "PullRequestEvent":
            action = payload.get("action", "updated")
            pr = payload.get("pull_request", {})
            title = pr.get("title", "Pull Request")
            pr_url = pr.get("html_url", repo_url)
            items.append(
                f"- 🔀 {action.capitalize()} PR [**{title}**]({pr_url}) in [`{repo_name}`]({repo_url}) · `{date_str}`"
            )
        elif ev_type == "IssuesEvent":
            action = payload.get("action", "updated")
            issue = payload.get("issue", {})
            title = issue.get("title", "Issue")
            issue_url = issue.get("html_url", repo_url)
            items.append(
                f"- 🐛 {action.capitalize()} issue [**{title}**]({issue_url}) in [`{repo_name}`]({repo_url}) · `{date_str}`"
            )
        elif ev_type == "WatchEvent":
            items.append(f"- ⭐ Starred [`{repo_name}`]({repo_url}) · `{date_str}`")
        elif ev_type == "ForkEvent":
            items.append(f"- 🍴 Forked [`{repo_name}`]({repo_url}) · `{date_str}`")

        if len(items) >= 5:
            break

    return "\n".join(items) if items else "- 🌱 Quietly building and iterating — new milestones coming soon."


def replace_section(content: str, marker: str, replacement: str) -> str:
    pattern = re.compile(
        rf"(<!--START_SECTION:{re.escape(marker)}-->)(.*?)(<!--END_SECTION:{re.escape(marker)}-->)",
        re.DOTALL,
    )
    if not pattern.search(content):
        print(f"[warn] Marker {marker} not found in README.md", file=sys.stderr)
        return content
    return pattern.sub(rf"\1\n{replacement}\n\3", content, count=1)


def main() -> int:
    if not README_PATH.exists():
        print(f"[error] README not found at {README_PATH}", file=sys.stderr)
        return 1

    user = github_get(f"/users/{USERNAME}") or {}
    repos = github_get(f"/users/{USERNAME}/repos?sort=updated&per_page=20") or []
    events = github_get(f"/users/{USERNAME}/events/public?per_page=30") or []

    stats = compute_stats(user, repos)
    rhythm = collect_commit_rhythm(repos)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"bento-hero-{theme_name}.svg").write_text(
            render_hero_svg(theme_name, stats), encoding="utf-8"
        )
        (ASSETS_DIR / f"bento-focus-{theme_name}.svg").write_text(
            render_focus_svg(theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"bento-telemetry-{theme_name}.svg").write_text(
            render_telemetry_svg(theme_name, stats), encoding="utf-8"
        )
        (ASSETS_DIR / f"bento-rhythm-{theme_name}.svg").write_text(
            render_rhythm_svg(theme_name, rhythm), encoding="utf-8"
        )

    readme = README_PATH.read_text(encoding="utf-8")
    readme = replace_section(readme, "smart-projects", build_projects_section(repos))
    readme = replace_section(readme, "smart-activity", build_activity_section(events))
    README_PATH.write_text(readme, encoding="utf-8")

    print(
        f"[ok] Rendered 8 Bento SVGs (rhythm: {rhythm['total_commits']} commits, "
        f"{rhythm['persona']}, peak {rhythm['peak_day']}) and updated {README_PATH}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
