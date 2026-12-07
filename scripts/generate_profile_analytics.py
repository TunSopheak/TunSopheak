#!/usr/bin/env python3
"""Generate a self-hosted GitHub profile analytics SVG using the standard library."""

from __future__ import annotations

import base64
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

USERNAME = os.getenv("GITHUB_USERNAME", "TunSopheak")
TOKEN = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
OUTPUT = Path("assets/profile-analytics.svg")
CAMBODIA_TZ = timezone(timedelta(hours=7))

# Skill name -> languages, dependency files and keywords that prove it
SKILLS = {
    "Java": {"languages": ["Java"]},
    "Spring Boot": {"files": ["pom.xml", "build.gradle", "build.gradle.kts"], "keyword": "spring"},
    "Python": {"languages": ["Python"]},
    "FastAPI": {"files": ["requirements.txt", "pyproject.toml"], "keyword": "fastapi"},
    "SQLAlchemy": {"files": ["requirements.txt", "pyproject.toml"], "keyword": "sqlalchemy"},
    "PostgreSQL": {
        "files": ["requirements.txt", "pyproject.toml", "pom.xml", "build.gradle",
                  "package.json", "docker-compose.yml", "compose.yaml"],
        "keyword": ["postgres", "psycopg", "asyncpg"],
    },
    "Docker": {"files": ["dockerfile", "docker-compose.yml", "compose.yaml"]},
    "JavaScript": {"languages": ["JavaScript"]},
    "TypeScript": {"languages": ["TypeScript"]},
    "Astro": {"languages": ["Astro"]},
    "Tailwind CSS": {"files": ["package.json"], "keyword": "tailwindcss"},
    "PHP": {"languages": ["PHP"]},
    "React": {"files": ["package.json"], "keyword": '"react"'},
    "Next.js": {"files": ["package.json"], "keyword": '"next"'},
    "Vue": {"files": ["package.json"], "keyword": '"vue"'},
    "Express": {"files": ["package.json"], "keyword": '"express"'},
    "Django": {"files": ["requirements.txt", "pyproject.toml"], "keyword": "django"},
    "Flask": {"files": ["requirements.txt", "pyproject.toml"], "keyword": "flask"},
    "OpenCV": {"files": ["requirements.txt", "pyproject.toml"], "keyword": "opencv"},
    "Laravel": {"files": ["composer.json"], "keyword": "laravel/framework"},
    "CakePHP": {"files": ["composer.json"], "keyword": "cakephp/cakephp"},
    "Flutter": {"files": ["pubspec.yaml"], "keyword": "flutter"},
    "Dart": {"languages": ["Dart"]},
    "Kotlin": {"languages": ["Kotlin"]},
    "MySQL": {
        "files": ["requirements.txt", "pom.xml", "build.gradle", "package.json",
                  "docker-compose.yml", "compose.yaml"],
        "keyword": "mysql",
    },
    "MongoDB": {"files": ["requirements.txt", "package.json", "pom.xml"], "keyword": "mongo"},
    "C / C++": {"languages": ["C", "C++"]},
}
SKIP_FOLDERS = ("node_modules/", "vendor/", "venv/", ".venv/", "dist/", "build/")

# Language colors used in the charts
LANGUAGE_COLORS = {
    "Python": "#34d399",
    "C": "#94a3b8",
    "C++": "#f472b6",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "TypeScript": "#38bdf8",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "PHP": "#a78bfa",
    "Ruby": "#701516",
    "Swift": "#F05138",
    "Kotlin": "#A97BFF",
    "Dart": "#00B4AB",
    "Tcl": "#fbbf24",
    "Vue": "#41b883",
    "SCSS": "#c6538c",
    "Dockerfile": "#384d54",
    "Astro": "#ff5a00",
}


def api_json(url: str, *, method: str = "GET", payload: dict[str, Any] | None = None) -> Any:
    if not TOKEN:
        raise RuntimeError("GH_TOKEN or GITHUB_TOKEN is required")

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "TunSopheak-profile-analytics",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {details[:600]}") from exc


def fetch_contributions() -> list[dict[str, Any]]:
    today = datetime.now(timezone.utc).date()
    # Count from January 1 of the current year (same as GitHub profile)
    start = date(today.year, 1, 1)

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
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

    result = api_json(
        "https://api.github.com/graphql",
        method="POST",
        payload={
            "query": query,
            "variables": {
                "login": USERNAME,
                "from": f"{start.isoformat()}T00:00:00Z",
                "to": f"{today.isoformat()}T23:59:59Z",
            },
        },
    )

    if result.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {result['errors']}")

    user = result.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {USERNAME}")

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [day for week in weeks for day in week["contributionDays"]]
    days.sort(key=lambda row: row["date"])
    return days


def fetch_repos() -> list[dict[str, Any]]:
    repos = api_json(
        "https://api.github.com/user/repos?per_page=100&affiliation=owner&sort=pushed"
    )
    # Names of private repos must never be printed or drawn
    # The profile repo is skipped so this script does not count itself
    return [
        repo for repo in repos
        if not (repo.get("fork") or repo.get("archived"))
        and repo["name"].lower() != USERNAME.lower()
        and repo.get("size", 0) > 0
    ]


def fetch_repo_languages(repos: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    return {repo["name"]: api_json(repo["languages_url"]) for repo in repos}


def read_file(url: str) -> str:
    blob = api_json(url)
    return base64.b64decode(blob["content"]).decode("utf-8", errors="ignore").lower()


def count_commits(name: str) -> int:
    """My own commits in one repo during the last 12 months."""
    since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    total, page = 0, 1
    while True:
        rows = api_json(
            f"https://api.github.com/repos/{USERNAME}/{name}/commits"
            f"?author={USERNAME}&since={since}&per_page=100&page={page}"
        )
        total += len(rows)
        if len(rows) < 100:
            return total
        page += 1


def weigh_languages(
    by_repo: dict[str, dict[str, int]], commits: dict[str, int]
) -> dict[str, float]:
    """Split each repo's commits by the share of each language in it."""
    totals: dict[str, float] = defaultdict(float)
    for name, sizes in by_repo.items():
        repo_size = sum(sizes.values())
        if not repo_size:
            continue
        for language, size in sizes.items():
            totals[language] += commits[name] * size / repo_size
    return {language: value for language, value in totals.items() if value > 0}


def fetch_skills(
    repos: list[dict[str, Any]],
    by_repo: dict[str, dict[str, int]],
    commit_counts: dict[str, int],
) -> list[tuple[str, int, int, str]]:
    wanted = {name for rule in SKILLS.values() for name in rule.get("files", [])}
    found: dict[str, list[tuple[int, str]]] = defaultdict(list)

    for repo in repos:
        name = repo["name"]
        commits = commit_counts[name]
        # Only repos I worked on recently count as current skills
        if commits == 0:
            continue
        tree = api_json(
            f"https://api.github.com/repos/{USERNAME}/{name}/git/trees/"
            f"{repo['default_branch']}?recursive=1"
        )

        # Collect dependency files, including ones inside sub folders
        files: dict[str, list[str]] = defaultdict(list)
        for item in tree.get("tree", []):
            path = item["path"]
            base = path.rsplit("/", 1)[-1].lower()
            if item["type"] != "blob" or base not in wanted:
                continue
            if any(folder in path for folder in SKIP_FOLDERS):
                continue
            files[base].append(item["url"])

        cache: dict[str, str] = {}
        for skill, rule in SKILLS.items():
            used = bool(set(by_repo[name]) & set(rule.get("languages", [])))
            keywords = rule.get("keyword", [])
            if isinstance(keywords, str):
                keywords = [keywords]

            for filename in rule.get("files", []):
                for url in files.get(filename, []):
                    if used:
                        break
                    if not keywords:
                        used = True
                        continue
                    if url not in cache:
                        cache[url] = read_file(url)
                    used = any(word in cache[url] for word in keywords)

            if used:
                found[skill].append((commits, repo["pushed_at"]))

    # Most committed skills come first
    rows = [
        (skill, sum(c for c, _ in used), len(used), max(d for _, d in used)[:10])
        for skill, used in found.items()
    ]
    return sorted(rows, key=lambda row: (row[1], row[2]), reverse=True)


def fetch_language_trend(top: list[str]) -> tuple[list[str], dict[str, list[int]]]:
    """Commits per month, grouped by the main language of each repo."""
    today = datetime.now(timezone.utc).date()
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          commitContributionsByRepository(maxRepositories: 100) {
            repository { name isPrivate primaryLanguage { name } }
            contributions { totalCount }
          }
        }
      }
    }
    """

    months: list[str] = []
    series: dict[str, list[int]] = {language: [] for language in top}

    for month in range(1, today.month + 1):
        first = date(today.year, month, 1)
        next_first = date(today.year + month // 12, month % 12 + 1, 1)
        last = min(next_first - timedelta(days=1), today)

        result = api_json(
            "https://api.github.com/graphql",
            method="POST",
            payload={
                "query": query,
                "variables": {
                    "login": USERNAME,
                    "from": f"{first.isoformat()}T00:00:00Z",
                    "to": f"{last.isoformat()}T23:59:59Z",
                },
            },
        )
        if result.get("errors"):
            raise RuntimeError(f"GitHub GraphQL error: {result['errors']}")

        counts: dict[str, int] = defaultdict(int)
        collection = result["data"]["user"]["contributionsCollection"]
        for row in collection["commitContributionsByRepository"]:
            repo = row["repository"]
            if repo["name"].lower() == USERNAME.lower():
                continue
            if repo["primaryLanguage"]:
                counts[repo["primaryLanguage"]["name"]] += row["contributions"]["totalCount"]

        months.append(first.strftime("%b"))
        for language in top:
            series[language].append(counts[language])

    # Hide languages with no commits this year
    series = {name: row for name, row in series.items() if any(row)}
    return months, series


def contribution_stats(days: list[dict[str, Any]]) -> tuple[int, int, int, int]:
    counts = [int(day["contributionCount"]) for day in days]
    total = sum(counts)
    active_days = sum(1 for value in counts if value > 0)

    longest = run = 0
    for value in counts:
        if value > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    by_date = {
        date.fromisoformat(day["date"]): int(day["contributionCount"]) for day in days
    }

    cursor = datetime.now(timezone.utc).date()
    if by_date.get(cursor, 0) == 0:
        cursor -= timedelta(days=1)

    current = 0
    while by_date.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)

    return total, active_days, longest, current


def weekly_series(days: list[dict[str, Any]], weeks: int = 26) -> list[tuple[date, int]]:
    parsed = [
        (date.fromisoformat(day["date"]), int(day["contributionCount"])) for day in days
    ]

    # If the year so far has fewer than 26 weeks, just use what we have
    if len(parsed) > weeks * 7:
        parsed = parsed[-weeks * 7 :]

    result: list[tuple[date, int]] = []
    for index in range(0, len(parsed), 7):
        chunk = parsed[index : index + 7]
        if chunk:
            result.append((chunk[-1][0], sum(value for _, value in chunk)))
    return result


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def text(x: float, y: float, value: object, css: str, anchor: str = "start") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{css}" text-anchor="{anchor}">'
        f"{esc(value)}</text>"
    )


def build_svg(
    days: list[dict[str, Any]],
    languages: dict[str, int],
    trend: tuple[list[str], dict[str, list[int]]],
    skills: list[tuple[str, int, int, str]],
    repo_count: int,
    scope: str,
) -> str:
    total, active_days, longest, current = contribution_stats(days)
    weekly = weekly_series(days)
    top_languages = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:5]
    # Percent of all weighted commits, not only the top 5
    language_total = sum(languages.values()) or 1

    now = datetime.now(CAMBODIA_TZ)
    refreshed = now.strftime("Updated %d %b %Y")
    year = now.year

    width = 1040
    height = 1130 + len(skills) * 30

    # Chart area
    chart_x, chart_y = 72, 278
    chart_w, chart_h = 896, 190

    values = [value for _, value in weekly] or [0]
    rounded_max = max(5, int(math.ceil(max(max(values), 1) / 5.0) * 5))
    denominator = max(len(weekly) - 1, 1)

    points: list[tuple[float, float]] = []
    for index, (_, value) in enumerate(weekly):
        x = chart_x + chart_w * index / denominator
        y = chart_y + chart_h - (value / rounded_max) * chart_h
        points.append((x, y))

    path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points) if points else ""
    area = (
        path
        + f" L {points[-1][0]:.1f} {chart_y + chart_h:.1f} L {points[0][0]:.1f} {chart_y + chart_h:.1f} Z"
        if points
        else ""
    )

    peak_idx = min(range(len(points)), key=lambda i: points[i][1]) if points else 0

    parts = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">{esc(USERNAME)} · GitHub Activity</title>
<desc id="desc">Live contribution analytics and language distribution for {year}</desc>

<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#06100b"/>
    <stop offset="100%" stop-color="#0a1710"/>
  </linearGradient>

  <linearGradient id="lineGrad" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#10b981"/>
    <stop offset="100%" stop-color="#a3e635"/>
  </linearGradient>

  <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#10b981" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="#10b981" stop-opacity="0"/>
  </linearGradient>

  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#10b981"/>
    <stop offset="100%" stop-color="#84cc16"/>
  </linearGradient>

  <style>
    .title {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 22px; font-weight: 600; fill: #ecfdf5; letter-spacing: -0.3px; }}
    .subtitle {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 450; fill: #7fa893; }}
    .metric {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 28px; font-weight: 650; fill: #ecfdf5; letter-spacing: -0.5px; }}
    .metricLabel {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 11px; font-weight: 500; fill: #7fa893; letter-spacing: 0.4px; }}
    .section {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 550; fill: #86efac; letter-spacing: 0.2px; }}
    .axis {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 11px; font-weight: 450; fill: #5f8573; }}
    .lang {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 500; fill: #d1fae5; }}
    .pct {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 12px; font-weight: 500; fill: #7fa893; }}
    .footer {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; font-size: 11.5px; font-weight: 450; fill: #5f8573; }}
  </style>
</defs>

<!-- Background -->
<rect width="{width}" height="{height}" rx="20" fill="url(#bg)" stroke="#1e3a2b" stroke-width="1"/>

<!-- Header -->
{text(40, 42, "GitHub Activity", "title")}
{text(40, 64, f"@{USERNAME} · {year}", "subtitle")}
{text(1000, 42, refreshed, "subtitle", "end")}

<!-- Subtle top accent -->
<rect x="40" y="80" width="80" height="2" rx="1" fill="url(#accent)"/>
"""
    ]

    # ========== METRIC CARDS ==========
    metrics = [
        (total, "Contributions"),
        (active_days, "Active days"),
        (f"{longest}d", "Longest streak"),
        (f"{current}d", "Current streak"),
    ]

    card_w = 230
    gap = 16
    start_x = 40

    for i, (value, label) in enumerate(metrics):
        x = start_x + i * (card_w + gap)

        parts.append(
            f'<rect x="{x}" y="100" width="{card_w}" height="92" rx="12" fill="#0f1f17" stroke="#1e3a2b"/>'
        )
        parts.append(text(x + 20, 148, value, "metric"))
        parts.append(text(x + 20, 172, label, "metricLabel"))

    # ========== CHART ==========
    parts.append(text(40, 230, f"CONTRIBUTION TREND · {year}", "section"))

    parts.append(
        '<rect x="40" y="246" width="960" height="250" rx="14" fill="#0f1f17" stroke="#1e3a2b"/>'
    )

    # Horizontal grid
    for step in range(5):
        y = chart_y + chart_h * step / 4
        val = round(rounded_max * (1 - step / 4))
        parts.append(
            f'<line x1="{chart_x}" y1="{y:.1f}" x2="{chart_x + chart_w}" y2="{y:.1f}" stroke="#1e3a2b" stroke-width="1"/>'
        )
        parts.append(text(chart_x - 10, y + 4, val, "axis", "end"))

    if area:
        parts.append(f'<path d="{area}" fill="url(#areaGrad)"/>')
        parts.append(
            f'<path d="{path}" fill="none" stroke="url(#lineGrad)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )

        for i, (x, y) in enumerate(points):
            if i == peak_idx:
                parts.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#10b981" opacity="0.2"/>'
                )
                parts.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.8" fill="#a7f3d0" stroke="#06100b" stroke-width="2"/>'
                )
            else:
                parts.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="#34d399" stroke="#06100b" stroke-width="1.5"/>'
                )

    # X labels
    for index, (week_date, _) in enumerate(weekly):
        if index % 5 == 0 or index == len(weekly) - 1:
            x = chart_x + chart_w * index / denominator
            parts.append(
                text(x, chart_y + chart_h + 20, week_date.strftime("%b %d"), "axis", "middle")
            )

    # ========== LANGUAGES ==========
    parts.append(text(40, 530, "TOP LANGUAGES · ESTIMATED FROM COMMITS, LAST 12 MONTHS", "section"))

    start_y = 552
    for i, (lang, size) in enumerate(top_languages):
        y = start_y + i * 28
        pct = size / language_total * 100
        bar_w = 720 * (pct / 100)
        color = LANGUAGE_COLORS.get(lang, "#10b981")

        parts.append(f'<circle cx="48" cy="{y + 6}" r="4.5" fill="{color}"/>')
        parts.append(text(62, y + 10, lang, "lang"))

        parts.append(
            f'<rect x="200" y="{y}" width="720" height="10" rx="5" fill="#1e3a2b"/>'
        )
        parts.append(
            f'<rect x="200" y="{y}" width="{max(bar_w, 8):.1f}" height="10" rx="5" fill="{color}"/>'
        )
        parts.append(text(940, y + 10, f"{pct:.1f}%", "pct"))

    # ========== LANGUAGE LINE CHART ==========
    months, series = trend
    parts.append(text(40, 726, f"COMMITS PER MONTH BY REPO LANGUAGE · {year}", "section"))
    parts.append(
        '<rect x="40" y="742" width="960" height="290" rx="14" fill="#0f1f17" stroke="#1e3a2b"/>'
    )

    top_value = max((max(row) for row in series.values() if row), default=0)
    scale = max(4, int(math.ceil(top_value / 4)) * 4)
    for step in range(5):
        y = 800 + 190 * step / 4
        parts.append(f'<line x1="72" y1="{y:.1f}" x2="968" y2="{y:.1f}" stroke="#1e3a2b"/>')
        parts.append(text(62, y + 4, round(scale * (1 - step / 4)), "axis", "end"))

    step_x = 896 / max(len(months) - 1, 1)
    for index, month in enumerate(months):
        parts.append(text(72 + step_x * index, 1012, month, "axis", "middle"))

    for number, (lang, row) in enumerate(series.items()):
        color = LANGUAGE_COLORS.get(lang, "#34d399")
        dots = [(72 + step_x * i, 990 - 190 * value / scale) for i, value in enumerate(row)]
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in dots)
        parts.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.5" stroke-linejoin="round"/>')
        for x, y in dots:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>')

        # Legend
        x = 72 + number * 140
        parts.append(f'<circle cx="{x}" cy="768" r="4.5" fill="{color}"/>')
        parts.append(text(x + 12, 772, lang, "lang"))

    # ========== SKILLS ==========
    parts.append(text(40, 1066, f"SKILLS BY COMMITS · LAST 12 MONTHS · {repo_count} {scope} REPOS", "section"))
    most = max((row[1] for row in skills), default=1)

    for i, (skill, commits, count, last_used) in enumerate(skills):
        y = 1086 + i * 30
        used = date.fromisoformat(last_used).strftime("%b %Y")
        parts.append(text(40, y + 10, skill, "lang"))
        parts.append(f'<rect x="200" y="{y}" width="560" height="10" rx="5" fill="#1e3a2b"/>')
        parts.append(f'<rect x="200" y="{y}" width="{max(560 * commits / most, 8):.1f}" height="10" rx="5" fill="url(#accent)"/>')
        label = "repo" if count == 1 else "repos"
        parts.append(text(1000, y + 10, f"{commits} commits · {count} {label} · {used}", "pct", "end"))

    # Footer
    parts.append(
        text(1000, height - 20, "Totals only, no repository names · Synced via GitHub Actions", "footer", "end")
    )

    parts.append("</svg>\n")
    return "".join(parts)


def main() -> int:
    try:
        days = fetch_contributions()
        repos = fetch_repos()
        by_repo = fetch_repo_languages(repos)
        commits = {repo["name"]: count_commits(repo["name"]) for repo in repos}
        languages = weigh_languages(by_repo, commits)
        top = sorted(languages, key=languages.get, reverse=True)[:5]
        trend = fetch_language_trend(top)
        skills = fetch_skills(repos, by_repo, commits)
        scope = "PUBLIC + PRIVATE" if any(repo["private"] for repo in repos) else "PUBLIC"

        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        svg = build_svg(days, languages, trend, skills, len(repos), scope)
        OUTPUT.write_text(svg, encoding="utf-8", newline="\n")
        print(f"Generated {OUTPUT} for @{USERNAME}.")
        return 0
    except Exception as exc:
        # Fail the workflow so an expired token is noticed
        print(f"ERROR: Analytics were not regenerated: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
