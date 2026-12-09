#!/usr/bin/env python3
"""Generate all animated SVG profile cards for Mano-8055's GitHub Profile README.

Pure Python + fontTools + Pillow. Produces self-contained SVGs (no JavaScript,
only inline CSS keyframes + SMIL, base64-embedded subset WOFF fonts, exact hmtx
text layout, escaped XML entities, prefers-reduced-motion support, and STATIC=1
final-frame rendering).
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import math
import os
import re
import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from fontTools.subset import Options as SubsetOptions, Subsetter
from fontTools.ttLib import TTFont
from PIL import Image

# ---------------------------------------------------------------------------
# Paths & Configuration
# ---------------------------------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = Path(__file__).resolve().parent
CARDS_DIR = PROFILE_DIR / "cards"
FONTS_DIR = PROFILE_DIR / "fonts"
ICONS_PATH = PROFILE_DIR / "icons.json"
SAMPLE_PATH = PROFILE_DIR / "sample_data.json"
AVATAR_FALLBACK_PATH = PROFILE_DIR / "avatar.jpg"

STATIC = os.environ.get("STATIC", "0") == "1"
USERNAME = os.environ.get("GITHUB_USERNAME", "Mano-8055")
LEETCODE_USERNAME = os.environ.get("LEETCODE_USERNAME", "")

# Palette — strictly warm charcoal + tangerine/butter/sage/blush (no purple/cyan neon)
BG = "#0F1012"
BG_ELEVATED = "#16181C"
BG_SOFT = "#1C1E22"
BORDER = "#26292E"
TEXT = "#F3EEE6"
MUTED = "#A29C94"
TANGERINE = "#FF8A3D"
BUTTER = "#FFD45C"
SAGE = "#8FD694"
BLUSH = "#FF9EB1"
DARK_INK = "#0F1012"

HEAT_SCALE = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]

PROFILE = {
    "name": "Mano Bala S",
    "username": USERNAME,
    "roles": [
        "Backend Developer",
        "Software Engineer",
        "Full-Stack Builder",
        "UI/UX Designer",
    ],
    "location": "Vellore, India",
    "college": "VIT Vellore · Integrated M.Tech SE (Final Year)",
    "learning": "Backend Development",
    "status": "open to SWE & backend",
    "email": "shankarmanogum@gmail.com",
    "linkedin": "https://www.linkedin.com/in/mano-bala-s-800044322",
    "portfolio": "https://manoportfolio-beta.vercel.app/",
    "leetcode_url": f"https://leetcode.com/u/{LEETCODE_USERNAME or USERNAME}/",
    "projects": [
        {
            "name": "allo-inventory-reservation-system",
            "description": "Concurrency-safe inventory reservation system preventing overselling with real-time expiry and multi-warehouse support.",
            "language": "TypeScript",
            "lang_color": TANGERINE,
            "tech": ["typescript", "nextdotjs", "prisma", "postgresql"],
            "url": f"https://github.com/{USERNAME}/allo-inventory-reservation-system",
            "accent": TANGERINE,
        },
        {
            "name": "rentify",
            "description": "Full-stack peer-to-peer rental marketplace with 10km radius discovery, ID verification, and reliability scoring.",
            "language": "TypeScript",
            "lang_color": TANGERINE,
            "tech": ["typescript", "react", "nodedotjs", "express", "mongodb"],
            "url": f"https://github.com/{USERNAME}/rentify",
            "accent": BLUSH,
        },
        {
            "name": "Intrusion-detection-and-recommendation-system",
            "description": "AI-powered IDS matching natural language attack behavior against 300+ intrusion types using Groq Llama 3.",
            "language": "JavaScript",
            "lang_color": BUTTER,
            "tech": ["javascript", "react", "huggingface", "jsonwebtokens"],
            "url": f"https://github.com/{USERNAME}/Intrusion-detection-and-recommendation-system",
            "accent": SAGE,
        },
        {
            "name": "portfolio",
            "description": "Modern responsive personal portfolio showcasing engineering builds, UI/UX design systems, and cloud certifications.",
            "language": "JavaScript",
            "lang_color": BUTTER,
            "tech": ["javascript", "react", "vite", "framer", "tailwindcss"],
            "url": f"https://github.com/{USERNAME}/portfolio",
            "accent": BUTTER,
        },
    ],
    "rings": [
        {
            "title": "backend & data",
            "color": TANGERINE,
            "items": [
                "nodedotjs", "express", "python", "openjdk",
                "php", "postgresql", "mysql", "mongodb",
                "prisma", "redis", "fastapi", "graphql",
            ],
        },
        {
            "title": "frontend & ui/ux",
            "color": SAGE,
            "items": [
                "typescript", "javascript", "react", "nextdotjs",
                "html5", "css", "tailwindcss", "vite",
                "framer", "figma", "shadcnui", "radixui",
            ],
        },
        {
            "title": "cloud, ai & devops",
            "color": BUTTER,
            "items": [
                "docker", "git", "github", "githubactions",
                "vercel", "cloudflare", "nginx", "postman",
                "swagger", "nvidia", "qiskit", "linux",
            ],
        },
    ],
    "buttons": [
        {
            "file": "12a-btn-github.svg",
            "label": "GitHub",
            "sub": "@Mano-8055",
            "icon": "github",
            "accent": TANGERINE,
            "url": f"https://github.com/{USERNAME}",
        },
        {
            "file": "12b-btn-portfolio.svg",
            "label": "Portfolio",
            "sub": "manoportfolio",
            "icon": "portfolio",
            "accent": BUTTER,
            "url": "https://manoportfolio-beta.vercel.app/",
        },
        {
            "file": "12c-btn-linkedin.svg",
            "label": "LinkedIn",
            "sub": "Mano Bala S",
            "icon": "linkedin",
            "accent": SAGE,
            "url": "https://www.linkedin.com/in/mano-bala-s-800044322",
        },
        {
            "file": "12d-btn-leetcode.svg",
            "label": "LeetCode",
            "sub": "DSA & Logic",
            "icon": "leetcode",
            "accent": BLUSH,
            "url": f"https://leetcode.com/u/{LEETCODE_USERNAME or USERNAME}/",
        },
        {
            "file": "12e-btn-email.svg",
            "label": "Email",
            "sub": "Get in touch",
            "icon": "gmail",
            "accent": TANGERINE,
            "url": "mailto:shankarmanogum@gmail.com",
        },
    ],
}

# ---------------------------------------------------------------------------
# XML / Colour / Math Helpers
# ---------------------------------------------------------------------------


def esc(val: Any) -> str:
    """Escape text/attribute strings for SVG XML (& -> &amp;, etc.)."""
    return xml_escape(str(val), {'"': "&quot;", "'": "&#39;"})


def hex_to_rgb(hx: str) -> tuple[int, int, int]:
    hx = hx.lstrip("#")
    if len(hx) == 3:
        hx = "".join(c * 2 for c in hx)
    return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def darken_if_light(hx: str, max_lum: float = 0.55) -> str:
    """Ensure brand colours stay high-contrast on glossy cream 3D balls."""
    r, g, b = hex_to_rgb(hx)
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    if lum <= max_lum:
        return hx
    scale = max_lum / max(lum, 1e-6) * 0.78
    return rgb_to_hex(int(r * scale), int(g * scale), int(b * scale))


def lerp_color(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def fmt_num(n: int) -> str:
    return f"{n:,}"


# ---------------------------------------------------------------------------
# Font Subsetting & Exact hmtx Text Measurement
# ---------------------------------------------------------------------------


class FontManager:
    """Loads @fontsource WOFF fonts, measures text via hmtx, and subsets per card."""

    FONT_SPECS = {
        ("Bricolage Grotesque", 500): FONTS_DIR / "bricolage-grotesque-latin-500-normal.woff",
        ("Bricolage Grotesque", 700): FONTS_DIR / "bricolage-grotesque-latin-700-normal.woff",
        ("Bricolage Grotesque", 800): FONTS_DIR / "bricolage-grotesque-latin-800-normal.woff",
        ("Fragment Mono", 400): FONTS_DIR / "fragment-mono-latin-400-normal.woff",
    }

    def __init__(self) -> None:
        self._paths: dict[tuple[str, int], Path] = dict(self.FONT_SPECS)
        self._metrics: dict[tuple[str, int], tuple[int, dict[int, int], dict[str, tuple[int, int]]]] = {}
        for key, path in self._paths.items():
            tt = TTFont(str(path))
            upm = int(tt["head"].unitsPerEm)
            cmap = tt.getBestCmap() or {}
            hmtx = tt["hmtx"].metrics
            self._metrics[key] = (upm, cmap, hmtx)
            tt.close()

    def measure(self, text: str, family: str, weight: int, size_px: float) -> float:
        """Return exact advance width in px using the font's hmtx table."""
        upm, cmap, hmtx = self._metrics[(family, weight)]
        space_adv = hmtx.get(cmap.get(ord(" "), "space"), (upm * 0.45, 0))[0]
        total = 0.0
        for ch in text:
            gname = cmap.get(ord(ch))
            if gname and gname in hmtx:
                total += hmtx[gname][0]
            else:
                total += space_adv
        return (total / upm) * size_px

    def wrap_lines(
        self, text: str, family: str, weight: int, size_px: float, max_width: float, max_lines: int = 2
    ) -> list[str]:
        """Greedy word wrap using exact hmtx widths, ellipsizing on overflow."""
        words = text.split()
        lines: list[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if self.measure(cand, family, weight, size_px) <= max_width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
                if len(lines) == max_lines:
                    break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        elif cur and len(lines) == max_lines:
            # Overflowed max_lines: append remaining words to last line and ellipsize
            rem_idx = sum(len(l.split()) for l in lines[:-1])
            tail = " ".join(words[rem_idx:])
            if self.measure(tail, family, weight, size_px) > max_width:
                while tail and self.measure(tail + "…", family, weight, size_px) > max_width:
                    tail = tail[:-1].rstrip()
                lines[-1] = tail + "…"
            else:
                lines[-1] = tail
        if len(lines) == max_lines and self.measure(lines[-1], family, weight, size_px) > max_width:
            s = lines[-1]
            while s and self.measure(s + "…", family, weight, size_px) > max_width:
                s = s[:-1].rstrip()
            lines[-1] = s + "…"
        return lines

    def subset_woff_b64(self, family: str, weight: int, chars: set[str]) -> str:
        """Subset font to exactly `chars` and return base64 WOFF string."""
        tt = TTFont(str(self._paths[(family, weight)]))
        opts = SubsetOptions()
        opts.flavor = "woff"
        opts.layout_features = ["*"]
        opts.hinting = False
        subsetter = Subsetter(opts)
        text = "".join(sorted(chars | {" "}))
        subsetter.populate(text=text)
        subsetter.subset(tt)
        buf = io.BytesIO()
        tt.save(buf)
        tt.close()
        return base64.b64encode(buf.getvalue()).decode("ascii")

    def font_face_css(self, used: dict[tuple[str, int], set[str]]) -> str:
        """Build @font-face declarations for all (family, weight) pairs used in a card."""
        blocks = []
        for (family, weight), chars in sorted(used.items()):
            if not chars:
                continue
            b64 = self.subset_woff_b64(family, weight, chars)
            blocks.append(
                f"@font-face {{\n"
                f"  font-family: '{family}';\n"
                f"  font-style: normal;\n"
                f"  font-weight: {weight};\n"
                f"  src: url('data:font/woff;base64,{b64}') format('woff');\n"
                f"}}"
            )
        return "\n".join(blocks)


# ---------------------------------------------------------------------------
# GitHub / Achievements / Avatar / LeetCode Data Fetcher
# ---------------------------------------------------------------------------


def _http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> bytes | None:
    hdrs = {"User-Agent": "Mano-8055-Profile-Renderer/1.0"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.read()
    except Exception:
        return None


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None, timeout: int = 15) -> dict[str, Any] | None:
    hdrs = {
        "User-Agent": "Mano-8055-Profile-Renderer/1.0",
        "Content-Type": "application/json",
    }
    if headers:
        hdrs.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _compute_streaks(calendar: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute total contributions, current streak, and longest streak from calendar."""
    if not calendar:
        return {
            "total": 0,
            "total_range": "—",
            "current": 0,
            "current_range": "No active streak",
            "longest": 0,
            "longest_range": "—",
        }
    total = sum(d["count"] for d in calendar)
    first_dt = calendar[0]["date"]
    last_dt = calendar[-1]["date"]

    def fmt_d(s: str) -> str:
        d = dt.date.fromisoformat(s)
        return d.strftime("%b %-d, %Y")

    # Longest streak
    best_len = 0
    best_start = best_end = None
    cur_len = 0
    cur_start = None
    for d in calendar:
        if d["count"] > 0:
            if cur_len == 0:
                cur_start = d["date"]
            cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start
                best_end = d["date"]
        else:
            cur_len = 0
            cur_start = None

    # Current streak (walk backwards from today; allow today==0 if yesterday>0)
    idx = len(calendar) - 1
    if idx >= 0 and calendar[idx]["count"] == 0:
        idx -= 1
    streak = 0
    s_end = calendar[idx]["date"] if idx >= 0 and calendar[idx]["count"] > 0 else None
    s_start = None
    while idx >= 0 and calendar[idx]["count"] > 0:
        s_start = calendar[idx]["date"]
        streak += 1
        idx -= 1

    return {
        "total": total,
        "total_range": f"{fmt_d(first_dt)} – {fmt_d(last_dt)}",
        "current": streak,
        "current_range": f"{fmt_d(s_start)} – {fmt_d(s_end)}" if streak > 0 and s_start and s_end else f"as of {fmt_d(last_dt)}",
        "longest": best_len,
        "longest_range": f"{fmt_d(best_start)} – {fmt_d(best_end)}" if best_len > 0 and best_start and best_end else "—",
    }


def _scrape_achievements(username: str) -> list[dict[str, Any]]:
    raw = _http_get(f"https://github.com/{username}?tab=achievements")
    if not raw:
        return []
    html = raw.decode("utf-8", errors="ignore")
    if "Not Found" in html and len(html) < 200:
        return []
    # Match achievement slugs/alt names and tier chips like x2, x3
    found: list[dict[str, Any]] = []
    seen = set()
    for m in re.finditer(r'alt="Achievement:\s*([^"]+)"', html):
        name = m.group(1).strip()
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if slug in seen:
            continue
        seen.add(slug)
        window = html[m.end(): m.end() + 400]
        tier_m = re.search(r">\s*x(\d+)\s*<", window)
        tier = int(tier_m.group(1)) if tier_m else 1
        found.append({"slug": slug, "name": name, "tier": tier})
    return found


def _fetch_leetcode(username: str) -> dict[str, Any] | None:
    if not username:
        return None
    query = """
    query userProblemsSolved($username: String!) {
      allQuestionsCount { difficulty count }
      matchedUser(username: $username) {
        submitStatsGlobal {
          acSubmissionNum { difficulty count }
        }
      }
    }
    """
    res = _http_post_json(
        "https://leetcode.com/graphql",
        {"query": query, "variables": {"username": username}},
    )
    if not res or not res.get("data", {}).get("matchedUser"):
        return None
    totals = {x["difficulty"]: x["count"] for x in res["data"].get("allQuestionsCount", [])}
    solved = {x["difficulty"]: x["count"] for x in res["data"]["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]}
    return {
        "is_sample": False,
        "username": username,
        "total": solved.get("All", 0),
        "total_max": totals.get("All", 3400),
        "easy": solved.get("Easy", 0),
        "easy_max": totals.get("Easy", 850),
        "medium": solved.get("Medium", 0),
        "medium_max": totals.get("Medium", 1780),
        "hard": solved.get("Hard", 0),
        "hard_max": totals.get("Hard", 770),
    }


def load_data() -> dict[str, Any]:
    """Fetch live GitHub GraphQL/public data + avatar, falling back to sample_data.json."""
    sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    is_sample = True
    achievements_is_sample = True

    data: dict[str, Any] = dict(sample)
    avatar_bytes: bytes | None = None

    # 1. Try GraphQL API if GITHUB_TOKEN is provided
    if token:
        gql = """
        query($login: String!) {
          user(login: $login) {
            name
            avatarUrl
            createdAt
            followers { totalCount }
            repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
              totalCount
              nodes {
                name
                stargazerCount
                languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
                  edges { size node { name } }
                }
              }
            }
            repositoriesContributedTo(first: 100, contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) {
              totalCount
            }
            contributionsCollection {
              totalCommitContributions
              totalPullRequestContributions
              totalIssueContributions
              restrictedContributionsCount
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
        resp = _http_post_json(
            "https://api.github.com/graphql",
            {"query": gql, "variables": {"login": USERNAME}},
            headers={"Authorization": f"Bearer {token}"},
        )
        user = (resp or {}).get("data", {}).get("user")
        if user:
            is_sample = False
            cc = user["contributionsCollection"]
            cal_weeks = cc["contributionCalendar"]["weeks"]
            lv_map = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
            days = []
            for w in cal_weeks:
                for d in w["contributionDays"]:
                    days.append({
                        "date": d["date"],
                        "count": int(d["contributionCount"]),
                        "level": lv_map.get(d["contributionLevel"], 0),
                    })
            days.sort(key=lambda x: x["date"])

            lang_bytes: dict[str, int] = {}
            total_stars = 0
            for repo in user["repositories"]["nodes"]:
                total_stars += int(repo["stargazerCount"])
                for edge in repo["languages"]["edges"]:
                    lname = edge["node"]["name"]
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + int(edge["size"])

            data.update({
                "source": "github_graphql",
                "name": user.get("name") or PROFILE["name"],
                "created_at": user["createdAt"],
                "followers": int(user["followers"]["totalCount"]),
                "public_repos": int(user["repositories"]["totalCount"]),
                "total_stars": total_stars,
                "commits": int(cc["totalCommitContributions"]) + int(cc.get("restrictedContributionsCount", 0)),
                "prs": int(cc["totalPullRequestContributions"]),
                "issues": int(cc["totalIssueContributions"]),
                "contributed_to": int(user["repositoriesContributedTo"]["totalCount"]),
                "languages": dict(sorted(lang_bytes.items(), key=lambda x: -x[1])),
                "calendar": days,
            })
            if user.get("avatarUrl"):
                avatar_bytes = _http_get(user["avatarUrl"])

    # 2. Fallback to public GitHub avatar if not yet downloaded
    if avatar_bytes is None:
        avatar_bytes = _http_get(f"https://avatars.githubusercontent.com/{USERNAME}?size=460")
    if avatar_bytes is None and AVATAR_FALLBACK_PATH.exists():
        avatar_bytes = AVATAR_FALLBACK_PATH.read_bytes()

    # 3. Scrape achievements if online
    scraped_ach = _scrape_achievements(USERNAME)
    if scraped_ach:
        data["achievements"] = scraped_ach
        achievements_is_sample = False

    # 4. Try LeetCode if LEETCODE_USERNAME set
    lc = _fetch_leetcode(LEETCODE_USERNAME)
    if lc:
        data["leetcode"] = lc

    # Account age in years
    created = dt.datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    years = max(1, round((now - created).days / 365.25, 1))

    data["years"] = years
    data["is_sample"] = is_sample
    data["achievements_is_sample"] = achievements_is_sample
    data["streaks"] = _compute_streaks(data["calendar"])
    data["avatar_bytes"] = avatar_bytes
    return data


# ---------------------------------------------------------------------------
# SVG Builder Utility (tracks characters used per font for exact subsetting)
# ---------------------------------------------------------------------------


class SVGCard:
    def __init__(self, width: int, height: int, fonts: FontManager, title: str) -> None:
        self.w = width
        self.h = height
        self.fonts = fonts
        self.title = title
        self.used_chars: dict[tuple[str, int], set[str]] = {}
        self.defs: list[str] = []
        self.styles: list[str] = []
        self.body: list[str] = []

    def track(self, text: str, family: str = "Bricolage Grotesque", weight: int = 500) -> str:
        s = self.used_chars.setdefault((family, weight), set())
        s.update(str(text))
        return esc(text)

    def tw(self, text: str, family: str = "Bricolage Grotesque", weight: int = 500, size: float = 14.0) -> float:
        return self.fonts.measure(str(text), family, weight, size)

    def text(
        self,
        x: float,
        y: float,
        content: str,
        *,
        family: str = "Bricolage Grotesque",
        weight: int = 500,
        size: float = 14.0,
        fill: str = TEXT,
        anchor: str = "start",
        cls: str = "",
        extra: str = "",
    ) -> str:
        t = self.track(content, family, weight)
        cls_attr = f' class="{esc(cls)}"' if cls else ""
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="\'{family}\', sans-serif" '
            f'font-weight="{weight}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}"{cls_attr} {extra}>{t}</text>'
        )

    def mono(
        self,
        x: float,
        y: float,
        content: str,
        *,
        size: float = 13.0,
        fill: str = MUTED,
        anchor: str = "start",
        cls: str = "",
        extra: str = "",
    ) -> str:
        t = self.track(content, "Fragment Mono", 400)
        cls_attr = f' class="{esc(cls)}"' if cls else ""
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="\'Fragment Mono\', monospace" '
            f'font-weight="400" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}"{cls_attr} {extra}>{t}</text>'
        )

    def render(self) -> str:
        font_css = self.fonts.font_face_css(self.used_chars)
        reduced_motion = (
            "@media (prefers-reduced-motion: reduce) {\n"
            "  *, *::before, *::after {\n"
            "    animation-duration: 0.001ms !important;\n"
            "    animation-iteration-count: 1 !important;\n"
            "    transition-duration: 0.001ms !important;\n"
            "  }\n"
            "}"
        )
        all_css = "\n".join([font_css, reduced_motion, *self.styles])
        defs_xml = "\n".join(self.defs)
        body_xml = "\n".join(self.body)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" '
            f'aria-label="{esc(self.title)}">\n'
            f'<title>{esc(self.title)}</title>\n'
            f'<style><![CDATA[\n{all_css}\n]]></style>\n'
            f'<defs>\n{defs_xml}\n</defs>\n'
            f'<rect x="0.5" y="0.5" width="{self.w - 1}" height="{self.h - 1}" rx="18" '
            f'fill="{BG}" stroke="{BORDER}" stroke-width="1"/>\n'
            f'{body_xml}\n'
            f'</svg>\n'
        )


def icon_group(icons: dict[str, Any], slug: str, x: float, y: float, size: float, fill: str) -> str:
    """Render a simple-icons 24x24 path scaled to `size` at (x, y)."""
    ic = icons.get(slug) or icons["github"]
    sc = size / 24.0
    return f'<g transform="translate({x:.2f},{y:.2f}) scale({sc:.4f})"><path d="{esc(ic["path"])}" fill="{fill}"/></g>'


def heat_color(level: int, count: int) -> str:
    if count <= 0 or level <= 0:
        return HEAT_SCALE[0]
    if level == 1:
        return HEAT_SCALE[1]
    if level == 2:
        return HEAT_SCALE[2]
    if level == 3:
        return HEAT_SCALE[3]
    if count >= 6:
        return HEAT_SCALE[5]
    return HEAT_SCALE[4]


# ---------------------------------------------------------------------------
# Card 1: Header (Avatar Mosaic + 52-week Halo + 8 Orbiting Logos + Profile)
# ---------------------------------------------------------------------------


def build_header_card(data: dict[str, Any], fonts: FontManager, icons: dict[str, Any]) -> str:
    c = SVGCard(1280, 440, fonts, f"{PROFILE['name']} GitHub Profile Header")
    cx, cy = 230.0, 220.0
    av_r = 104.0

    # Prepare avatar image data URI and ~450 mosaic tiles sampled from avatar
    im = Image.open(io.BytesIO(data["avatar_bytes"])).convert("RGB")
    im_lg = im.resize((220, 220), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im_lg.save(buf, format="JPEG", quality=88)
    av_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    grid_n = 24
    im_sm = im.resize((grid_n, grid_n), Image.Resampling.BILINEAR)
    step = (av_r * 2.0) / grid_n
    tiles_svg: list[str] = []
    tile_idx = 0
    for gy in range(grid_n):
        for gx in range(grid_n):
            px = (gx + 0.5) * step - av_r
            py = (gy + 0.5) * step - av_r
            if math.hypot(px, py) <= av_r - 2.0:
                r, g, b = im_sm.getpixel((gx, gy))
                col = rgb_to_hex(r, g, b)
                # Deterministic scatter offset
                ang = (tile_idx * 2.39996) % (2 * math.pi)
                dist = 55 + ((tile_idx * 37) % 95)
                dx = math.cos(ang) * dist
                dy = math.sin(ang) * dist
                rot = ((tile_idx * 53) % 180) - 90
                delay = (tile_idx % 28) * 0.035
                tx = cx + px - step * 0.45
                ty = cy + py - step * 0.45
                sz = step * 0.90
                if STATIC:
                    style_attr = ""
                else:
                    style_attr = f' style="--dx:{dx:.1f}px;--dy:{dy:.1f}px;--r:{rot}deg;animation-delay:{delay:.2f}s"'
                tiles_svg.append(
                    f'<rect class="m-tile" x="{tx:.1f}" y="{ty:.1f}" width="{sz:.1f}" height="{sz:.1f}" '
                    f'rx="2" fill="{col}"{style_attr}/>'
                )
                tile_idx += 1

    c.defs.append(f"""
    <clipPath id="avClip"><circle cx="{cx}" cy="{cy}" r="{av_r}"/></clipPath>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{TANGERINE}"/>
      <stop offset="50%" stop-color="{BUTTER}"/>
      <stop offset="100%" stop-color="{SAGE}"/>
    </linearGradient>
    <linearGradient id="scanGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="hdrGlow" cx="18%" cy="50%" r="48%">
      <stop offset="0%" stop-color="{TANGERINE}" stop-opacity="0.14"/>
      <stop offset="60%" stop-color="{BUTTER}" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="{BG}" stop-opacity="0"/>
    </radialGradient>
    """)

    if not STATIC:
        c.styles.append("""
        @keyframes spinSlow { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        @keyframes spinRev  { from { transform: rotate(360deg); } to { transform: rotate(0deg); } }
        @keyframes tileCycle {
          0%, 8%   { transform: translate(var(--dx), var(--dy)) rotate(var(--r)) scale(0.35); opacity: 0; }
          22%, 68% { transform: translate(0px, 0px) rotate(0deg) scale(1); opacity: 1; }
          84%, 100%{ transform: translate(var(--dx), var(--dy)) rotate(var(--r)) scale(0.35); opacity: 0; }
        }
        @keyframes photoFade {
          0%, 22%  { opacity: 0; }
          32%, 66% { opacity: 1; }
          78%, 100%{ opacity: 0; }
        }
        @keyframes scanSweep {
          0%, 34%  { transform: translate(-220px, -220px); opacity: 0; }
          42%      { opacity: 1; }
          56%      { transform: translate(220px, 220px); opacity: 0; }
          100%     { transform: translate(220px, 220px); opacity: 0; }
        }
        @keyframes cursorBlink { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }
        @keyframes role0 { 0%, 22% { opacity: 1; } 25%, 100% { opacity: 0; } }
        @keyframes role1 { 0%, 24% { opacity: 0; } 25%, 47% { opacity: 1; } 50%, 100% { opacity: 0; } }
        @keyframes role2 { 0%, 49% { opacity: 0; } 50%, 72% { opacity: 1; } 75%, 100% { opacity: 0; } }
        @keyframes role3 { 0%, 74% { opacity: 0; } 75%, 97% { opacity: 1; } 100% { opacity: 0; } }
        .ring-spin { transform-box: fill-box; transform-origin: center; animation: spinSlow 16s linear infinite; }
        .orbit-spin { transform-box: fill-box; transform-origin: center; animation: spinSlow 28s linear infinite; }
        .orbit-counter { transform-box: fill-box; transform-origin: center; animation: spinRev 28s linear infinite; }
        .m-tile { transform-box: fill-box; transform-origin: center; animation: tileCycle 14s cubic-bezier(0.22,1,0.36,1) infinite; }
        .av-photo { animation: photoFade 14s ease-in-out infinite; }
        .av-scan { animation: scanSweep 14s ease-in-out infinite; }
        .t-cur { animation: cursorBlink 1s steps(1) infinite; }
        .r0 { animation: role0 12s steps(1) infinite; }
        .r1 { animation: role1 12s steps(1) infinite; }
        .r2 { animation: role2 12s steps(1) infinite; }
        .r3 { animation: role3 12s steps(1) infinite; }
        """)

    c.body.append(f'<rect x="1" y="1" width="1278" height="438" rx="18" fill="url(#hdrGlow)"/>')

    # 52 weekly radial contribution bars
    cal = data["calendar"]
    weeks_totals = []
    for w_i in range(52):
        chunk = cal[w_i * 7: (w_i + 1) * 7]
        weeks_totals.append(sum(d["count"] for d in chunk))
    max_wk = max(weeks_totals) if weeks_totals and max(weeks_totals) > 0 else 1
    halo_bars = []
    for i in range(52):
        ang = -math.pi / 2 + (i / 52.0) * 2 * math.pi
        val = weeks_totals[i] if i < len(weeks_totals) else 0
        bar_len = 8.0 + (val / max_wk) * 22.0
        r1, r2 = 126.0, 126.0 + bar_len
        x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
        x2, y2 = cx + math.cos(ang) * r2, cy + math.sin(ang) * r2
        lvl = 0 if val == 0 else min(5, 1 + int((val / max_wk) * 4.5))
        col = HEAT_SCALE[lvl]
        halo_bars.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{col}" stroke-width="3.2" stroke-linecap="round"/>'
        )
    c.body.append("\n".join(halo_bars))

    # Dashed orbit circle + 8 tech logos
    orbit_r = 178.0
    c.body.append(
        f'<circle cx="{cx}" cy="{cy}" r="{orbit_r}" fill="none" stroke="{BORDER}" '
        f'stroke-width="1.2" stroke-dasharray="4 6"/>'
    )
    orbit_slugs = ["nodedotjs", "python", "typescript", "postgresql", "react", "docker", "figma", "openjdk"]
    orbit_nodes = []
    for idx, slug in enumerate(orbit_slugs):
        ang = (idx / len(orbit_slugs)) * 2 * math.pi
        ox = cx + math.cos(ang) * orbit_r
        oy = cy + math.sin(ang) * orbit_r
        ic = icons[slug]
        col = darken_if_light(ic["hex"], 0.72) if slug != "openjdk" else TANGERINE
        orbit_nodes.append(
            f'<g transform="translate({ox:.1f},{oy:.1f})">'
            f'<g class="orbit-counter">'
            f'<circle cx="0" cy="0" r="16" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1.2"/>'
            f'{icon_group(icons, slug, -9, -9, 18, col)}'
            f'</g></g>'
        )
    c.body.append(f'<g class="orbit-spin">{"".join(orbit_nodes)}</g>')

    # Spinning gradient ring around avatar
    c.body.append(
        f'<circle class="ring-spin" cx="{cx}" cy="{cy}" r="115" fill="none" '
        f'stroke="url(#ringGrad)" stroke-width="3.5" stroke-dasharray="280 55 190 45"/>'
    )
    c.body.append(f'<circle cx="{cx}" cy="{cy}" r="{av_r + 3}" fill="{BG_SOFT}" stroke="{BORDER}" stroke-width="1"/>')

    # Avatar mosaic + photo + scan sweep (clipped)
    if STATIC:
        c.body.append(
            f'<g clip-path="url(#avClip)">'
            f'<image x="{cx - av_r}" y="{cy - av_r}" width="{av_r * 2}" height="{av_r * 2}" '
            f'href="data:image/jpeg;base64,{av_b64}"/>'
            f'</g>'
        )
    else:
        c.body.append(
            f'<g clip-path="url(#avClip)">'
            f'{"".join(tiles_svg)}'
            f'<image class="av-photo" x="{cx - av_r}" y="{cy - av_r}" width="{av_r * 2}" height="{av_r * 2}" '
            f'href="data:image/jpeg;base64,{av_b64}"/>'
            f'<rect class="av-scan" x="{cx - av_r - 30}" y="{cy - av_r - 30}" width="65" height="{av_r * 3}" '
            f'transform="rotate(28 {cx} {cy})" fill="url(#scanGrad)"/>'
            f'</g>'
        )

    # Small status bubble
    st_text = PROFILE["status"]
    st_w = c.tw(st_text, "Fragment Mono", 400, 11.5) + 36
    st_x = cx - st_w / 2
    st_y = cy + av_r - 8
    c.body.append(
        f'<rect x="{st_x:.1f}" y="{st_y:.1f}" width="{st_w:.1f}" height="26" rx="13" '
        f'fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1.2"/>'
        f'<circle cx="{st_x + 14:.1f}" cy="{st_y + 13:.1f}" r="4" fill="{SAGE}"/>'
        f'{c.mono(st_x + 24, st_y + 17, st_text, size=11.5, fill=TEXT)}'
    )

    # Right side: terminal prompt, 70px Bricolage 800 name, 4-role typewriter, info lines, stats
    rx = 468.0
    c.body.append(c.mono(rx, 74, "~/github $ ", size=15, fill=TANGERINE))
    prompt_w = c.tw("~/github $ ", "Fragment Mono", 400, 15)
    c.body.append(c.mono(rx + prompt_w, 74, "whoami", size=15, fill=MUTED))

    c.body.append(c.text(rx, 148, PROFILE["name"], family="Bricolage Grotesque", weight=800, size=70, fill=TEXT))

    # Role typewriter cycle (with tangerine block cursor)
    c.body.append(f'<rect x="{rx}" y="170" width="760" height="36" rx="8" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1"/>')
    c.body.append(c.mono(rx + 14, 193, ">", size=14, fill=TANGERINE))
    if STATIC:
        role_s = PROFILE["roles"][0]
        rw = c.tw(role_s, "Fragment Mono", 400, 15)
        c.body.append(c.mono(rx + 32, 193, role_s, size=15, fill=BUTTER))
        c.body.append(f'<rect x="{rx + 36 + rw:.1f}" y="180" width="9" height="16" rx="1.5" fill="{TANGERINE}"/>')
    else:
        for i, role_s in enumerate(PROFILE["roles"]):
            rw = c.tw(role_s, "Fragment Mono", 400, 15)
            c.body.append(
                f'<g class="r{i}">'
                f'{c.mono(rx + 32, 193, role_s, size=15, fill=BUTTER)}'
                f'<rect class="t-cur" x="{rx + 36 + rw:.1f}" y="180" width="9" height="16" rx="1.5" fill="{TANGERINE}"/>'
                f'</g>'
            )

    # Location, College, Current Learning lines with small drawn icons
    # Pin icon
    c.body.append(
        f'<g transform="translate({rx},230)" fill="none" stroke="{TANGERINE}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M9 17s-5.5-4.7-5.5-9A5.5 5.5 0 0 1 14.5 8c0 4.3-5.5 9-5.5 9z"/>'
        f'<circle cx="9" cy="8" r="1.8" fill="{TANGERINE}"/></g>'
    )
    c.body.append(c.text(rx + 28, 244, PROFILE["location"], size=15.5, fill=TEXT))

    # Graduation cap icon
    c.body.append(
        f'<g transform="translate({rx},262)" fill="none" stroke="{BUTTER}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M1 7l8-4 8 4-8 4-8-4z"/><path d="M4 9v4.5c0 1.4 2.2 2.5 5 2.5s5-1.1 5-2.5V9"/>'
        f'<path d="M17 7v5"/></g>'
    )
    c.body.append(c.text(rx + 28, 276, PROFILE["college"], size=15.5, fill=TEXT))

    # Terminal / Book icon for learning
    c.body.append(
        f'<g transform="translate({rx},294)" fill="none" stroke="{SAGE}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<polyline points="3 5 7 9 3 13"/><line x1="9" y1="13" x2="15" y2="13"/></g>'
    )
    c.body.append(c.text(rx + 28, 308, f"Currently learning {PROFILE['learning']}", size=15.5, fill=TEXT))

    # Bottom 4 stat pills (Followers, Stars, Repos, Yearly Contributions)
    stats = [
        ("FOLLOWERS", fmt_num(data["followers"]), BLUSH),
        ("STARS", fmt_num(data["total_stars"]), BUTTER),
        ("REPOS", fmt_num(data["public_repos"]), SAGE),
        ("YEARLY CONTRIBS", fmt_num(data["streaks"]["total"]), TANGERINE),
    ]
    sx = rx
    sy = 342.0
    for lbl, val, acc in stats:
        lw = c.tw(lbl, "Fragment Mono", 400, 10.5)
        vw = c.tw(val, "Bricolage Grotesque", 800, 22)
        pw = max(lw, vw) + 34
        c.body.append(
            f'<rect x="{sx:.1f}" y="{sy}" width="{pw:.1f}" height="62" rx="12" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1"/>'
            f'<rect x="{sx:.1f}" y="{sy}" width="4" height="62" rx="2" fill="{acc}"/>'
            f'{c.mono(sx + 16, sy + 22, lbl, size=10.5, fill=MUTED)}'
            f'{c.text(sx + 16, sy + 49, val, weight=800, size=22, fill=TEXT)}'
        )
        sx += pw + 14

    if data.get("is_sample"):
        c.body.append(c.mono(1258, 28, "snapshot", size=10.5, fill=MUTED, anchor="end"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 2: About as a Chat App (8 alternating bubbles + typing indicator)
# ---------------------------------------------------------------------------


def build_about_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 560, fonts, f"About {PROFILE['name']} — Chat")

    im = Image.open(io.BytesIO(data["avatar_bytes"])).convert("RGB").resize((80, 80), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    av_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    c.defs.append("""
    <clipPath id="miniAvClip"><circle cx="46" cy="40" r="20"/></clipPath>
    """)

    if not STATIC:
        c.styles.append("""
        @keyframes dotBounce {
          0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
          30% { transform: translateY(-4px); opacity: 1; }
        }
        .td1 { animation: dotBounce 1s ease-in-out infinite; }
        .td2 { animation: dotBounce 1s ease-in-out 0.16s infinite; }
        .td3 { animation: dotBounce 1s ease-in-out 0.32s infinite; }
        """)

    # Header bar
    c.body.append(
        f'<rect x="1" y="1" width="1278" height="78" rx="18" fill="{BG_ELEVATED}"/>'
        f'<rect x="1" y="60" width="1278" height="19" fill="{BG_ELEVATED}"/>'
        f'<line x1="1" y1="79" x2="1279" y2="79" stroke="{BORDER}" stroke-width="1"/>'
        f'<g clip-path="url(#miniAvClip)">'
        f'<image x="26" y="20" width="40" height="40" href="data:image/jpeg;base64,{av_b64}"/>'
        f'</g>'
        f'<circle cx="60" cy="54" r="6" fill="{SAGE}" stroke="{BG_ELEVATED}" stroke-width="2"/>'
        f'{c.text(80, 38, PROFILE["name"], weight=700, size=18, fill=TEXT)}'
        f'{c.mono(80, 57, "online · usually replies in a commit", size=12, fill=SAGE)}'
        f'{c.mono(1248, 46, "VIT-Vellore · Final Year", size=12, fill=MUTED, anchor="end")}'
    )

    messages = [
        ("q", "What are you studying right now?"),
        ("a", "Final year Integrated M.Tech in Software Engineering at VIT Vellore."),
        ("q", "What kind of engineering excites you most?"),
        ("a", "Backend development — concurrency-safe APIs, databases, and scalable systems."),
        ("q", "What's in your daily tech toolkit?"),
        ("a", "Node.js, TypeScript, Python, Java, PostgreSQL, MongoDB, and React."),
        ("q", "What else are you exploring beyond coursework?"),
        ("a", "Cloud architecture (AWS & Azure), AI workflows, and crisp UI/UX in Figma."),
    ]

    # 22s loop across 8 messages (~2.2s per message, hold to 92%, reset)
    y = 102.0
    for idx, (kind, msg) in enumerate(messages):
        is_q = kind == "q"
        bg_col = BG_SOFT if is_q else TANGERINE
        fg_col = TEXT if is_q else DARK_INK
        tw_px = c.tw(msg, "Bricolage Grotesque", 500, 15.5)
        bw = min(920.0, tw_px + 38.0)
        bh = 44.0
        bx = 34.0 if is_q else (1280.0 - 34.0 - bw)
        tx = bx + 19.0

        # Animation timings in 22s cycle
        t_start = idx * 9.5  # % of 22s
        t_type_end = t_start + 3.5
        t_show = t_type_end + 0.5
        if not STATIC:
            c.styles.append(f"""
            @keyframes typ{idx} {{
              0%, {max(0.0, t_start - 0.5):.1f}% {{ opacity: 0; }}
              {t_start:.1f}%, {t_type_end:.1f}% {{ opacity: 1; }}
              {t_show:.1f}%, 100% {{ opacity: 0; }}
            }}
            @keyframes msg{idx} {{
              0%, {t_type_end:.1f}% {{ opacity: 0; transform: translateY(6px); }}
              {t_show:.1f}%, 92% {{ opacity: 1; transform: translateY(0); }}
              97%, 100% {{ opacity: 0; transform: translateY(6px); }}
            }}
            .typ-{idx} {{ animation: typ{idx} 22s linear infinite; }}
            .msg-{idx} {{ animation: msg{idx} 22s ease-out infinite; }}
            """)
            # Typing indicator pill
            ix = 34.0 if is_q else (1280.0 - 34.0 - 66.0)
            c.body.append(
                f'<g class="typ-{idx}">'
                f'<rect x="{ix:.1f}" y="{y:.1f}" width="66" height="34" rx="17" fill="{bg_col}" '
                f'stroke="{BORDER if is_q else bg_col}" stroke-width="1"/>'
                f'<circle class="td1" cx="{ix + 21:.1f}" cy="{y + 17:.1f}" r="3.5" fill="{fg_col}"/>'
                f'<circle class="td2" cx="{ix + 33:.1f}" cy="{y + 17:.1f}" r="3.5" fill="{fg_col}"/>'
                f'<circle class="td3" cx="{ix + 45:.1f}" cy="{y + 17:.1f}" r="3.5" fill="{fg_col}"/>'
                f'</g>'
            )

        cls_m = "" if STATIC else f"msg-{idx}"
        stroke_c = BORDER if is_q else TANGERINE
        c.body.append(
            f'<g class="{cls_m}">'
            f'<rect x="{bx:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="16" '
            f'fill="{bg_col}" stroke="{stroke_c}" stroke-width="1"/>'
            f'{c.text(tx, y + 27.5, msg, weight=500, size=15.5, fill=fg_col)}'
            f'</g>'
        )
        y += 54.0

    return c.render()


# ---------------------------------------------------------------------------
# Card 3: Tech Stack — 36 tools on 3 tilted 3D rings with glossy cream balls
# ---------------------------------------------------------------------------


def build_tech_stack_card(fonts: FontManager, icons: dict[str, Any]) -> str:
    c = SVGCard(1280, 510, fonts, "Tech Stack — 36 Tools on 3D Rings")

    c.defs.append(f"""
    <radialGradient id="creamBall" cx="34%" cy="28%" r="70%">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="55%" stop-color="#EFE9DF"/>
      <stop offset="86%" stop-color="#CEC5B7"/>
      <stop offset="100%" stop-color="#B7AD9E"/>
    </radialGradient>
    <filter id="ballShadow" x="-30%" y="-30%" width="160%" height="180%">
      <feDropShadow dx="0" dy="6" stdDeviation="5" flood-color="#000000" flood-opacity="0.55"/>
    </filter>
    """)

    c.body.append(c.mono(36, 44, "// TECH STACK", size=12, fill=TANGERINE))
    c.body.append(c.text(36, 76, "Tools & Technologies", weight=800, size=30, fill=TEXT))
    c.body.append(c.mono(1244, 72, "36 tools · 3 tilted orbital rings", size=12, fill=MUTED, anchor="end"))

    centers = [235.0, 640.0, 1045.0]
    cy = 295.0
    rx, ry = 160.0, 62.0

    for r_idx, ring in enumerate(PROFILE["rings"]):
        cx = centers[r_idx]
        tilt = -12.0 if r_idx != 1 else 12.0
        direction = 1 if r_idx % 2 == 0 else -1
        acc = ring["color"]
        dur = 18 + r_idx * 2

        # Ring title above ring
        c.body.append(c.mono(cx, 126, ring["title"], size=13, fill=acc, anchor="middle"))

        # Back & front clip paths in tilted ring local frame (split at y = 0)
        c.defs.append(
            f'<clipPath id="ringBack{r_idx}"><rect x="{-rx - 60}" y="{-ry - 60}" width="{(rx + 60) * 2}" height="{ry + 60}"/></clipPath>'
            f'<clipPath id="ringFront{r_idx}"><rect x="{-rx - 60}" y="0" width="{(rx + 60) * 2}" height="{ry + 60}"/></clipPath>'
        )

        # Central glowing core orb
        c.defs.append(
            f'<radialGradient id="coreGlow{r_idx}" cx="50%" cy="50%" r="50%">'
            f'<stop offset="0%" stop-color="{acc}" stop-opacity="0.28"/>'
            f'<stop offset="100%" stop-color="{acc}" stop-opacity="0"/>'
            f'</radialGradient>'
        )

        def build_orbit_items(layer: str) -> str:
            items_out = []
            n = len(ring["items"])
            steps = 24
            for i, slug in enumerate(ring["items"]):
                ic = icons.get(slug, icons["github"])
                brand = darken_if_light(ic["hex"], 0.56)
                phase = (i / n) * 2 * math.pi
                if STATIC:
                    ang = phase
                    px = rx * math.cos(ang)
                    py = ry * math.sin(ang)
                    depth = (math.sin(ang) + 1.0) / 2.0  # 0 back -> 1 front
                    if (layer == "back" and py >= 0) or (layer == "front" and py < 0):
                        continue
                    sc = 0.68 + depth * 0.42
                    op = 0.58 + depth * 0.42
                    items_out.append(
                        f'<g transform="translate({px:.1f},{py:.1f}) scale({sc:.3f})" opacity="{op:.2f}">'
                        f'<circle cx="0" cy="0" r="22" fill="url(#creamBall)" filter="url(#ballShadow)"/>'
                        f'<ellipse cx="-7" cy="-8" rx="7" ry="4" transform="rotate(-25 -7 -8)" fill="#FFFFFF" opacity="0.65"/>'
                        f'{icon_group(icons, slug, -11, -11, 22, brand)}'
                        f'</g>'
                    )
                else:
                    vals_tx = []
                    vals_sc = []
                    vals_op = []
                    for s in range(steps + 1):
                        t_frac = s / steps
                        ang = phase + direction * t_frac * 2 * math.pi
                        px = rx * math.cos(ang)
                        py = ry * math.sin(ang)
                        depth = (math.sin(ang) + 1.0) / 2.0
                        sc = 0.68 + depth * 0.42
                        op = 0.58 + depth * 0.42
                        vals_tx.append(f"{px:.1f} {py:.1f}")
                        vals_sc.append(f"{sc:.3f}")
                        vals_op.append(f"{op:.2f}")
                    items_out.append(
                        f'<g>'
                        f'<animateTransform attributeName="transform" type="translate" '
                        f'values="{";".join(vals_tx)}" dur="{dur}s" repeatCount="indefinite"/>'
                        f'<g>'
                        f'<animateTransform attributeName="transform" type="scale" '
                        f'values="{";".join(vals_sc)}" dur="{dur}s" repeatCount="indefinite"/>'
                        f'<animate attributeName="opacity" values="{";".join(vals_op)}" dur="{dur}s" repeatCount="indefinite"/>'
                        f'<circle cx="0" cy="0" r="22" fill="url(#creamBall)" filter="url(#ballShadow)"/>'
                        f'<ellipse cx="-7" cy="-8" rx="7" ry="4" transform="rotate(-25 -7 -8)" fill="#FFFFFF" opacity="0.65"/>'
                        f'{icon_group(icons, slug, -11, -11, 22, brand)}'
                        f'</g></g>'
                    )
            return "\n".join(items_out)

        # Assemble ring in order: back-half items -> ring track + center badge -> front-half items
        back_clip = f' clip-path="url(#ringBack{r_idx})"' if not STATIC else ""
        front_clip = f' clip-path="url(#ringFront{r_idx})"' if not STATIC else ""
        c.body.append(
            f'<g transform="translate({cx},{cy}) rotate({tilt})">'
            f'<circle cx="0" cy="0" r="95" fill="url(#coreGlow{r_idx})"/>'
            f'<g{back_clip}>{build_orbit_items("back")}</g>'
            f'<ellipse cx="0" cy="0" rx="{rx}" ry="{ry}" fill="none" stroke="{acc}" stroke-opacity="0.32" stroke-width="1.5" stroke-dasharray="5 5"/>'
            f'<circle cx="0" cy="0" r="28" fill="{BG_ELEVATED}" stroke="{acc}" stroke-width="1.5"/>'
            f'<g transform="rotate({-tilt})">{c.mono(0, 4, f"12", size=14, fill=acc, anchor="middle")}</g>'
            f'<g{front_clip}>{build_orbit_items("front")}</g>'
            f'</g>'
        )

        # Compact legend of the 12 tool names below each ring
        names = [icons[s]["title"] for s in ring["items"]]
        line1 = " · ".join(names[:6])
        line2 = " · ".join(names[6:])
        c.body.append(c.mono(cx, 438, line1, size=10.5, fill=MUTED, anchor="middle"))
        c.body.append(c.mono(cx, 456, line2, size=10.5, fill=MUTED, anchor="middle"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 4a: GitHub Stats (Isometric 3D Bars + Gold 3D Rank Coin)
# ---------------------------------------------------------------------------


def _compute_rank(data: dict[str, Any]) -> tuple[str, int]:
    score = (
        data["commits"] * 1.2
        + data["prs"] * 4.0
        + data["issues"] * 2.0
        + data["total_stars"] * 3.0
        + data["followers"] * 2.5
        + data["public_repos"] * 2.0
    )
    if score >= 900:
        return "S", 96
    if score >= 550:
        return "A+", 88
    if score >= 320:
        return "A", 78
    if score >= 180:
        return "A-", 68
    if score >= 90:
        return "B+", 58
    return "B", 45


def build_stats_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(630, 390, fonts, "GitHub Stats & Rank")
    rank_label, rank_pct = _compute_rank(data)

    c.defs.append(f"""
    <linearGradient id="goldFace" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFF0A8"/>
      <stop offset="45%" stop-color="{BUTTER}"/>
      <stop offset="100%" stop-color="#C9871C"/>
    </linearGradient>
    <linearGradient id="goldRim" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#B87414"/>
      <stop offset="100%" stop-color="#6F4205"/>
    </linearGradient>
    """)

    if not STATIC:
        c.styles.append("""
        @keyframes coinFlip {
          0%, 72%  { transform: scaleX(1); }
          84%      { transform: scaleX(0.08); }
          96%, 100%{ transform: scaleX(1); }
        }
        @keyframes barRise {
          0%   { transform: scaleY(0.05); opacity: 0.3; }
          100% { transform: scaleY(1); opacity: 1; }
        }
        .coin-3d { transform-box: fill-box; transform-origin: center; animation: coinFlip 6s ease-in-out infinite; }
        """)

    c.body.append(c.mono(28, 38, "// GITHUB STATS", size=11.5, fill=TANGERINE))
    c.body.append(c.text(28, 66, "Activity Metrics", weight=800, size=24, fill=TEXT))
    if data.get("is_sample"):
        c.body.append(c.mono(602, 38, "sample", size=10.5, fill=MUTED, anchor="end"))

    # Isometric 3D bars (log-scaled)
    metrics = [
        ("Commits", data["commits"], TANGERINE),
        ("Stars", data["total_stars"], BUTTER),
        ("Repos", data["public_repos"], SAGE),
        ("PRs", data["prs"], BLUSH),
        ("Followers", data["followers"], TANGERINE),
        ("Issues", data["issues"], SAGE),
    ]
    max_log = max(math.log1p(m[1]) for m in metrics) or 1.0
    floor_y = 308.0
    start_x = 58.0
    spacing = 60.0
    bw = 18.0
    dx, dy = 14.0, -8.0

    # Isometric floor lines
    c.body.append(
        f'<polygon points="34,{floor_y + 12} 418,{floor_y + 12} 442,{floor_y - 6} 58,{floor_y - 6}" '
        f'fill="{BG_SOFT}" stroke="{BORDER}" stroke-width="1"/>'
    )

    for idx, (lbl, val, col) in enumerate(metrics):
        bx = start_x + idx * spacing
        h = 26.0 + (math.log1p(val) / max_log) * 145.0
        top_y = floor_y - h
        col_dark = lerp_color(col, "#000000", 0.38)
        col_top = lerp_color(col, "#FFFFFF", 0.25)

        if STATIC:
            h_cur = h
            top_cur = floor_y - h_cur
            bar_svg = (
                # Front face
                f'<polygon points="{bx},{top_cur} {bx + bw},{top_cur} {bx + bw},{floor_y} {bx},{floor_y}" fill="{col}"/>'
                # Right side face
                f'<polygon points="{bx + bw},{top_cur} {bx + bw + dx},{top_cur + dy} {bx + bw + dx},{floor_y + dy} {bx + bw},{floor_y}" fill="{col_dark}"/>'
                # Top face
                f'<polygon points="{bx},{top_cur} {bx + dx},{top_cur + dy} {bx + bw + dx},{top_cur + dy} {bx + bw},{top_cur}" fill="{col_top}"/>'
            )
            val_svg = c.mono(bx + bw / 2 + 4, top_cur - 12, fmt_num(val), size=11.5, fill=TEXT, anchor="middle")
        else:
            delay = 0.15 + idx * 0.12
            # SMIL growth from floor
            front_0 = f"{bx},{floor_y} {bx + bw},{floor_y} {bx + bw},{floor_y} {bx},{floor_y}"
            front_1 = f"{bx},{top_y:.1f} {bx + bw},{top_y:.1f} {bx + bw},{floor_y} {bx},{floor_y}"
            side_0 = f"{bx + bw},{floor_y} {bx + bw + dx},{floor_y + dy} {bx + bw + dx},{floor_y + dy} {bx + bw},{floor_y}"
            side_1 = f"{bx + bw},{top_y:.1f} {bx + bw + dx},{top_y + dy:.1f} {bx + bw + dx},{floor_y + dy} {bx + bw},{floor_y}"
            top_0 = f"{bx},{floor_y} {bx + dx},{floor_y + dy} {bx + bw + dx},{floor_y + dy} {bx + bw},{floor_y}"
            top_1 = f"{bx},{top_y:.1f} {bx + dx},{top_y + dy:.1f} {bx + bw + dx},{top_y + dy:.1f} {bx + bw},{top_y:.1f}"
            bar_svg = (
                f'<polygon points="{front_0}" fill="{col}">'
                f'<animate attributeName="points" from="{front_0}" to="{front_1}" dur="0.75s" begin="{delay:.2f}s" fill="freeze"/>'
                f'</polygon>'
                f'<polygon points="{side_0}" fill="{col_dark}">'
                f'<animate attributeName="points" from="{side_0}" to="{side_1}" dur="0.75s" begin="{delay:.2f}s" fill="freeze"/>'
                f'</polygon>'
                f'<polygon points="{top_0}" fill="{col_top}">'
                f'<animate attributeName="points" from="{top_0}" to="{top_1}" dur="0.75s" begin="{delay:.2f}s" fill="freeze"/>'
                f'</polygon>'
            )
            val_svg = (
                f'<g opacity="0">'
                f'<animate attributeName="opacity" from="0" to="1" dur="0.35s" begin="{delay + 0.45:.2f}s" fill="freeze"/>'
                f'{c.mono(bx + bw / 2 + 4, top_y - 12, fmt_num(val), size=11.5, fill=TEXT, anchor="middle")}'
                f'</g>'
            )

        c.body.append(bar_svg)
        c.body.append(val_svg)
        c.body.append(c.mono(bx + bw / 2 + 2, floor_y + 30, lbl, size=10.5, fill=MUTED, anchor="middle"))

    # Gold 3D rank coin on right
    coin_cx, coin_cy = 526.0, 198.0
    c.body.append(
        f'<g class="coin-3d">'
        f'<circle cx="{coin_cx + 5}" cy="{coin_cy + 4}" r="54" fill="url(#goldRim)"/>'
        f'<circle cx="{coin_cx}" cy="{coin_cy}" r="54" fill="url(#goldFace)" stroke="#FFF4B8" stroke-width="2"/>'
        f'<circle cx="{coin_cx}" cy="{coin_cy}" r="45" fill="none" stroke="#8C5808" stroke-width="1.5" stroke-dasharray="4 3"/>'
        f'{c.text(coin_cx, coin_cy + 14, rank_label, weight=800, size=42, fill="#2A1802", anchor="middle")}'
        f'</g>'
    )
    c.body.append(c.mono(coin_cx, 286, f"RANK · TOP {100 - rank_pct}%", size=10.5, fill=BUTTER, anchor="middle"))
    c.body.append(c.mono(coin_cx, 304, f"{data['contributed_to']} repos contrib", size=10, fill=MUTED, anchor="middle"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 4b: Most Used Languages (Tilted 3D Donut with Extruded Front Walls)
# ---------------------------------------------------------------------------


def build_languages_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(630, 390, fonts, "Most Used Languages")

    c.body.append(c.mono(28, 38, "// LANGUAGES", size=11.5, fill=SAGE))
    c.body.append(c.text(28, 66, "Most Used Languages", weight=800, size=24, fill=TEXT))

    langs = list(data["languages"].items())[:5]
    total_b = sum(v for _, v in langs) or 1
    palette = [TANGERINE, BUTTER, SAGE, BLUSH, "#D9C2A3"]

    cx, cy = 205.0, 220.0
    rx, ry = 128.0, 82.0  # Tilted ellipse
    irx, iry = 66.0, 42.0
    depth = 22.0

    def slice_path(a0: float, a1: float, ox: float = 0.0, oy: float = 0.0) -> str:
        x0, y0 = cx + ox + rx * math.cos(a0), cy + oy + ry * math.sin(a0)
        x1, y1 = cx + ox + rx * math.cos(a1), cy + oy + ry * math.sin(a1)
        ix1, iy1 = cx + ox + irx * math.cos(a1), cy + oy + iry * math.sin(a1)
        ix0, iy0 = cx + ox + irx * math.cos(a0), cy + oy + iry * math.sin(a0)
        large = 1 if (a1 - a0) > math.pi else 0
        return (
            f"M {x0:.2f} {y0:.2f} "
            f"A {rx} {ry} 0 {large} 1 {x1:.2f} {y1:.2f} "
            f"L {ix1:.2f} {iy1:.2f} "
            f"A {irx} {iry} 0 {large} 0 {ix0:.2f} {iy0:.2f} Z"
        )

    def wall_path(a0: float, a1: float, ox: float = 0.0, oy: float = 0.0) -> str:
        # Extruded outer front wall for angles in [0, pi] (front half of tilted donut)
        fa0 = max(0.0, a0)
        fa1 = min(math.pi, a1)
        if fa1 <= fa0:
            return ""
        x0, y0 = cx + ox + rx * math.cos(fa0), cy + oy + ry * math.sin(fa0)
        x1, y1 = cx + ox + rx * math.cos(fa1), cy + oy + ry * math.sin(fa1)
        return (
            f"M {x0:.2f} {y0:.2f} "
            f"A {rx} {ry} 0 0 1 {x1:.2f} {y1:.2f} "
            f"L {x1:.2f} {y1 + depth:.2f} "
            f"A {rx} {ry} 0 0 0 {x0:.2f} {y0 + depth:.2f} Z"
        )

    if not STATIC:
        c.styles.append("""
        @keyframes liftTop {
          0%, 30%  { transform: translateY(0px); }
          50%, 78% { transform: translateY(-12px); }
          95%, 100%{ transform: translateY(0px); }
        }
        .top-slice { animation: liftTop 6s ease-in-out infinite; }
        """)

    ang = -math.pi / 2
    slices_meta = []
    for idx, (name, sz) in enumerate(langs):
        frac = sz / total_b
        sweep = frac * 2 * math.pi
        slices_meta.append((idx, name, frac * 100.0, ang, ang + sweep, palette[idx % len(palette)]))
        ang += sweep

    # Draw walls first (back to front), then top caps
    for idx, name, pct, a0, a1, col in slices_meta:
        wall_col = lerp_color(col, "#000000", 0.42)
        # Split angle intervals modulo 2pi for front-half check [0, pi]
        for shift in (0.0, 2 * math.pi):
            w = wall_path(a0 + shift, a1 + shift)
            if w:
                cls = "top-slice" if (idx == 0 and not STATIC) else ""
                c.body.append(f'<path class="{cls}" d="{w}" fill="{wall_col}"/>')

    for idx, name, pct, a0, a1, col in slices_meta:
        cls = "top-slice" if (idx == 0 and not STATIC) else ""
        if STATIC:
            oy = -8.0 if idx == 0 else 0.0
            c.body.append(
                f'<path d="{slice_path(a0, a1, 0, oy)}" fill="{col}" stroke="{BG}" stroke-width="1.5"/>'
            )
        else:
            delay = 0.12 + idx * 0.10
            c.body.append(
                f'<g class="{cls}">'
                f'<animateTransform attributeName="transform" type="translate" from="0 -18" to="0 0" dur="0.5s" begin="{delay:.2f}s" fill="freeze"/>'
                f'<path d="{slice_path(a0, a1)}" fill="{col}" stroke="{BG}" stroke-width="1.5"/>'
                f'</g>'
            )

    # Center label inside donut
    top_name, _ = langs[0] if langs else ("Code", 1)
    c.body.append(c.mono(cx, cy - 4, "TOP", size=10, fill=MUTED, anchor="middle"))
    c.body.append(c.text(cx, cy + 16, top_name, weight=700, size=16, fill=TEXT, anchor="middle"))

    # Percentage legend on the right
    lx = 382.0
    ly = 136.0
    for idx, name, pct, _, _, col in slices_meta:
        c.body.append(
            f'<rect x="{lx}" y="{ly}" width="220" height="38" rx="10" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1"/>'
            f'<circle cx="{lx + 16}" cy="{ly + 19}" r="5.5" fill="{col}"/>'
            f'{c.text(lx + 30, ly + 24, name, weight=700, size=14, fill=TEXT)}'
            f'{c.mono(lx + 206, ly + 24, f"{pct:.1f}%", size=13, fill=col, anchor="end")}'
        )
        ly += 46.0

    return c.render()


# ---------------------------------------------------------------------------
# Card 5: Streak Card (Total + Current Streak with Flame/Ring + Longest)
# ---------------------------------------------------------------------------


def build_streak_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 235, fonts, "GitHub Contribution Streaks")
    st = data["streaks"]

    if not STATIC:
        c.styles.append("""
        @keyframes flameFlicker {
          0%, 100% { transform: scale(1) rotate(-2deg); }
          50%      { transform: scale(1.08) rotate(2deg); }
        }
        .flame-anim { transform-box: fill-box; transform-origin: bottom center; animation: flameFlicker 1.4s ease-in-out infinite; }
        """)

    # Dividers
    c.body.append(
        f'<line x1="426" y1="32" x2="426" y2="203" stroke="{BORDER}" stroke-width="1"/>'
        f'<line x1="854" y1="32" x2="854" y2="203" stroke="{BORDER}" stroke-width="1"/>'
    )

    # Left: Total Contributions
    c.body.append(c.mono(213, 52, "TOTAL CONTRIBUTIONS", size=12, fill=MUTED, anchor="middle"))
    c.body.append(c.text(213, 126, fmt_num(st["total"]), weight=800, size=56, fill=TEXT, anchor="middle"))
    c.body.append(c.mono(213, 162, "last 12 months", size=12, fill=SAGE, anchor="middle"))
    c.body.append(c.mono(213, 188, st["total_range"], size=11.5, fill=MUTED, anchor="middle"))

    # Center: Current Streak with animated flame + progress ring
    cx, cy = 640.0, 108.0
    r = 52.0
    circ = 2 * math.pi * r
    pct = min(1.0, max(0.08, st["current"] / max(st["longest"], 7)))
    dash_on = circ * pct
    c.body.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{BG_SOFT}" stroke-width="7"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{TANGERINE}" stroke-width="7" '
        f'stroke-linecap="round" stroke-dasharray="{dash_on:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>'
    )
    # Vector flame icon at top of ring (outer translate keeps CSS flameFlicker anchored)
    c.body.append(
        f'<g transform="translate({cx - 12},{cy - 68})">'
        f'<g class="flame-anim">'
        f'<path d="M12 2c1.5 4.2 6.5 6.8 6.5 12.2A6.5 6.5 0 0 1 5.5 14.2C5.5 10.6 8 7.5 9.2 5.8c.2 2.1 1.6 3.2 2.8 3.2-.6-2.4-.5-4.8 0-7z" fill="{TANGERINE}"/>'
        f'<path d="M12 9.5c.8 2.1 3 3.4 3 6a3 3 0 0 1-6 0c0-1.9 1.3-3.4 3-6z" fill="{BUTTER}"/>'
        f'</g></g>'
    )
    c.body.append(c.text(cx, cy + 16, str(st["current"]), weight=800, size=44, fill=TANGERINE, anchor="middle"))
    c.body.append(c.mono(cx, 182, "CURRENT STREAK", size=12, fill=BUTTER, anchor="middle"))
    c.body.append(c.mono(cx, 204, st["current_range"], size=11.5, fill=MUTED, anchor="middle"))

    # Right: Longest Streak
    c.body.append(c.mono(1067, 52, "LONGEST STREAK", size=12, fill=MUTED, anchor="middle"))
    c.body.append(c.text(1067, 126, str(st["longest"]), weight=800, size=56, fill=BUTTER, anchor="middle"))
    c.body.append(c.mono(1067, 162, "days in a row", size=12, fill=SAGE, anchor="middle"))
    c.body.append(c.mono(1067, 188, st["longest_range"], size=11.5, fill=MUTED, anchor="middle"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 6: Contribution Tetris (53x7 grid + gantry crane + sweep + tooltip)
# ---------------------------------------------------------------------------


def build_tetris_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 380, fonts, "Contribution Tetris")

    cal = data["calendar"]
    # Pad/slice to 53x7 columns cleanly by weekday
    cols: list[list[dict[str, Any]]] = [[] for _ in range(53)]
    for idx, day in enumerate(cal[: 53 * 7]):
        col_i = idx // 7
        if col_i < 53:
            cols[col_i].append(day)

    gx0, gy0 = 76.0, 146.0
    cell = 17.5
    gap = 4.0
    step = cell + gap
    grid_w = 53 * step - gap
    grid_h = 7 * step - gap

    c.body.append(c.mono(32, 36, "// CONTRIBUTION TETRIS", size=11.5, fill=TANGERINE))
    c.body.append(c.text(32, 64, f"{fmt_num(data['streaks']['total'])} Contributions This Year", weight=800, size=24, fill=TEXT))

    # Rail above grid
    rail_y = 86.0
    c.body.append(f'<line x1="{gx0 - 10}" y1="{rail_y}" x2="{gx0 + grid_w + 10}" y2="{rail_y}" stroke="{BORDER}" stroke-width="3" stroke-linecap="round"/>')

    # Gantry crane (moves across the 53 columns in sync with block drop 0% -> 55%, parks)
    if not STATIC:
        crane_x_vals = f"{gx0:.1f};{gx0 + grid_w:.1f};{gx0 + grid_w:.1f};{gx0:.1f}"
        c.styles.append("""
        @keyframes pulseToday {
          0%, 100% { stroke-opacity: 1; transform: scale(1); }
          50%      { stroke-opacity: 0.4; transform: scale(1.12); }
        }
        .today-ring { transform-box: fill-box; transform-origin: center; animation: pulseToday 1.8s ease-in-out infinite; }
        """)
        c.body.append(
            f'<g>'
            f'<animateTransform attributeName="transform" type="translate" '
            f'values="0 0;{grid_w:.1f} 0;{grid_w:.1f} 0;0 0" keyTimes="0;0.54;0.82;1" dur="16s" repeatCount="indefinite"/>'
            f'<rect x="{gx0 - 10:.1f}" y="{rail_y - 7:.1f}" width="22" height="14" rx="3" fill="{BUTTER}"/>'
            f'<line x1="{gx0 + 1:.1f}" y1="{rail_y + 7:.1f}" x2="{gx0 + 1:.1f}" y2="{rail_y + 24:.1f}" stroke="{MUTED}" stroke-width="2"/>'
            f'<path d="M {gx0 - 5:.1f} {rail_y + 24:.1f} L {gx0 + 1:.1f} {rail_y + 20:.1f} L {gx0 + 7:.1f} {rail_y + 24:.1f}" fill="none" stroke="{BUTTER}" stroke-width="2"/>'
            f'<rect x="{gx0 - 4:.1f}" y="{rail_y + 24:.1f}" width="10" height="10" rx="2" fill="{TANGERINE}"/>'
            f'</g>'
        )

    # Find busiest day & today
    busiest = max(cal, key=lambda d: d["count"]) if cal else {"date": "", "count": 0}
    busiest_pos = (0, 0)
    today_pos = (len(cal) - 1) // 7, (len(cal) - 1) % 7

    # Light sweep mask across the grid
    c.defs.append(f"""
    <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="gridClip"><rect x="{gx0}" y="{gy0}" width="{grid_w}" height="{grid_h}" rx="4"/></clipPath>
    """)

    # Weekday labels
    for r_i, lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        c.body.append(c.mono(gx0 - 12, gy0 + r_i * step + 13, lbl, size=10.5, fill=MUTED, anchor="end"))

    # Month labels
    last_m = None
    for ci, col in enumerate(cols):
        if not col:
            continue
        m_str = dt.date.fromisoformat(col[0]["date"]).strftime("%b")
        if m_str != last_m:
            c.body.append(c.mono(gx0 + ci * step, gy0 - 10, m_str, size=10.5, fill=MUTED))
            last_m = m_str

    # Grid cells
    cells_svg = []
    for ci, col in enumerate(cols):
        for ri, d in enumerate(col):
            x = gx0 + ci * step
            y = gy0 + ri * step
            col_hex = heat_color(d["level"], d["count"])
            if d["date"] == busiest["date"]:
                busiest_pos = (ci, ri)
            if STATIC:
                cells_svg.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="3.5" fill="{col_hex}"/>'
                )
            else:
                # 16s loop: drop in column by column between 0%..55%, hold till 82%, clear/swell by 94%
                t_drop_start = (ci / 53.0) * 0.52
                t_drop_hit = min(0.56, t_drop_start + 0.04)
                t_bounce = min(0.58, t_drop_hit + 0.015)
                cells_svg.append(
                    f'<g>'
                    f'<animateTransform attributeName="transform" type="translate" '
                    f'values="0 {-60 - ri * 10};0 {-60 - ri * 10};0 4;0 0;0 0;0 0" '
                    f'keyTimes="0;{t_drop_start:.3f};{t_drop_hit:.3f};{t_bounce:.3f};0.84;1" '
                    f'dur="16s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" '
                    f'values="0;0;1;1;1;0;0" '
                    f'keyTimes="0;{t_drop_start:.3f};{t_drop_hit:.3f};0.82;0.88;0.94;1" '
                    f'dur="16s" repeatCount="indefinite"/>'
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="3.5" fill="{col_hex}"/>'
                    f'</g>'
                )

    c.body.append("\n".join(cells_svg))

    # Diagonal light sweep across grid
    if not STATIC:
        c.body.append(
            f'<g clip-path="url(#gridClip)">'
            f'<rect x="{gx0 - 140}" y="{gy0 - 20}" width="120" height="{grid_h + 40}" fill="url(#sweepGrad)">'
            f'<animateTransform attributeName="transform" type="translate" '
            f'values="0 0;0 0;{grid_w + 260:.0f} 0;{grid_w + 260:.0f} 0" '
            f'keyTimes="0;0.58;0.78;1" dur="16s" repeatCount="indefinite"/>'
            f'</rect></g>'
        )

    # Pulse ring on today
    tx = gx0 + today_pos[0] * step
    ty = gy0 + today_pos[1] * step
    c.body.append(
        f'<rect class="today-ring" x="{tx - 2:.1f}" y="{ty - 2:.1f}" width="{cell + 4}" height="{cell + 4}" '
        f'rx="4.5" fill="none" stroke="{BUTTER}" stroke-width="2"/>'
    )

    # Busiest day tooltip (placed above month labels so Jan-Dec stay clear)
    if busiest["count"] > 0:
        bx = gx0 + busiest_pos[0] * step + cell / 2
        tip_txt = f"Peak: {busiest['count']} on {busiest['date']}"
        tw = c.tw(tip_txt, "Fragment Mono", 400, 11) + 20
        tx_box = max(gx0, min(gx0 + grid_w - tw, bx - tw / 2))
        tip_y = 42.0
        c.body.append(
            f'<line x1="{bx:.1f}" y1="{tip_y + 24:.1f}" x2="{bx:.1f}" y2="{gy0 + busiest_pos[1] * step:.1f}" '
            f'stroke="{TANGERINE}" stroke-opacity="0.45" stroke-width="1" stroke-dasharray="3 3"/>'
            f'<rect x="{tx_box:.1f}" y="{tip_y:.1f}" width="{tw:.1f}" height="24" rx="6" '
            f'fill="{BG_ELEVATED}" stroke="{TANGERINE}" stroke-width="1"/>'
            f'{c.mono(tx_box + tw / 2, tip_y + 16, tip_txt, size=11, fill=TEXT, anchor="middle")}'
        )

    # Less-to-More legend
    lx = gx0 + grid_w - 175
    ly = 338.0
    c.body.append(c.mono(lx - 8, ly + 12, "Less", size=10.5, fill=MUTED, anchor="end"))
    for i, col_hex in enumerate(HEAT_SCALE):
        c.body.append(f'<rect x="{lx + i * 20}" y="{ly}" width="15" height="15" rx="3" fill="{col_hex}"/>')
    c.body.append(c.mono(lx + 126, ly + 12, "More", size=10.5, fill=MUTED))

    return c.render()


# ---------------------------------------------------------------------------
# Card 7: Contribution Activity (Last 60 Days 3D Extruded Ribbon)
# ---------------------------------------------------------------------------


def build_activity_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 360, fonts, "Last 60 Days Contribution Activity")

    days60 = data["calendar"][-60:] if len(data["calendar"]) >= 60 else data["calendar"]
    n = len(days60)
    max_c = max((d["count"] for d in days60), default=1) or 1
    peak_idx = max(range(n), key=lambda i: days60[i]["count"]) if n else 0

    c.body.append(c.mono(32, 38, "// CONTRIBUTION ACTIVITY", size=11.5, fill=BUTTER))
    c.body.append(c.text(32, 66, "Last 60 Days — 3D Activity Ribbon", weight=800, size=24, fill=TEXT))
    total60 = sum(d["count"] for d in days60)
    c.body.append(c.mono(1248, 44, f"{total60} contributions in 60 days", size=12, fill=MUTED, anchor="end"))

    # Isometric floor grid + 3D ribbon geometry
    x0, y0 = 64.0, 290.0
    x1, y1 = 1170.0, 260.0
    dx, dy = 48.0, -30.0  # depth offset into the back
    max_h = 158.0

    # Floor grid
    c.body.append(
        f'<polygon points="{x0},{y0} {x1},{y1} {x1 + dx},{y1 + dy} {x0 + dx},{y0 + dy}" '
        f'fill="{BG_SOFT}" stroke="{BORDER}" stroke-width="1"/>'
    )
    for g in range(1, 6):
        t = g / 6.0
        gx = x0 + (x1 - x0) * t
        gy = y0 + (y1 - y0) * t
        c.body.append(f'<line x1="{gx:.1f}" y1="{gy:.1f}" x2="{gx + dx:.1f}" y2="{gy + dy:.1f}" stroke="{BORDER}" stroke-width="0.8"/>')

    c.defs.append(f"""
    <linearGradient id="ribbonFront" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{TANGERINE}" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="{BG_SOFT}" stop-opacity="0.92"/>
    </linearGradient>
    """)

    front_pts: list[tuple[float, float]] = []
    back_pts: list[tuple[float, float]] = []
    base_pts: list[tuple[float, float]] = []
    for i, d in enumerate(days60):
        t = i / max(1, n - 1)
        bx = x0 + (x1 - x0) * t
        by = y0 + (y1 - y0) * t
        h = 6.0 + (d["count"] / max_c) * max_h
        front_pts.append((bx, by - h))
        back_pts.append((bx + dx, by + dy - h))
        base_pts.append((bx, by))

    # Front face polygon
    poly_front = " ".join(f"{x:.1f},{y:.1f}" for x, y in front_pts + list(reversed(base_pts)))
    poly_flat = " ".join(f"{x:.1f},{y:.1f}" for x, y in base_pts + list(reversed(base_pts)))
    ridge_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in front_pts)

    # Roof quads shaded butter -> tangerine by height
    roof_quads = []
    for i in range(n - 1):
        h_norm = ((days60[i]["count"] + days60[i + 1]["count"]) / 2.0) / max_c
        col = lerp_color(BUTTER, TANGERINE, min(1.0, h_norm * 1.15))
        p0 = front_pts[i]
        p1 = front_pts[i + 1]
        p2 = back_pts[i + 1]
        p3 = back_pts[i]
        roof_quads.append(
            f'<polygon points="{p0[0]:.1f},{p0[1]:.1f} {p1[0]:.1f},{p1[1]:.1f} '
            f'{p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}" fill="{col}" stroke="{col}" stroke-width="0.5"/>'
        )

    if STATIC:
        c.body.append(f'<polygon points="{poly_front}" fill="url(#ribbonFront)"/>')
        c.body.append("".join(roof_quads))
        c.body.append(f'<path d="{ridge_d}" fill="none" stroke="{TEXT}" stroke-width="2"/>')
    else:
        c.body.append(
            f'<g>'
            f'<animateTransform attributeName="transform" type="scale" from="1 0.05" to="1 1" dur="1.1s" fill="freeze"/>'
            f'<polygon points="{poly_front}" fill="url(#ribbonFront)"/>'
            f'{"".join(roof_quads)}'
            f'<path d="{ridge_d}" fill="none" stroke="{TEXT}" stroke-width="2"/>'
            f'</g>'
        )
        # Dot riding the ridge via animateMotion
        c.body.append(
            f'<circle r="6" fill="{BUTTER}" stroke="{BG}" stroke-width="2">'
            f'<animateMotion dur="6s" repeatCount="indefinite" path="{ridge_d}"/>'
            f'</circle>'
        )

    # Peak tag
    if n > 0:
        px, py = front_pts[peak_idx]
        pk = days60[peak_idx]
        tag = f"Peak: {pk['count']} ({pk['date']})"
        tw = c.tw(tag, "Fragment Mono", 400, 11) + 18
        tx = max(40.0, min(1240.0 - tw, px - tw / 2))
        ty = max(78.0, py - 38.0)
        c.body.append(
            f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{ty + 24:.1f}" stroke="{TANGERINE}" stroke-width="1" stroke-dasharray="3 3"/>'
            f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="24" rx="6" fill="{BG_ELEVATED}" stroke="{TANGERINE}" stroke-width="1"/>'
            f'{c.mono(tx + tw / 2, ty + 16, tag, size=11, fill=TEXT, anchor="middle")}'
        )

    if days60:
        c.body.append(c.mono(x0, 326, days60[0]["date"], size=11, fill=MUTED))
        c.body.append(c.mono(x1, 326, days60[-1]["date"], size=11, fill=MUTED, anchor="end"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 8: Trophy Cabinet (7 auto-ranked 3D metal trophies on pedestals)
# ---------------------------------------------------------------------------


def build_trophies_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 350, fonts, "GitHub Trophy Cabinet")

    c.body.append(c.mono(32, 38, "// TROPHY CABINET", size=11.5, fill=BUTTER))
    c.body.append(c.text(32, 66, "Milestone Trophies", weight=800, size=24, fill=TEXT))

    # 7 trophy specs: (label, value, (bronze, silver, gold))
    specs = [
        ("Commits", data["commits"], (30, 150, 500)),
        ("Stars", data["total_stars"], (10, 40, 150)),
        ("PRs", data["prs"], (3, 15, 50)),
        ("Repos", data["public_repos"], (5, 15, 35)),
        ("Followers", data["followers"], (3, 20, 80)),
        ("Issues", data["issues"], (3, 15, 50)),
        ("Years", data["years"], (1.0, 2.0, 5.0)),
    ]

    # Turntable cylindrical gradients for Gold, Silver, Bronze
    tiers = {
        "GOLD": ("#FFF3B0", "#FFD45C", "#B87414", "S"),
        "SILVER": ("#FFFFFF", "#CFD6DF", "#6E7785", "A"),
        "BRONZE": ("#FFD8B8", "#D98245", "#7B3F14", "B"),
    }
    for tname, (hi, mid, lo, _) in tiers.items():
        if STATIC:
            anim_x = ""
        else:
            anim_x = '<animate attributeName="x1" values="-100%;100%" dur="4s" repeatCount="indefinite"/><animate attributeName="x2" values="0%;200%" dur="4s" repeatCount="indefinite"/>'
        c.defs.append(
            f'<linearGradient id="metal_{tname}" x1="0%" y1="0%" x2="100%" y2="0%" spreadMethod="reflect">'
            f'<stop offset="0%" stop-color="{lo}"/><stop offset="35%" stop-color="{mid}"/>'
            f'<stop offset="50%" stop-color="{hi}"/><stop offset="65%" stop-color="{mid}"/>'
            f'<stop offset="100%" stop-color="{lo}"/>{anim_x}</linearGradient>'
        )

    c.defs.append(f"""
    <linearGradient id="spotGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{BUTTER}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{BUTTER}" stop-opacity="0"/>
    </linearGradient>
    """)

    if not STATIC:
        c.styles.append("""
        @keyframes trophyFloat { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-6px); } }
        .t-float { animation: trophyFloat 3.4s ease-in-out infinite; }
        """)

    slot_w = 1216.0 / 7.0
    for idx, (lbl, val, (th_b, th_s, th_g)) in enumerate(specs):
        cx = 32.0 + slot_w * (idx + 0.5)
        if val >= th_g:
            tier, next_th = "GOLD", th_g
        elif val >= th_s:
            tier, next_th = "SILVER", th_g
        else:
            tier, next_th = "BRONZE", th_s if val >= th_b else th_b

        _, _, _, grade = tiers[tier]
        prog = min(1.0, val / max(1e-6, next_th))
        delay = idx * 0.22

        # Spotlight cone
        c.body.append(f'<polygon points="{cx - 18},88 {cx + 18},88 {cx + 58},248 {cx - 58},248" fill="url(#spotGrad)"/>')

        # 3D Pedestal
        c.body.append(
            f'<polygon points="{cx - 42},248 {cx + 42},248 {cx + 52},262 {cx - 52},262" fill="{BG_SOFT}" stroke="{BORDER}" stroke-width="1"/>'
            f'<rect x="{cx - 52}" y="262" width="104" height="14" rx="3" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1"/>'
        )

        # Floating 3D metal trophy cup
        cup_style = f' style="animation-delay:{delay:.2f}s"' if not STATIC else ""
        val_str = f"{val:g}" if isinstance(val, float) else fmt_num(val)
        c.body.append(
            f'<g class="t-float"{cup_style}>'
            # Handles
            f'<path d="M {cx - 24} 138 C {cx - 42} 138 {cx - 42} 166 {cx - 20} 166" fill="none" stroke="url(#metal_{tier})" stroke-width="4.5"/>'
            f'<path d="M {cx + 24} 138 C {cx + 42} 138 {cx + 42} 166 {cx + 20} 166" fill="none" stroke="url(#metal_{tier})" stroke-width="4.5"/>'
            # Cup body + 3D hollow rim
            f'<path d="M {cx - 26} 126 L {cx + 26} 126 L {cx + 18} 178 C {cx + 14} 192 {cx - 14} 192 {cx - 18} 178 Z" fill="url(#metal_{tier})"/>'
            f'<ellipse cx="{cx}" cy="126" rx="26" ry="5.5" fill="{tiers[tier][2]}" stroke="{tiers[tier][0]}" stroke-width="1.2"/>'
            # Stem & Base
            f'<rect x="{cx - 5}" y="188" width="10" height="22" fill="url(#metal_{tier})"/>'
            f'<rect x="{cx - 20}" y="210" width="40" height="10" rx="3" fill="url(#metal_{tier})"/>'
            # Engraved rank letter
            f'{c.text(cx, 166, grade, weight=800, size=24, fill="#1E1406", anchor="middle")}'
            f'</g>'
        )

        c.body.append(c.text(cx, 294, lbl, weight=700, size=14, fill=TEXT, anchor="middle"))
        c.body.append(c.mono(cx, 312, f"{val_str} · {tier}", size=10.5, fill=MUTED, anchor="middle"))

        # Progress bar
        pb_w = 104.0
        c.body.append(
            f'<rect x="{cx - pb_w / 2}" y="322" width="{pb_w}" height="5" rx="2.5" fill="{BG_SOFT}"/>'
            f'<rect x="{cx - pb_w / 2}" y="322" width="{pb_w * prog:.1f}" height="5" rx="2.5" fill="{TANGERINE if tier == "GOLD" else SAGE}"/>'
        )

    return c.render()


# ---------------------------------------------------------------------------
# Card 9: GitHub Achievements (Hexagon badges + vector glyphs + tier chips)
# ---------------------------------------------------------------------------


def build_achievements_card(data: dict[str, Any], fonts: FontManager) -> str:
    c = SVGCard(1280, 290, fonts, "GitHub Achievements")

    c.body.append(c.mono(32, 38, "// ACHIEVEMENTS", size=11.5, fill=BLUSH))
    c.body.append(c.text(32, 66, "GitHub Badges", weight=800, size=24, fill=TEXT))
    if data.get("achievements_is_sample"):
        c.body.append(c.mono(1248, 38, "sample badges", size=10.5, fill=MUTED, anchor="end"))

    if not STATIC:
        c.styles.append("""
        @keyframes hexFlip {
          0%, 75%  { transform: scaleX(1); }
          86%      { transform: scaleX(0.12); }
          98%, 100%{ transform: scaleX(1); }
        }
        .hex-spin { transform-box: fill-box; transform-origin: center; animation: hexFlip 7s ease-in-out infinite; }
        """)

    achs = data["achievements"][:6]
    palette = [TANGERINE, BUTTER, SAGE, BLUSH, TANGERINE, SAGE]

    def hex_pts(cx: float, cy: float, r: float) -> str:
        pts = []
        for k in range(6):
            a = math.radians(60 * k - 30)
            pts.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
        return " ".join(pts)

    def glyph(slug: str, cx: float, cy: float, col: str) -> str:
        if "shark" in slug:
            return f'<path d="M {cx - 18} {cy + 10} Q {cx - 4} {cy - 22} {cx + 18} {cy + 10} Q {cx + 2} {cy + 4} {cx - 18} {cy + 10} Z" fill="{col}"/>'
        if "quick" in slug:
            return f'<polygon points="{cx + 2},{cy - 20} {cx - 12},{cy + 2} {cx},{cy + 2} {cx - 4},{cy + 20} {cx + 14},{cy - 2} {cx + 2},{cy - 2}" fill="{col}"/>'
        if "star" in slug:
            return f'<polygon points="{cx},{cy - 20} {cx + 6},{cy - 6} {cx + 20},{cy - 6} {cx + 9},{cy + 4} {cx + 13},{cy + 18} {cx},{cy + 10} {cx - 13},{cy + 18} {cx - 9},{cy + 4} {cx - 20},{cy - 6} {cx - 6},{cy - 6}" fill="{col}"/>'
        # Default rocket/YOLO
        return (
            f'<path d="M {cx} {cy - 20} C {cx + 12} {cy - 8} {cx + 12} {cy + 8} {cx} {cy + 16} '
            f'C {cx - 12} {cy + 8} {cx - 12} {cy - 8} {cx} {cy - 20} Z" fill="{col}"/>'
            f'<circle cx="{cx}" cy="{cy - 4}" r="4" fill="{BG}"/>'
        )

    n = len(achs)
    spacing = min(280.0, 1180.0 / max(1, n))
    start_cx = 640.0 - (spacing * (n - 1)) / 2.0

    for idx, ach in enumerate(achs):
        cx = start_cx + idx * spacing
        cy = 162.0
        col = palette[idx % len(palette)]
        delay = idx * 0.4
        style_attr = f' style="animation-delay:{delay:.2f}s"' if not STATIC else ""

        c.body.append(
            f'<g class="hex-spin"{style_attr}>'
            f'<polygon points="{hex_pts(cx, cy, 56)}" fill="{BG_ELEVATED}" stroke="{col}" stroke-width="2.5"/>'
            f'<polygon points="{hex_pts(cx, cy, 46)}" fill="{BG_SOFT}" stroke="{BORDER}" stroke-width="1"/>'
            f'{glyph(ach["slug"], cx, cy, col)}'
            f'</g>'
        )
        # x2 / x3 tier chip
        tier = ach.get("tier", 1)
        if tier >= 1:
            chip_txt = f"x{tier}"
            c.body.append(
                f'<rect x="{cx + 22}" y="{cy + 26}" width="32" height="22" rx="11" fill="{col}" stroke="{BG}" stroke-width="2"/>'
                f'{c.mono(cx + 38, cy + 41, chip_txt, size=11.5, fill=DARK_INK, anchor="middle")}'
            )
        c.body.append(c.text(cx, 250, ach["name"], weight=700, size=15, fill=TEXT, anchor="middle"))

    return c.render()


# ---------------------------------------------------------------------------
# Card 10: Competitive Programming — LeetCode (4 solid-colour cards)
# ---------------------------------------------------------------------------


def build_leetcode_card(data: dict[str, Any], fonts: FontManager, icons: dict[str, Any]) -> str:
    c = SVGCard(1280, 240, fonts, "LeetCode Problem Solving")
    lc = data["leetcode"]

    c.body.append(c.mono(32, 36, "// COMPETITIVE PROGRAMMING · LEETCODE", size=11.5, fill=TANGERINE))
    if lc.get("is_sample"):
        c.body.append(c.mono(1248, 36, "sample · set LEETCODE_USERNAME to sync", size=10.5, fill=MUTED, anchor="end"))

    c.defs.append("""
    <linearGradient id="cardShine" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    """)

    if not STATIC:
        c.styles.append("""
        @keyframes softFloat { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-4px); } }
        .lc-float { animation: softFloat 4s ease-in-out infinite; }
        """)

    cards = [
        ("TOTAL SOLVED", lc["total"], lc["total_max"], TANGERINE, "All difficulties"),
        ("EASY", lc["easy"], lc["easy_max"], SAGE, "Foundations & arrays"),
        ("MEDIUM", lc["medium"], lc["medium_max"], BUTTER, "Trees, DP & graphs"),
        ("HARD", lc["hard"], lc["hard_max"], BLUSH, "Advanced algorithms"),
    ]

    cw = 290.0
    gap = 18.0
    x0 = 33.0
    y0 = 56.0
    ch = 158.0

    for idx, (lbl, val, mx, bg_col, sub) in enumerate(cards):
        x = x0 + idx * (cw + gap)
        prog = min(1.0, val / max(1, mx))
        clip_id = f"lcClip{idx}"
        c.defs.append(f'<clipPath id="{clip_id}"><rect x="{x}" y="{y0}" width="{cw}" height="{ch}" rx="14"/></clipPath>')

        delay = idx * 0.25
        float_style = f' style="animation-delay:{delay:.2f}s"' if not STATIC else ""
        c.body.append(
            f'<g class="lc-float"{float_style}>'
            f'<rect x="{x}" y="{y0}" width="{cw}" height="{ch}" rx="14" fill="{bg_col}"/>'
            f'<g clip-path="url(#{clip_id})">'
            f'<g opacity="0.14">{icon_group(icons, "leetcode", x + cw - 96, y0 + 26, 120, DARK_INK)}</g>'
            f'</g>'
            f'{c.mono(x + 20, y0 + 30, lbl, size=11.5, fill=DARK_INK)}'
            f'{c.text(x + 20, y0 + 88, str(val), weight=800, size=48, fill=DARK_INK)}'
            f'{c.mono(x + 20, y0 + 112, f"{sub} · /{mx}", size=11.5, fill="#2A2622")}'
            f'<rect x="{x + 20}" y="{y0 + 130}" width="{cw - 40}" height="7" rx="3.5" fill="#0F1012" fill-opacity="0.22"/>'
            f'<rect x="{x + 20}" y="{y0 + 130}" width="{(cw - 40) * prog:.1f}" height="7" rx="3.5" fill="{DARK_INK}"/>'
            f'</g>'
        )

    return c.render()


# ---------------------------------------------------------------------------
# Card 11a-d: Pinned-Repo Solid-Colour Project Cards (630 x 250 each)
# ---------------------------------------------------------------------------


def build_project_card(proj: dict[str, Any], idx: int, fonts: FontManager, icons: dict[str, Any]) -> str:
    c = SVGCard(630, 250, fonts, f"Project: {proj['name']}")
    bg_col = proj["accent"]

    c.defs.append(f'<clipPath id="pClip{idx}"><rect x="1" y="1" width="628" height="248" rx="18"/></clipPath>')

    if not STATIC:
        c.styles.append("""
        @keyframes shineRun {
          0%, 60%  { transform: translateX(-700px); }
          85%, 100%{ transform: translateX(700px); }
        }
        .p-shine { animation: shineRun 7s ease-in-out infinite; }
        """)

    # Solid-colour card surface
    c.body.append(f'<rect x="1" y="1" width="628" height="248" rx="18" fill="{bg_col}"/>')

    # Faded watermark icon + shine sweep
    main_tech = proj["tech"][0]
    c.body.append(
        f'<g clip-path="url(#pClip{idx})">'
        f'<g opacity="0.10">{icon_group(icons, main_tech, 455, 65, 195, DARK_INK)}</g>'
    )
    if not STATIC:
        c.body.append(
            f'<rect class="p-shine" x="-160" y="-40" width="140" height="340" transform="rotate(20 200 125)" '
            f'fill="#FFFFFF" fill-opacity="0.18"/>'
        )
    c.body.append("</g>")

    # Repo name (ellipsize cleanly if too wide for Public chip)
    pub_w = c.tw("Public", "Fragment Mono", 400, 11.5) + 22
    max_title_w = 630 - 56 - pub_w - 16
    title_str = proj["name"]
    while c.tw(title_str, "Bricolage Grotesque", 800, 22) > max_title_w and len(title_str) > 8:
        title_str = title_str[:-2] + "…"
    if title_str != proj["name"] and not title_str.endswith("…"):
        title_str += "…"

    c.body.append(c.text(28, 48, title_str, weight=800, size=22, fill=DARK_INK))
    c.body.append(
        f'<rect x="{602 - pub_w:.1f}" y="28" width="{pub_w:.1f}" height="26" rx="13" '
        f'fill="#0F1012" fill-opacity="0.14" stroke="#0F1012" stroke-opacity="0.3" stroke-width="1"/>'
        f'{c.mono(602 - pub_w / 2, 45, "Public", size=11.5, fill=DARK_INK, anchor="middle")}'
    )

    # Two-line wrapped description measured via hmtx
    lines = c.fonts.wrap_lines(proj["description"], "Bricolage Grotesque", 500, 15.5, 574.0, max_lines=2)
    for li, line in enumerate(lines):
        c.body.append(c.text(28, 96 + li * 26, line, weight=500, size=15.5, fill="#1E1B18"))

    # Language pill + tech-logo chips at bottom
    lang_txt = proj["language"]
    lw = c.tw(lang_txt, "Fragment Mono", 400, 12) + 34
    by = 186.0
    c.body.append(
        f'<rect x="28" y="{by}" width="{lw:.1f}" height="34" rx="17" fill="{DARK_INK}"/>'
        f'<circle cx="44" cy="{by + 17}" r="5" fill="{bg_col}"/>'
        f'{c.mono(56, by + 21.5, lang_txt, size=12, fill=TEXT)}'
    )

    cx_chip = 28 + lw + 12
    for slug in proj["tech"]:
        ic = icons.get(slug, icons["github"])
        title = ic["title"]
        cw = c.tw(title, "Fragment Mono", 400, 11.5) + 36
        if cx_chip + cw > 602:
            break
        c.body.append(
            f'<rect x="{cx_chip:.1f}" y="{by}" width="{cw:.1f}" height="34" rx="17" '
            f'fill="#0F1012" fill-opacity="0.12" stroke="#0F1012" stroke-opacity="0.22" stroke-width="1"/>'
            f'{icon_group(icons, slug, cx_chip + 10, by + 9, 16, DARK_INK)}'
            f'{c.mono(cx_chip + 31, by + 21.5, title, size=11.5, fill=DARK_INK)}'
        )
        cx_chip += cw + 8

    return c.render()


# ---------------------------------------------------------------------------
# Card 12a-e: Link Buttons (240 x 76 each) & Card 13: Monospace Footer
# ---------------------------------------------------------------------------


def build_button_card(btn: dict[str, Any], fonts: FontManager, icons: dict[str, Any]) -> str:
    c = SVGCard(240, 78, fonts, f"Link: {btn['label']}")
    acc = btn["accent"]

    if not STATIC:
        c.styles.append("""
        @keyframes glowBar { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }
        .u-glow { animation: glowBar 2.8s ease-in-out infinite; }
        """)

    c.body.append(
        f'<rect x="12" y="12" width="44" height="44" rx="11" fill="{BG_ELEVATED}" stroke="{BORDER}" stroke-width="1"/>'
        f'{icon_group(icons, btn["icon"], 22, 22, 24, acc)}'
        f'{c.text(68, 33, btn["label"], weight=700, size=16.5, fill=TEXT)}'
        f'{c.mono(68, 51, btn["sub"], size=11, fill=MUTED)}'
        f'<rect class="u-glow" x="18" y="69" width="204" height="3.5" rx="1.75" fill="{acc}"/>'
    )
    return c.render()


def build_footer_card(fonts: FontManager) -> str:
    c = SVGCard(1280, 108, fonts, "Footer")
    msg = "Thanks for stopping by — let's build something that scales."
    mw = c.tw(msg, "Fragment Mono", 400, 16.5)
    tx = 640.0 - mw / 2.0

    if not STATIC:
        c.styles.append(f"""
        @keyframes typeReveal {{
          0%   {{ width: 0px; }}
          55%  {{ width: {mw + 6:.1f}px; }}
          92%  {{ width: {mw + 6:.1f}px; }}
          100% {{ width: 0px; }}
        }}
        @keyframes curMove {{
          0%   {{ transform: translateX(0px); }}
          55%  {{ transform: translateX({mw + 4:.1f}px); }}
          92%  {{ transform: translateX({mw + 4:.1f}px); }}
          100% {{ transform: translateX(0px); }}
        }}
        @keyframes blinkF {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
        .ft-clip {{ animation: typeReveal 9s steps({len(msg)}) infinite; }}
        .ft-cur  {{ animation: curMove 9s steps({len(msg)}) infinite, blinkF 0.9s steps(1) infinite; }}
        """)
        c.defs.append(f'<clipPath id="ftClip"><rect class="ft-clip" x="{tx:.1f}" y="28" width="{mw + 6:.1f}" height="48"/></clipPath>')

    c.body.append(c.mono(640, 30, "// END OF FILE", size=10.5, fill=MUTED, anchor="middle"))
    if STATIC:
        c.body.append(c.mono(tx, 64, msg, size=16.5, fill=TEXT))
        c.body.append(f'<rect x="{tx + mw + 6:.1f}" y="48" width="10" height="19" rx="1.5" fill="{TANGERINE}"/>')
    else:
        c.body.append(f'<g clip-path="url(#ftClip)">{c.mono(tx, 64, msg, size=16.5, fill=TEXT)}</g>')
        c.body.append(f'<rect class="ft-cur" x="{tx:.1f}" y="48" width="10" height="19" rx="1.5" fill="{TANGERINE}"/>')

    return c.render()


# ---------------------------------------------------------------------------
# Main Render Pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    fonts = FontManager()
    icons = json.loads(ICONS_PATH.read_text(encoding="utf-8"))
    data = load_data()

    outputs: dict[str, str] = {
        "01-header.svg": build_header_card(data, fonts, icons),
        "02-about.svg": build_about_card(data, fonts),
        "03-tech-stack.svg": build_tech_stack_card(fonts, icons),
        "04a-github-stats.svg": build_stats_card(data, fonts),
        "04b-languages.svg": build_languages_card(data, fonts),
        "05-streak.svg": build_streak_card(data, fonts),
        "06-tetris.svg": build_tetris_card(data, fonts),
        "07-activity.svg": build_activity_card(data, fonts),
        "08-trophies.svg": build_trophies_card(data, fonts),
        "09-achievements.svg": build_achievements_card(data, fonts),
        "10-leetcode.svg": build_leetcode_card(data, fonts, icons),
        "13-footer.svg": build_footer_card(fonts),
    }

    for idx, proj in enumerate(PROFILE["projects"]):
        outputs[f"11{chr(97 + idx)}-project-{idx + 1}.svg"] = build_project_card(proj, idx, fonts, icons)

    for btn in PROFILE["buttons"]:
        outputs[btn["file"]] = build_button_card(btn, fonts, icons)

    for fname, svg_text in sorted(outputs.items()):
        out_path = CARDS_DIR / fname
        out_path.write_text(svg_text, encoding="utf-8")
        print(f"Rendered {fname} ({len(svg_text):,} bytes)")

    print(f"Done: {len(outputs)} cards written to {CARDS_DIR} (STATIC={STATIC}, sample={data['is_sample']})")


if __name__ == "__main__":
    main()
