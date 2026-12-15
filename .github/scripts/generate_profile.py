#!/usr/bin/env python3
"""Draw the GitHub profile cards from the GitHub GraphQL API.

Every card is rendered as a light/dark SVG pair. Data sources:
- Contribution calendar and public repositories: always available with any token.
- Private-repository commits: added only when the token can see private repos and
  the public calendar does not already include them (profile setting
  "Include private contributions on my profile").
- Coding rhythm: commit timestamps (UTC+8) of commits authored on the default
  branches of repositories visible to the token.

If the optional token cannot see private repositories the cards are still
redrawn from public data, so the profile never gets stuck on stale images.
Repository names are never written into the SVGs.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

LOGIN = os.environ.get("PROFILE_LOGIN", "kiki3231").strip() or "kiki3231"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "profile"
ICONS = Path(__file__).with_name("icons.json")
MANIFEST = OUT / "manifest.json"
API = "https://api.github.com/graphql"
TZ = timezone(timedelta(hours=8))
WIDTH = 860
CARD_RX = 18

SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'Noto Sans SC', sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'Cascadia Mono', Menlo, Consolas, 'Liberation Mono', monospace"
SERIF = "Georgia, 'Iowan Old Style', 'Palatino Linotype', 'Songti SC', serif"

MARKUP = {
    "HTML",
    "CSS",
    "SCSS",
    "Less",
    "Sass",
    "Shell",
    "PowerShell",
    "Batchfile",
    "Dockerfile",
    "Makefile",
    "Procfile",
    "CMake",
}

HERO_EYEBROW = "HELLO, I'M"
HERO_TAGLINE = "大学生 · 全栈开发 · AI 与游戏爱好者"
HERO_MOTTO = "believing nerds can save the world."

# (group label, [(simple-icons slug, display name)])
STACK = [
    (
        "语言",
        [
            ("go", "Go"),
            ("openjdk", "Java"),
            ("python", "Python"),
            ("typescript", "TypeScript"),
            ("javascript", "JavaScript"),
            ("rust", "Rust"),
        ],
    ),
    (
        "前端",
        [
            ("vuedotjs", "Vue"),
            ("react", "React"),
            ("html5", "HTML5"),
            ("css", "CSS3"),
        ],
    ),
    (
        "数据",
        [
            ("mysql", "MySQL"),
            ("postgresql", "PostgreSQL"),
            ("redis", "Redis"),
        ],
    ),
    (
        "工具",
        [
            ("docker", "Docker"),
            ("linux", "Linux"),
            ("git", "Git"),
        ],
    ),
]

ICON_COLORS = {
    "light": {
        "go": "#0EA5C4",
        "openjdk": "#E76F00",
        "python": "#3776AB",
        "typescript": "#3178C6",
        "javascript": "#C9A227",
        "rust": "#C4562B",
        "vuedotjs": "#41B883",
        "react": "#149ECA",
        "html5": "#E34F26",
        "css": "#663399",
        "mysql": "#4479A1",
        "postgresql": "#4169E1",
        "redis": "#DC382D",
        "docker": "#2496ED",
        "linux": "#B07D00",
        "git": "#F05033",
    },
    "dark": {
        "go": "#22C3E6",
        "openjdk": "#F5822B",
        "python": "#5B9BD5",
        "typescript": "#4B9EEA",
        "javascript": "#F7DF1E",
        "rust": "#E0794A",
        "vuedotjs": "#4FC08D",
        "react": "#61DAFB",
        "html5": "#F06543",
        "css": "#9B6BD1",
        "mysql": "#5A9BC9",
        "postgresql": "#6B8AFD",
        "redis": "#FF6B5E",
        "docker": "#4DA6F0",
        "linux": "#E5B93C",
        "git": "#F46B52",
    },
}


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    soft: str
    ink: str
    muted: str
    faint: str
    line: str
    accent: str
    hero_a: str
    hero_b: str
    glow: str
    greens: tuple[str, str, str, str, str]  # empty + 4 levels


LIGHT = Theme(
    name="light",
    bg="#FFFFFF",
    soft="#F5F8FC",
    ink="#0F1B2D",
    muted="#4B5D73",
    faint="#8494A8",
    line="#E2E9F2",
    accent="#4F46E5",
    hero_a="#FCFDFF",
    hero_b="#EDF2FF",
    glow="#C7D2FE",
    greens=("#EBEDF0", "#9BE9A8", "#40C463", "#30A14E", "#216E39"),
)
DARK = Theme(
    name="dark",
    bg="#0E141C",
    soft="#161E2A",
    ink="#E8EEF6",
    muted="#9FB0C3",
    faint="#6B7C90",
    line="#263241",
    accent="#8B95FF",
    hero_a="#101824",
    hero_b="#171B36",
    glow="#3F44A8",
    greens=("#1A222C", "#0E4429", "#006D32", "#26A641", "#39D353"),
)
THEMES = (LIGHT, DARK)


# --------------------------------------------------------------------------- #
# GitHub API
# --------------------------------------------------------------------------- #


def graphql(query: str, token: str, variables: dict | None = None) -> dict:
    payload: dict = {"query": query}
    if variables:
        payload["variables"] = variables
    raw = json.dumps(payload).encode()
    try:
        req = urllib.request.Request(
            API,
            data=raw,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": f"{LOGIN}-profile",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:240]
        raise RuntimeError(f"GitHub API {exc.code}: {detail}") from exc
    if body.get("errors"):
        message = body["errors"][0].get("message", "graphql error")
        raise RuntimeError(message)
    return body["data"]


def token_works(token: str) -> bool:
    try:
        graphql("query { viewer { login } }", token)
    except RuntimeError as exc:
        print(f"token skipped: {exc}")
        return False
    return True


def choose_token() -> str:
    seen: set[str] = set()
    for name in ("PAT_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GH_FALLBACK_TOKEN"):
        token = os.environ.get(name, "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        if token_works(token):
            print(f"using {name}")
            return token
    raise SystemExit("no working GitHub token")


PROFILE_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
    name
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name
        isPrivate
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

HISTORY_QUERY = """
query($owner: String!, $name: String!, $since: GitTimestamp!, $author: ID!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef {
      target {
        ... on Commit {
          history(first: 100, after: $cursor, since: $since, author: {id: $author}) {
            pageInfo { hasNextPage endCursor }
            nodes { authoredDate }
          }
        }
      }
    }
  }
}
"""


def fetch_profile(token: str) -> dict:
    return graphql(PROFILE_QUERY, token, {"login": LOGIN})["user"]


def fetch_history(
    token: str, author_id: str, repos: list[tuple[str, bool]], since: str
) -> tuple[Counter, Counter, int]:
    """Collect commit timestamps for every visible owned repository.

    Returns (private commits per local date, commits per (weekday, hour),
    total private commits).
    """
    private_days: Counter = Counter()
    slots: Counter = Counter()
    private_total = 0
    for name, is_private in repos:
        cursor = None
        for _ in range(60):
            try:
                data = graphql(
                    HISTORY_QUERY,
                    token,
                    {
                        "owner": LOGIN,
                        "name": name,
                        "since": since,
                        "author": author_id,
                        "cursor": cursor,
                    },
                )
            except RuntimeError:
                print("skipped history of one repository (not accessible)")
                break
            target = ((data.get("repository") or {}).get("defaultBranchRef") or {}).get("target") or {}
            page = target.get("history") or {}
            for node in page.get("nodes") or []:
                raw = node.get("authoredDate")
                if not raw:
                    continue
                local = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(TZ)
                slots[(local.weekday(), local.hour)] += 1
                if is_private:
                    private_days[local.date().isoformat()] += 1
                    private_total += 1
            if not page.get("pageInfo", {}).get("hasNextPage"):
                break
            cursor = page["pageInfo"]["endCursor"]
    return private_days, slots, private_total


# --------------------------------------------------------------------------- #
# Data shaping
# --------------------------------------------------------------------------- #


def streak(days: list[dict]) -> tuple[int, int]:
    counts = [day["contributionCount"] for day in days]
    longest = current = 0
    for count in counts:
        current = current + 1 if count > 0 else 0
        longest = max(longest, current)
    active = 0
    index = len(counts) - 1
    if index >= 0 and counts[index] == 0:
        index -= 1  # today is not over yet, do not break the streak
    while index >= 0 and counts[index] > 0:
        active += 1
        index -= 1
    return active, longest


def languages(repos: list[dict]) -> list[dict]:
    sizes: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in MARKUP:
                continue
            sizes[name] = sizes.get(name, 0) + edge["size"]
            if edge["node"].get("color"):
                colors[name] = edge["node"]["color"]
    ranked = sorted(sizes.items(), key=lambda item: item[1], reverse=True)
    rows = [
        {"name": name, "size": size, "color": colors.get(name) or "#8B96A8"}
        for name, size in ranked[:5]
    ]
    rest = sum(size for _, size in ranked[5:])
    if rest:
        rows.append({"name": "其他", "size": rest, "color": "#8B96A8"})
    total = sum(row["size"] for row in rows) or 1
    for row in rows:
        row["percent"] = row["size"] / total * 100
    return rows


def stamp_now() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M CST")


def load_manifest() -> dict:
    if not MANIFEST.exists():
        return {}
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_manifest(payload: dict) -> None:
    MANIFEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- #
# SVG helpers
# --------------------------------------------------------------------------- #


def text(
    x: float,
    y: float,
    value: str,
    fill: str,
    size: float = 13,
    *,
    family: str = SANS,
    weight: int | None = None,
    anchor: str | None = None,
    spacing: float | None = None,
    opacity: float | None = None,
    style: str | None = None,
) -> str:
    bits = [f'x="{x}"', f'y="{y}"', f'fill="{fill}"', f'font-family="{family}"', f'font-size="{size}"']
    if weight:
        bits.append(f'font-weight="{weight}"')
    if anchor:
        bits.append(f'text-anchor="{anchor}"')
    if spacing is not None:
        bits.append(f'letter-spacing="{spacing}"')
    if opacity is not None:
        bits.append(f'opacity="{opacity}"')
    if style:
        bits.append(f'font-style="{style}"')
    return f'<text {" ".join(bits)}>{escape(str(value))}</text>'


def card(theme: Theme, height: int, label: str, body: str, defs: str = "") -> str:
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{escape(label)}">',
        f"  <title>{escape(label)}</title>",
    ]
    if defs:
        parts.append(f"  <defs>{defs}</defs>")
    parts.append(
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="{CARD_RX}" fill="{theme.bg}"/>'
    )
    parts.append(body)
    parts.append(
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="{CARD_RX}" fill="none" stroke="{theme.line}"/>'
    )
    parts.append("</svg>\n")
    return "\n".join(parts)


def shade(theme: Theme, count: int, peak: int) -> str:
    if count <= 0 or peak <= 0:
        return theme.greens[0]
    ratio = count / peak
    if ratio <= 0.25:
        return theme.greens[1]
    if ratio <= 0.5:
        return theme.greens[2]
    if ratio <= 0.75:
        return theme.greens[3]
    return theme.greens[4]


# --------------------------------------------------------------------------- #
# Cards
# --------------------------------------------------------------------------- #


def render_hero(theme: Theme, name: str) -> str:
    height = 200
    defs = f"""
    <linearGradient id="hero-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{theme.hero_a}"/>
      <stop offset="1" stop-color="{theme.hero_b}"/>
    </linearGradient>
    <radialGradient id="hero-glow" cx="0.84" cy="0.08" r="0.8">
      <stop offset="0" stop-color="{theme.glow}" stop-opacity="0.55"/>
      <stop offset="1" stop-color="{theme.glow}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="hero-dots" width="20" height="20" patternUnits="userSpaceOnUse">
      <circle cx="1" cy="1" r="1.05" fill="{theme.ink}" opacity="0.08"/>
    </pattern>
    <clipPath id="hero-clip">
      <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="{CARD_RX}"/>
    </clipPath>"""
    cx = WIDTH / 2
    body = f"""  <g clip-path="url(#hero-clip)">
    <rect width="{WIDTH}" height="{height}" fill="url(#hero-bg)"/>
    <rect width="{WIDTH}" height="{height}" fill="url(#hero-dots)"/>
    <rect width="{WIDTH}" height="{height}" fill="url(#hero-glow)"/>
    <g fill="none" stroke="{theme.accent}" stroke-width="1">
      <circle cx="{WIDTH - 40}" cy="-46" r="140" opacity="0.14"/>
      <circle cx="{WIDTH - 40}" cy="-46" r="200" opacity="0.09"/>
      <circle cx="20" cy="{height + 40}" r="120" opacity="0.10"/>
    </g>
    <circle cx="{cx - 62}" cy="50" r="3.2" fill="{theme.accent}">
      <animate attributeName="opacity" values="1;0.25;1" dur="2.8s" repeatCount="indefinite"/>
    </circle>
    {text(cx + 4, 54, HERO_EYEBROW, theme.accent, 11.5, family=MONO, weight=600, anchor="middle", spacing=4)}
    {text(cx, 112, name, theme.ink, 46, weight=700, anchor="middle", spacing=-0.6)}
    {text(cx, 152, HERO_TAGLINE, theme.muted, 15, anchor="middle")}
    {text(cx, 178, HERO_MOTTO, theme.muted, 14, family=SERIF, anchor="middle", style="italic", opacity=0.86)}
  </g>"""
    return card(theme, height, f"{name} · {HERO_TAGLINE}", body, defs)


def render_overview(
    theme: Theme,
    tiles: list[tuple[str, str]],
    langs: list[dict],
    generated: str,
) -> str:
    height = 238
    parts: list[str] = []
    parts.append(text(28, 37, "GitHub 概览", theme.ink, 17, weight=600))
    parts.append(text(WIDTH - 28, 36, f"更新于 {generated}", theme.faint, 11, family=MONO, anchor="end"))

    gap = 12
    count = max(len(tiles), 1)
    tile_w = (WIDTH - 56 - gap * (count - 1)) / count
    for index, (label, value) in enumerate(tiles):
        x = 28 + index * (tile_w + gap)
        parts.append(
            f'  <rect x="{x:.1f}" y="54" width="{tile_w:.1f}" height="80" rx="12" fill="{theme.soft}"/>'
        )
        parts.append(text(round(x + 16, 1), 84, label, theme.muted, 11.5))
        parts.append(
            text(round(x + 16, 1), 122, value, theme.ink, 27, family=MONO, weight=600, spacing=-0.5)
        )

    parts.append(text(28, 168, "语言构成", theme.ink, 13, weight=600))
    parts.append(text(WIDTH - 28, 167, "公开仓库 · 按代码量", theme.faint, 11, anchor="end"))

    bar_y, bar_h = 182, 12
    if langs:
        gaps = 3
        usable = WIDTH - 56 - gaps * (len(langs) - 1)
        x = 28.0
        for item in langs:
            w = max(6.0, usable * item["size"] / max(sum(row["size"] for row in langs), 1))
            parts.append(
                f'  <rect x="{x:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" rx="6" fill="{item["color"]}"/>'
            )
            x += w + gaps
        col_w = (WIDTH - 56) / len(langs)
        for index, item in enumerate(langs):
            cx = 28 + index * col_w
            parts.append(f'  <circle cx="{cx + 4:.1f}" cy="217" r="4" fill="{item["color"]}"/>')
            parts.append(text(round(cx + 14, 1), 221, item["name"], theme.ink, 12.5))
            parts.append(
                text(round(cx + col_w - 6, 1), 221, f"{item['percent']:.1f}%", theme.muted, 11.5, family=MONO, anchor="end")
            )
    else:
        parts.append(text(28, bar_y + 20, "暂无公开仓库语言数据", theme.faint, 13))
    return card(theme, height, "GitHub 概览", "\n  ".join(parts))


def render_stack(theme: Theme, icons: dict[str, str]) -> str:
    header_bottom = 60
    row_h = 40
    chip_h = 28
    height = header_bottom + len(STACK) * row_h + 14
    parts: list[str] = []
    parts.append(text(28, 37, "技术栈", theme.ink, 17, weight=600))
    parts.append(text(WIDTH - 28, 36, "TOOLBOX", theme.faint, 10.5, family=MONO, anchor="end", spacing=2.4))
    colors = ICON_COLORS[theme.name]
    for row_index, (group, items) in enumerate(STACK):
        y = header_bottom + row_index * row_h
        parts.append(text(28, y + 18.5, group, theme.muted, 12.5))
        x = 112.0
        for slug, label in items:
            chip_w = 12 + 15 + 6 + len(label) * 7.25 + 13
            parts.append(
                f'  <rect x="{x:.1f}" y="{y}" width="{chip_w:.1f}" height="{chip_h}" rx="9" fill="{theme.soft}" stroke="{theme.line}" stroke-width="1"/>'
            )
            path = icons.get(slug)
            if path:
                parts.append(
                    f'  <g transform="translate({x + 12:.1f},{y + 6.5}) scale(0.625)"><path d="{path}" fill="{colors.get(slug, theme.ink)}"/></g>'
                )
            parts.append(
                text(round(x + 12 + 15 + 6, 1), y + 18.5, label, theme.ink, 12, family=MONO)
            )
            x += chip_w + 8
    return card(theme, height, "技术栈", "\n  ".join(parts))


def render_contrib(
    theme: Theme,
    weeks: list[list[dict]],
    total: int,
    footer: str,
    today: str,
) -> str:
    height = 218
    left, top = 46, 66
    cell, gap = 12, 3
    step = cell + gap
    parts: list[str] = []
    parts.append(text(28, 37, "贡献热力图", theme.ink, 17, weight=600))
    parts.append(
        f'  <text x="{WIDTH - 28}" y="38" text-anchor="end">'
        f'<tspan fill="{theme.ink}" font-family="{MONO}" font-size="24" font-weight="600">{total}</tspan>'
        f'<tspan dx="7" fill="{theme.muted}" font-family="{SANS}" font-size="12">次贡献</tspan></text>'
    )

    for index, label in ((1, "一"), (3, "三"), (5, "五")):
        parts.append(text(36, top + index * step + 10, label, theme.faint, 10, anchor="end"))

    day_peak = max((d["contributionCount"] for week in weeks for d in week), default=0) or 1
    for week_index, week in enumerate(weeks):
        for day_index, day in enumerate(week):
            if day_index >= 7:
                continue
            x = left + week_index * step
            y = top + day_index * step
            shade_fill = shade(theme, day["contributionCount"], day_peak)
            parts.append(
                f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{shade_fill}"/>'
            )
            if day["date"] == today:
                parts.append(
                    f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="none" stroke="{theme.accent}" stroke-width="1.4"/>'
                )
        # month labels: first day of a month inside the week
        for day in week:
            when = datetime.fromisoformat(day["date"])
            if when.day == 1:
                parts.append(
                    text(left + week_index * step, top - 9, f"{when.month}月", theme.faint, 10)
                )

    parts.append(text(28, 196, footer, theme.muted, 12.5))
    cell_step = 13
    legend_x = WIDTH - 28 - 5 * cell_step - 18
    parts.append(text(legend_x - 8, 196, "少", theme.faint, 10.5, anchor="end"))
    for index, color in enumerate(theme.greens):
        parts.append(
            f'  <rect x="{legend_x + index * cell_step}" y="185" width="10" height="10" rx="2.5" fill="{color}"/>'
        )
    parts.append(text(legend_x + 5 * cell_step + 4, 196, "多", theme.faint, 10.5))
    return card(theme, height, f"过去一年 {total} 次贡献", "\n  ".join(parts))


def rhythm_summary(slots: Counter) -> str:
    if not slots:
        return ""
    (weekday, hour), _ = max(slots.items(), key=lambda item: (item[1], -item[0][0], -item[0][1]))
    names = "一二三四五六日"
    total = sum(slots.values()) or 1
    night = sum(count for (_, h), count in slots.items() if h >= 22 or h < 6)
    share = round(night / total * 100)
    return f"最活跃 · 周{names[weekday]} {hour:02d}:00  ·  夜间 22–06 点占 {share}%"


def render_rhythm(theme: Theme, slots: Counter, note: str) -> str:
    height = 276
    left, top = 46, 62
    cw, ch, gap = 29, 18, 4
    parts: list[str] = []
    parts.append(text(28, 37, "编码节奏", theme.ink, 17, weight=600))
    caption = "最近 52 周 · 提交时间（UTC+8）"
    if note:
        caption += f" · {note}"
    parts.append(text(WIDTH - 28, 36, caption, theme.faint, 11.5, anchor="end"))

    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    for row, label in enumerate(weekdays):
        y = top + row * (ch + gap) + ch / 2 + 3.5
        parts.append(text(36, y, label, theme.faint, 10, anchor="end"))

    peak = max(slots.values(), default=0) or 1
    for row in range(7):
        for hour in range(24):
            count = slots.get((row, hour), 0)
            x = left + hour * (cw + gap)
            y = top + row * (ch + gap)
            parts.append(
                f'  <rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="4" fill="{shade(theme, count, peak)}"/>'
            )
    for hour in range(0, 24, 3):
        x = left + hour * (cw + gap) + cw / 2
        parts.append(text(x, top + 7 * (ch + gap) + 12, str(hour), theme.faint, 9.5, family=MONO, anchor="middle"))

    summary = rhythm_summary(slots)
    footer_y = top + 7 * (ch + gap) + 40
    if summary:
        parts.append(f'  <circle cx="32" cy="{footer_y - 4.5:.0f}" r="3" fill="{theme.accent}"/>')
        parts.append(text(44, footer_y, summary, theme.muted, 12))
    else:
        parts.append(text(28, footer_y, "还没有可用的提交时间数据", theme.faint, 12.5))
    return card(theme, height, "最近 52 周编码节奏", "\n  ".join(parts))


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #


def write_pair(stem: str, render) -> None:
    for theme in THEMES:
        path = OUT / f"{stem}-{theme.name}.svg"
        svg = render(theme)
        low = svg.lower()
        if "<svg" not in low or "</svg>" not in low:
            raise SystemExit(f"{path.name} looks incomplete")
        for bad in ("traceback", "bad credentials", "rate limit", "something went wrong"):
            if bad in low:
                raise SystemExit(f"{path.name} contains an error message: {bad}")
        path.write_text(svg, encoding="utf-8")


def build_github(token: str) -> None:
    user = fetch_profile(token)
    name = (user.get("name") or LOGIN).strip()
    collection = user["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    weeks = [week["contributionDays"] for week in calendar["weeks"]]
    days = [day for week in weeks for day in week]
    today = datetime.now(TZ).date().isoformat()
    since = (
        datetime.fromisoformat(days[0]["date"]) - timedelta(days=1)
    ).replace(tzinfo=TZ).isoformat()

    repos = user["repositories"]["nodes"]
    visibility = [(repo["name"], bool(repo["isPrivate"])) for repo in repos]
    private_names = [name_ for name_, priv in visibility if priv]
    try:
        private_days, slots, private_total = fetch_history(token, user["id"], visibility, since)
    except RuntimeError as exc:
        print(f"history unavailable: {exc}")
        private_days, slots, private_total = Counter(), Counter(), 0

    restricted = collection["restrictedContributionsCount"]
    private_added = 0
    includes_private = False
    if restricted > 0:
        includes_private = True  # the public calendar already carries private contributions
    elif private_days:
        window = {day["date"] for day in days}
        for day in days:
            added = private_days.get(day["date"], 0) if day["date"] in window else 0
            if added:
                day["contributionCount"] += added
                private_added += added
        includes_private = private_added > 0

    previous = load_manifest()
    if previous.get("private_access") and not private_names and restricted == 0:
        print(
            "::warning::Private repositories are not visible to this token; charts only include public data. "
            "Enable 'Include private contributions on my profile' in GitHub settings or renew PAT_TOKEN."
        )
    if not includes_private:
        print("private contributions are not included in this run")

    public_nodes = [repo for repo in repos if not repo["isPrivate"]]
    total = sum(day["contributionCount"] for day in days)
    commits = collection["totalCommitContributions"] + private_added
    current, longest = streak(days)
    stars = sum(repo["stargazerCount"] or 0 for repo in public_nodes)
    public_repos = len(public_nodes)
    followers = user["followers"]["totalCount"]
    generated = stamp_now()

    footer = f"当前连续 {current} 天 · 最长 {longest} 天 · 提交 {commits} · 星标 {stars}"
    if includes_private:
        footer += " · 含未公开仓库"
    print(
        f"contributions {total} commits {commits} private {private_total} added {private_added} "
        f"streak {current}/{longest} stars {stars} repos {public_repos} followers {followers} slots {sum(slots.values())}"
    )

    icons = json.loads(ICONS.read_text(encoding="utf-8"))["icons"]
    lang_rows = languages(public_nodes)
    tiles = [
        ("近一年贡献", str(total)),
        ("近一年提交", str(commits)),
        ("星标", str(stars)),
        ("公开仓库", str(public_repos)),
        ("关注者", str(followers)),
    ]
    history_note = "含未公开仓库" if private_names and slots else ("仅公开数据" if not private_names else "")

    write_pair("hero", lambda theme: render_hero(theme, name))
    write_pair("overview", lambda theme: render_overview(theme, tiles, lang_rows, generated))
    write_pair("stack", lambda theme: render_stack(theme, icons))
    write_pair("contrib", lambda theme: render_contrib(theme, weeks, total, footer, today))
    write_pair("rhythm", lambda theme: render_rhythm(theme, slots, history_note))

    save_manifest(
        {
            "generated_at": generated,
            "private_access": bool(private_names),
            "includes_private_commits": includes_private,
            "contributions": total,
            "commits": commits,
            "stars": stars,
            "public_repos": public_repos,
            "followers": followers,
        }
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    build_github(choose_token())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
