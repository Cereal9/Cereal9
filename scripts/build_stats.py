#!/usr/bin/env python3
"""Render profile stat cards as SVG in the palette defined by assets/STYLE.md.

Queries the GitHub GraphQL API and writes these files:
  assets/stats-dark.svg   assets/stats-light.svg
  assets/langs-dark.svg   assets/langs-light.svg
  assets/scope-dark.svg   assets/scope-light.svg   contributions as a scope trace
  assets/logic-dark.svg   assets/logic-light.svg   UART capture spelling MESSAGE
  assets/focus-dark.svg   assets/focus-light.svg   the FOCUS rows
  assets/banner-*.svg     the header; NAME decodes in step with the UART strip
  assets/channels-*.svg   languages and focus side by side, used by the README
  assets/project-N-*.svg  one tile per pinned (or recent) repo
  assets/link-*.svg       one chip per entry in LINKS

It also rewrites the README blocks between <!-- links:start/end --> and
<!-- projects:start/end --> so repo links follow the data. Previews (OUT_DIR set)
leave the README alone.

Set OUT_DIR to write somewhere other than assets/ (handy for previews).

Run locally with:  GH_TOKEN=$(gh auth token) python3 scripts/build_stats.py
The stats workflow runs the same command on a schedule.

Token scope decides what the cards show. The default GITHUB_TOKEN in Actions can
only see public repositories, which hides any work living in private ones. Add a
classic PAT with repo and read:user scope as the PROFILE_TOKEN secret to count
private work too.
"""

import datetime
import html
import json
import re
import textwrap
import math
import os
import sys
import urllib.request
from collections import Counter

USER = os.environ.get("GH_USER", "Cereal9")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
OUT = os.environ.get("OUT_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

# Project tiles: how many to show (keep it even, they sit two to a row).
MAX_PROJECTS = 4

# Link chips under the banner: (file id, label, handle, url). Each chip is its own
# image so each one can carry its own link. Add rows to add chips, for example:
#   ("email", "Email", "you@example.com", "mailto:you@example.com"),
#   ("linkedin", "LinkedIn", "in/cesarreal1", "https://linkedin.com/in/cesarreal1"),
#   ("resume", "Resume", "PDF, one page", "https://example.com/resume.pdf"),
# Empty for now: LinkedIn alone repeats the link in the profile sidebar, so chips
# come back once there are two or three that say something new.
LINKS = []

README = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "README.md")
RAW = "https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/"

# What the logic-analyzer card's UART line transmits, one 8N1 frame per character.
# The banner's name lights up letter by letter as these bytes arrive, so keep
# NAME somewhere inside MESSAGE (any case) for the two to line up.
NAME = "CESAR REAL"
MESSAGE = NAME
BAUD = 115200

# Shared clock for the strip and the banner. Both images start their animations
# when they load, which on a profile page is the same moment, so matching loop
# length and reveal fraction keeps the banner letters in step with the cursor.
LOOP_S = 9          # one full capture, seconds
REVEAL = 0.62       # fraction of the loop the cursor spends sweeping
LEAD_BITS, GAP_BITS = 3, 1   # idle bits before the first frame and between frames

MONO = ("ui-monospace, 'SF Mono', 'JetBrains Mono', Menlo, Consolas, "
        "'DejaVu Sans Mono', monospace")

SANS = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', Ubuntu, "
        "Helvetica, Arial, sans-serif")

THEMES = {
    "dark": {
        "bg": "#0D1117", "border": "#21262D", "title": "#00B4D8",
        "text": "#C9D1D9", "muted": "#8B949E", "track": "#161B22",
        "ramp": ["#00B4D8", "#48CAE4", "#0077B6", "#90E0EF", "#023E8A"],
        "screen": "#0A0E13", "grid": "#1B2530", "axis": "#2B3A4A",
        "trace": "#48CAE4", "beam": "#E0F7FC", "glow": 0.75,
        "hot": "#FFB020",
    },
    "light": {
        "bg": "#FFFFFF", "border": "#D0D7DE", "title": "#0077B6",
        "text": "#1F2328", "muted": "#57606A", "track": "#F6F8FA",
        "ramp": ["#0077B6", "#00B4D8", "#023E8A", "#48CAE4", "#0096C7"],
        "screen": "#F6F8FA", "grid": "#E3E8EE", "axis": "#C5CED8",
        "trace": "#0077B6", "beam": "#023E8A", "glow": 0.25,
        "hot": "#B45309",
    },
}

QUERY = """
fragment card on Repository {
  name description url stargazerCount pushedAt primaryLanguage { name }
}
query($login:String!) {
  user(login:$login) {
    followers { totalCount }
    repositories(ownerAffiliations:OWNER, first:100, isFork:false) {
      totalCount
      nodes {
        stargazerCount
        languages(first:10, orderBy:{field:SIZE, direction:DESC}) {
          edges { size node { name } }
        }
      }
    }
    pullRequests { totalCount }
    pinnedItems(first:6, types:REPOSITORY) {
      nodes { ... on Repository { ...card } }
    }
    recent: repositories(ownerAffiliations:OWNER, first:10, isFork:false,
                         privacy:PUBLIC, orderBy:{field:PUSHED_AT, direction:DESC}) {
      nodes { ...card }
    }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
  }
}
"""


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{USER}-profile-stats",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        sys.exit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def pick_projects(user):
    """Pinned repositories first, in pinned order; if fewer than MAX_PROJECTS are
    pinned, fill with the most recently pushed public repos. The profile repo
    itself never shows."""
    seen, out = {USER.lower()}, []
    for node in user["pinnedItems"]["nodes"] + user["recent"]["nodes"]:
        if node and node["name"].lower() not in seen:
            seen.add(node["name"].lower())
            out.append(node)
    return out[:MAX_PROJECTS]


def summarize(user):
    repos = user["repositories"]
    langs = Counter()
    stars = 0
    for node in repos["nodes"]:
        stars += node["stargazerCount"]
        for edge in node["languages"]["edges"]:
            langs[edge["node"]["name"]] += edge["size"]
    contrib = user["contributionsCollection"]
    weeks = contrib["contributionCalendar"]["weeks"]
    days = [d["contributionCount"] for w in weeks for d in w["contributionDays"]]
    return {
        "contributions": contrib["contributionCalendar"]["totalContributions"],
        "commits": contrib["totalCommitContributions"],
        "repos": repos["totalCount"],
        "stars": stars,
        "prs": user["pullRequests"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "langs": langs,
        "weekly": [sum(d["contributionCount"] for d in w["contributionDays"])
                   for w in weeks][-52:],
        "last7": sum(days[-7:]),
        "projects": pick_projects(user),
    }


def human(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "m"
    if n >= 1_000:
        return f"{n / 1_000:.1f}".rstrip("0").rstrip(".") + "k"
    return str(n)


# The small cards sit two to a row under the scope, so each is just under half
# its width. Every card shares the banner's radius and the scope's header style:
# an accent channel chip, then the title in uppercase monospace.
CARD_W, CARD_H, PAD = 490, 170, 28

# Hand-maintained rows for the Current Focus card: (area, detail).
FOCUS = [
    ("Firmware", "bare-metal STM32, register level"),
    ("Protocols", "I2C, SPI, USART from scratch"),
    ("FPGA", "VHDL, Cyclone V, embedded Linux"),
    ("Systems", "multithreaded C, thread pools"),
]


def shell(theme, chip, title, width=CARD_W, height=CARD_H, chrome=True):
    t = THEMES[theme]
    frame = (f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" '
             f'rx="14" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>\n'
             if chrome else "")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{title.title()}">\n'
        + frame +
        f'  <g font-family="{MONO}" font-size="13">\n'
        f'    <rect x="{PAD}" y="22" width="40" height="22" rx="4" fill="{t["trace"]}"/>\n'
        f'    <text x="{PAD + 20}" y="37.5" text-anchor="middle" font-weight="700" '
        f'fill="{t["bg"]}">{chip}</text>\n'
        f'    <text x="{PAD + 54}" y="38" font-size="15" font-weight="600" '
        f'letter-spacing="1" fill="{t["text"]}">{title}</text>\n'
    )


def stats_card(theme, s):
    t = THEMES[theme]
    cells = [
        ("Contributions", s["contributions"]), ("Commits", s["commits"]),
        ("Repositories", s["repos"]), ("Stars", s["stars"]),
        ("Pull Requests", s["prs"]), ("Followers", s["followers"]),
    ]
    svg = shell(theme, "GH", "GITHUB STATS", height=190)
    col = (CARD_W - 2 * PAD) / 2
    for i, (label, value) in enumerate(cells):
        x = PAD + (i % 2) * col
        y = 80 + (i // 2) * 36
        svg += (
            f'    <text x="{x:.0f}" y="{y}" font-size="18" font-weight="700" '
            f'fill="{t["text"]}">{human(value)}</text>\n'
            f'    <text x="{x:.0f}" y="{y + 15}" font-size="10.5" letter-spacing="0.6" '
            f'fill="{t["muted"]}">{label.upper()}</text>\n'
        )
    return svg + "  </g>\n</svg>\n"


def langs_card(theme, s, chrome=True):
    t = THEMES[theme]
    total = sum(s["langs"].values()) or 1
    top = s["langs"].most_common(5)
    shown = sum(v for _, v in top)
    rows = [(name, size / total * 100) for name, size in top]
    if total - shown > 0:
        rows.append(("Other", (total - shown) / total * 100))

    bar_w = CARD_W - 2 * PAD
    col = bar_w / 2
    svg = shell(theme, "CH2", "TOP LANGUAGES", chrome=chrome)
    svg += (f'    <clipPath id="bar-{theme}"><rect x="{PAD}" y="62" width="{bar_w}" '
            f'height="8" rx="4"/></clipPath>\n')
    svg += (f'    <rect x="{PAD}" y="62" width="{bar_w}" height="8" rx="4" '
            f'fill="{t["track"]}"/>\n    <g clip-path="url(#bar-{theme})">\n')

    offset = float(PAD)
    for i, (_, pct) in enumerate(rows):
        seg = bar_w * pct / 100
        color = t["ramp"][i] if i < len(t["ramp"]) else t["muted"]
        svg += (f'      <rect x="{offset:.1f}" y="62" width="{seg:.1f}" '
                f'height="8" fill="{color}"/>\n')
        offset += seg
    svg += "    </g>\n"

    for i, (name, pct) in enumerate(rows):
        x = PAD + (i % 2) * col
        y = 101 + (i // 2) * 24
        color = t["ramp"][i] if i < len(t["ramp"]) else t["muted"]
        label = name if len(name) <= 12 else name[:12]
        svg += (
            f'    <rect x="{x:.0f}" y="{y - 9}" width="9" height="9" rx="2" fill="{color}"/>\n'
            f'    <text x="{x + 17:.0f}" y="{y}" font-weight="600" '
            f'fill="{t["text"]}">{label}</text>\n'
            f'    <text x="{x + col - 24:.0f}" y="{y}" text-anchor="end" '
            f'fill="{t["muted"]}">{pct:.1f}%</text>\n'
        )
    return svg + "  </g>\n</svg>\n"


def focus_card(theme, chrome=True):
    t = THEMES[theme]
    svg = shell(theme, "CH3", "CURRENT FOCUS", chrome=chrome)
    for i, (area, detail) in enumerate(FOCUS):
        y = 77 + i * 24
        svg += (
            f'    <rect x="{PAD}" y="{y - 9}" width="9" height="9" rx="2" '
            f'fill="{t["trace"]}" opacity="{1 - i * 0.2:.1f}"/>\n'
            f'    <text x="{PAD + 17}" y="{y}" font-weight="600" '
            f'fill="{t["text"]}">{html.escape(area)}</text>\n'
            f'    <text x="{PAD + 112}" y="{y}" font-size="12.5" '
            f'fill="{t["muted"]}">{html.escape(detail)}</text>\n'
        )
    return svg + "  </g>\n</svg>\n"


def channels_card(theme, s):
    """Languages and focus side by side in one frame, so the row lines up exactly
    with the full-width scope above it. Each half is the chrome-less small card,
    nested as its own <svg>."""
    t = THEMES[theme]
    W = 2 * CARD_W + 20
    half = W / 2
    left = langs_card(theme, s, chrome=False).replace("<svg ", '<svg x="10" ', 1)
    right = focus_card(theme, chrome=False).replace("<svg ", f'<svg x="{half + 10:.0f}" ', 1)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{CARD_H}" '
        f'viewBox="0 0 {W} {CARD_H}" role="img" aria-label="Top languages and current focus">\n'
        f'  <rect x="0.75" y="0.75" width="{W - 1.5}" height="{CARD_H - 1.5}" rx="14" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>\n'
        f'  <line x1="{half}" y1="24" x2="{half}" y2="{CARD_H - 24}" stroke="{t["border"]}"/>\n'
        + left + right + "</svg>\n"
    )


def nice_div(peak, divisions):
    """Smallest 1-2-5 step that fits peak within the given number of divisions."""
    if peak <= 0:
        return 1
    raw = peak / divisions
    mag = 10 ** math.floor(math.log10(raw))
    for step in (1, 2, 5, 10):
        if step * mag >= raw:
            return max(1, int(step * mag))
    return int(10 * mag)


def monotone_path(pts):
    """Smooth path through pts that never overshoots (Fritsch-Carlson), so the
    trace can't dip below zero between two quiet weeks."""
    n = len(pts)
    if n < 2:
        return f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    xs, ys = zip(*pts)
    d = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(n - 1)]
    m = [d[0]] + [0.0 if d[k - 1] * d[k] <= 0 else (d[k - 1] + d[k]) / 2
                  for k in range(1, n - 1)] + [d[-1]]
    for k in range(n - 1):
        if d[k] == 0:
            m[k] = m[k + 1] = 0.0
            continue
        a, b = m[k] / d[k], m[k + 1] / d[k]
        if a * a + b * b > 9:
            t = 3 / math.hypot(a, b)
            m[k], m[k + 1] = t * a * d[k], t * b * d[k]
    out = [f"M{xs[0]:.1f} {ys[0]:.1f}"]
    for k in range(n - 1):
        h = (xs[k + 1] - xs[k]) / 3
        out.append(f"C{xs[k] + h:.1f} {ys[k] + m[k] * h:.1f} "
                   f"{xs[k + 1] - h:.1f} {ys[k + 1] - m[k + 1] * h:.1f} "
                   f"{xs[k + 1]:.1f} {ys[k + 1]:.1f}")
    return " ".join(out)


def scope_card(theme, s):
    """A year of weekly contributions drawn as an oscilloscope capture."""
    t = THEMES[theme]
    W, H = 1000, 300
    sx, sy, sw, sh = 40, 62, 920, 192        # screen
    hdiv, vdiv = 13, 6                       # 13 x 4 weeks = 52 weeks
    weekly = s["weekly"] or [0]
    peak = max(weekly)
    per_div = nice_div(peak, vdiv - 1)
    full = per_div * vdiv
    base = sy + sh
    n = len(weekly)
    pts = [(sx + i * sw / max(n - 1, 1), base - v / full * sh)
           for i, v in enumerate(weekly)]
    trace = monotone_path(pts)
    area = f"{trace} L{pts[-1][0]:.1f} {base} L{pts[0][0]:.1f} {base} Z"
    total = sum(weekly)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="Oscilloscope trace of {total} contributions over the last 52 weeks">',
        "<style>",
        "  .tr{stroke-dasharray:1000;stroke-dashoffset:1000;"
        "animation:draw 7s linear infinite}",
        "  .fill{opacity:0;animation:fill 7s linear infinite}",
        "  .run{animation:blink 1.4s steps(2,start) infinite}",
        "  @keyframes draw{0%{stroke-dashoffset:1000;opacity:1}"
        "60%{stroke-dashoffset:0;opacity:1}92%{stroke-dashoffset:0;opacity:1}"
        "100%{stroke-dashoffset:0;opacity:0}}",
        "  @keyframes fill{0%,55%{opacity:0}65%,92%{opacity:1}100%{opacity:0}}",
        "  @keyframes blink{to{visibility:hidden}}",
        "  @media (prefers-reduced-motion:reduce){.tr,.fill,.run{animation:none;"
        "stroke-dashoffset:0;opacity:1}.beam{display:none}}",
        "</style>",
        "<defs>",
        f'  <filter id="glow-{theme}" x="-5%" y="-30%" width="110%" height="160%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
        f'  <linearGradient id="under-{theme}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{t["trace"]}" stop-opacity="0.22"/>'
        f'<stop offset="100%" stop-color="{t["trace"]}" stop-opacity="0"/></linearGradient>',
        f'  <clipPath id="screen-{theme}"><rect x="{sx}" y="{sy}" width="{sw}" '
        f'height="{sh}"/></clipPath>',
        "</defs>",
        f'<rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="14" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<g font-family="{MONO}" font-size="13">',
        # header: channel chip, title, run indicator
        f'  <rect x="{sx}" y="22" width="40" height="22" rx="4" fill="{t["trace"]}"/>',
        f'  <text x="{sx + 20}" y="37.5" text-anchor="middle" font-weight="700" '
        f'fill="{t["bg"]}">CH1</text>',
        f'  <text x="{sx + 54}" y="38" font-size="15" font-weight="600" '
        f'letter-spacing="1" fill="{t["text"]}">CONTRIBUTIONS / WEEK</text>',
        f'  <circle class="run" cx="{sx + sw - 128}" cy="33" r="5" fill="{t["hot"]}"/>',
        f'  <text x="{sx + sw - 116}" y="38" font-weight="700" fill="{t["hot"]}">RUN</text>',
        f'  <text x="{sx + sw}" y="38" text-anchor="end" fill="{t["muted"]}">52 WEEKS</text>',
        # screen and graticule
        f'  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="{t["screen"]}" '
        f'stroke="{t["axis"]}"/>',
    ]
    for i in range(1, hdiv):
        x = sx + i * sw / hdiv
        svg.append(f'  <line x1="{x:.1f}" y1="{sy}" x2="{x:.1f}" y2="{base}" '
                   f'stroke="{t["grid"]}" stroke-dasharray="2 4"/>')
    for j in range(1, vdiv):
        y = sy + j * sh / vdiv
        svg.append(f'  <line x1="{sx}" y1="{y:.1f}" x2="{sx + sw}" y2="{y:.1f}" '
                   f'stroke="{t["grid"]}" stroke-dasharray="2 4"/>')
    cx, cy = sx + sw / 2, sy + sh / 2
    for k in range(1, hdiv * 5):
        x = sx + k * sw / (hdiv * 5)
        svg.append(f'  <line x1="{x:.1f}" y1="{cy - 3}" x2="{x:.1f}" y2="{cy + 3}" '
                   f'stroke="{t["axis"]}"/>')
    for k in range(1, vdiv * 5):
        y = sy + k * sh / (vdiv * 5)
        svg.append(f'  <line x1="{cx - 3}" y1="{y:.1f}" x2="{cx + 3}" y2="{y:.1f}" '
                   f'stroke="{t["axis"]}"/>')
    # ground marker for CH1, on the zero line
    svg.append(f'  <path d="M{sx - 14} {base - 6} L{sx - 4} {base} L{sx - 14} {base + 6} Z" '
               f'fill="{t["trace"]}"/>')
    # the capture itself
    svg += [
        f'  <g clip-path="url(#screen-{theme})" fill="none" stroke-linecap="round" '
        f'stroke-linejoin="round">',
        f'    <path class="fill" d="{area}" fill="url(#under-{theme})" stroke="none"/>',
        f'    <path class="tr" d="{trace}" pathLength="1000" stroke="{t["trace"]}" '
        f'stroke-width="6" opacity="{t["glow"]}" filter="url(#glow-{theme})"/>',
        f'    <path class="tr" id="trace-{theme}" d="{trace}" pathLength="1000" '
        f'stroke="{t["trace"]}" stroke-width="2"/>',
        f'    <circle class="beam" r="4.5" fill="{t["hot"]}">',
        '      <animateMotion dur="7s" repeatCount="indefinite" calcMode="linear" '
        'keyPoints="0;1;1" keyTimes="0;0.6;1">',
        f'        <mpath href="#trace-{theme}"/>',
        "      </animateMotion>",
        '      <animate attributeName="opacity" dur="7s" repeatCount="indefinite" '
        'values="1;1;0;0" keyTimes="0;0.6;0.64;1"/>',
        "    </circle>",
        "  </g>",
    ]
    # amber measurement cursor at the busiest week, shown once the trace lands
    if peak > 0:
        pi = weekly.index(peak)
        px, py = pts[pi]
        svg += [
            '  <g class="fill">',
            f'    <line x1="{sx}" y1="{py:.1f}" x2="{sx + sw}" y2="{py:.1f}" '
            f'stroke="{t["hot"]}" stroke-dasharray="5 4" opacity="0.7"/>',
            f'    <path d="M{px:.1f} {py - 7:.1f} l6 7 l-6 7 l-6 -7 Z" fill="{t["hot"]}"/>',
            f'    <rect x="{sx + sw - 92}" y="{py - 22:.1f}" width="88" height="18" rx="4" '
            f'fill="{t["hot"]}"/>',
            f'    <text x="{sx + sw - 48}" y="{py - 9:.1f}" text-anchor="middle" '
            f'font-size="11.5" font-weight="700" fill="{t["bg"]}">PEAK {peak}</text>',
            "  </g>",
        ]
    # measurement bar, like the readouts along the bottom of a real scope
    avg = total / n
    readouts = [
        ("CH1", f"{per_div}/div"), ("H", "4 wk/div"), ("TOTAL", human(total)),
        ("PEAK", f"{peak}/wk"), ("AVG", f"{avg:.1f}/wk"), ("LAST 7D", str(s["last7"])),
    ]
    step = sw / len(readouts)
    for i, (label, value) in enumerate(readouts):
        x = sx + i * step
        svg.append(f'  <text x="{x:.1f}" y="{base + 30}"><tspan fill="{t["muted"]}">'
                   f'{label}</tspan><tspan dx="8" font-weight="700" '
                   f'fill="{t["hot"] if label == "PEAK" else t["text"]}">'
                   f'{html.escape(value)}</tspan></text>')
    svg += ["</g>", "</svg>", ""]
    return "\n".join(svg)


def uart_bits(byte):
    """8N1 frame: start bit low, eight data bits LSB first, stop bit high."""
    return [0] + [(byte >> i) & 1 for i in range(8)] + [1]


def logic_card(theme):
    """A logic-analyzer capture of a UART line transmitting MESSAGE, with the
    decoder's annotations drawn above each frame. No card chrome: it sits on the
    page background as a strip under the banner, so the two read as one header."""
    t = THEMES[theme]
    W, H = 1000, 118
    x0, x1 = 132, 976                        # waveform area
    hi, lo = 42, 68                          # signal levels
    data = MESSAGE.encode("ascii")
    lead, gap = LEAD_BITS, GAP_BITS
    nbits = lead + len(data) * (10 + gap)
    bw = (x1 - x0) / nbits
    bit_us = 1e6 / BAUD

    levels, frames = [1] * lead, []
    for byte in data:
        frames.append((len(levels), byte))
        levels += uart_bits(byte) + [1] * gap

    y = hi if levels[0] else lo
    wave = [f"M{x0} {y}"]
    for i, v in enumerate(levels):
        ny = hi if v else lo
        if ny != y:
            wave.append(f"V{ny}")
            y = ny
        wave.append(f"H{x0 + (i + 1) * bw:.2f}")
    wave = "".join(wave)

    span = x1 - x0
    mid = (hi + lo) / 2
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="Logic analyzer capture of a UART line sending: {html.escape(MESSAGE)}">',
        "<style>",
        f"  .rv{{transform-origin:{x0}px 0;animation:rv {LOOP_S}s linear infinite}}",
        f"  .cur{{animation:cur {LOOP_S}s linear infinite}}",
        f"  @keyframes rv{{0%{{transform:scaleX(0)}}{REVEAL * 100:g}%,100%{{transform:scaleX(1)}}}}",
        f"  @keyframes cur{{0%{{transform:translateX(0);opacity:1}}"
        f"{REVEAL * 100:g}%{{transform:translateX({span}px);opacity:1}}"
        f"{REVEAL * 100 + 4:g}%,100%{{transform:translateX({span}px);opacity:0}}}}",
        "  @media (prefers-reduced-motion:reduce){.rv{animation:none}"
        ".cur{display:none}}",
        "</style>",
        "<defs>",
        f'  <clipPath id="reveal-{theme}"><rect class="rv" x="{x0 - 2}" y="0" '
        f'width="{span + 4}" height="{lo + 20}"/></clipPath>',
        "</defs>",
        f'<g font-family="{MONO}" font-size="13">',
        # channel label
        f'  <rect x="24" y="{mid - 11}" width="34" height="22" rx="4" fill="{t["trace"]}"/>',
        f'  <text x="41" y="{mid + 4.5}" text-anchor="middle" font-weight="700" '
        f'fill="{t["bg"]}">D0</text>',
        f'  <text x="66" y="{mid + 4.5}" font-weight="600" fill="{t["text"]}">UART</text>',
        f'  <text x="24" y="{mid + 30}" font-size="10" fill="{t["muted"]}">'
        f'{BAUD} 8N1</text>',
        f'  <g clip-path="url(#reveal-{theme})">',
    ]
    for start, byte in frames:
        bx = x0 + (start + 1) * bw            # first data bit
        ch = chr(byte)
        label = "&#183;" if ch == " " else html.escape(ch)
        svg += [
            f'    <rect x="{bx + 1:.1f}" y="8" width="{8 * bw - 2:.1f}" height="22" '
            f'rx="6" fill="{t["hot"]}" fill-opacity="0.14" stroke="{t["hot"]}" '
            f'stroke-opacity="0.6"/>',
            f'    <text x="{bx + 4 * bw:.1f}" y="23.5" text-anchor="middle" font-size="13.5" '
            f'font-weight="700" fill="{t["hot"]}">{label}</text>',
            f'    <text x="{bx + 4 * bw:.1f}" y="{lo + 16}" text-anchor="middle" '
            f'font-size="9.5" fill="{t["muted"]}">0x{byte:02X}</text>',
        ]
    svg += [
        f'    <path d="{wave}" fill="none" stroke="{t["trace"]}" stroke-width="1.8" '
        f'stroke-linejoin="round"/>',
        "  </g>",
        f'  <rect class="cur" x="{x0 - 0.75}" y="4" width="1.5" height="{lo - 0}" '
        f'fill="{t["hot"]}" opacity="0.9"/>',
    ]
    # time ruler, a tick every ten bit periods
    ry = lo + 26
    svg.append(f'  <line x1="{x0}" y1="{ry}" x2="{x1}" y2="{ry}" stroke="{t["border"]}"/>')
    for b in range(0, nbits + 1, 10):
        x = x0 + b * bw
        svg.append(f'  <line x1="{x:.1f}" y1="{ry}" x2="{x:.1f}" y2="{ry + 4}" '
                   f'stroke="{t["axis"]}"/>')
        if b % 20 == 0:
            us = b * bit_us
            svg.append(f'  <text x="{x:.1f}" y="{ry + 16}" text-anchor="middle" '
                       f'font-size="9.5" fill="{t["muted"]}">{us:.0f} µs</text>')
    svg += ["</g>", "</svg>", ""]
    return "\n".join(svg)


TILE_W, TILE_H, TILE_GAP = 500, 150, 10   # card is TILE_W - TILE_GAP wide


def ago(stamp):
    then = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    days = (datetime.datetime.now(datetime.timezone.utc) - then).days
    if days < 1:
        return "today"
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def clip(text, width):
    return text if len(text) <= width else text[:width - 1].rstrip() + "\u2026"


def project_tile(theme, repo, slot):
    """One repository as a card. Even slots sit on the left of a row and odd
    slots on the right; the transparent gap is on the inner side, so the outer
    edges line up with the full-width cards."""
    t = THEMES[theme]
    cw, ch = TILE_W - TILE_GAP, TILE_H - TILE_GAP
    ox = 0 if slot % 2 == 0 else TILE_GAP
    desc = re.sub(r"\s+", " ", repo["description"] or "No description yet.").strip()
    lines = textwrap.wrap(desc, 54)
    if len(lines) > 2:
        lines = [lines[0], clip(lines[1] + " " + lines[2], 54)]
    lang = (repo["primaryLanguage"] or {}).get("name", "")
    stars = repo["stargazerCount"]
    cid = f"tile-{theme}-{slot}"
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{TILE_W}" height="{TILE_H}" '
        f'viewBox="0 0 {TILE_W} {TILE_H}" role="img" '
        f'aria-label="{html.escape(repo["name"])}: {html.escape(desc)}">',
        "<defs>",
        f'  <clipPath id="{cid}"><rect x="{ox + 0.75}" y="0.75" width="{cw - 1.5}" '
        f'height="{ch - 1.5}" rx="14"/></clipPath>',
        f'  <linearGradient id="{cid}-edge" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{t["title"]}"/>'
        f'<stop offset="100%" stop-color="#023E8A"/></linearGradient>',
        "</defs>",
        f'<rect x="{ox + 0.75}" y="0.75" width="{cw - 1.5}" height="{ch - 1.5}" rx="14" '
        f'fill="{t["bg"]}"/>',
        f'<rect x="{ox}" y="0" width="4" height="{ch}" fill="url(#{cid}-edge)" '
        f'clip-path="url(#{cid})"/>',
        f'<rect x="{ox + 0.75}" y="0.75" width="{cw - 1.5}" height="{ch - 1.5}" rx="14" '
        f'fill="none" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<g font-family="{MONO}" font-size="13">',
        f'  <rect x="{ox + 24}" y="20" width="32" height="20" rx="4" fill="{t["trace"]}"/>',
        f'  <text x="{ox + 40}" y="34.5" text-anchor="middle" font-size="12" '
        f'font-weight="700" fill="{t["bg"]}">P{slot + 1}</text>',
        f'  <text x="{ox + 66}" y="35" font-size="15" font-weight="700" '
        f'fill="{t["text"]}">{html.escape(clip(repo["name"], 34))}</text>',
        f'  <text x="{ox + cw - 24}" y="35" text-anchor="end" font-weight="700" '
        f'fill="{t["hot"] if stars else t["muted"]}">&#9733; {stars}</text>',
    ]
    for i, line in enumerate(lines):
        svg.append(f'  <text x="{ox + 24}" y="{67 + i * 19}" font-size="13" '
                   f'fill="{t["muted"]}">{html.escape(line)}</text>')
    svg.append(f'  <line x1="{ox + 24}" y1="{ch - 38}" x2="{ox + cw - 24}" '
               f'y2="{ch - 38}" stroke="{t["border"]}"/>')
    fy = ch - 16
    if lang:
        svg += [
            f'  <circle cx="{ox + 29}" cy="{fy - 4.5}" r="4.5" fill="{t["trace"]}"/>',
            f'  <text x="{ox + 40}" y="{fy}" font-size="12" font-weight="600" '
            f'fill="{t["text"]}">{html.escape(lang)}</text>',
        ]
    svg += [
        f'  <text x="{ox + 40 + (len(lang) + 2) * 7.5 if lang else ox + 24:.0f}" y="{fy}" '
        f'font-size="12" fill="{t["muted"]}">updated {ago(repo["pushedAt"])}</text>',
        f'  <text x="{ox + cw - 24}" y="{fy}" text-anchor="end" font-size="11.5" '
        f'font-weight="700" letter-spacing="0.6" fill="{t["hot"]}">VIEW REPO &#8594;</text>',
        "</g>",
        "</svg>",
        "",
    ]
    return "\n".join(svg)


CHIP_W, CHIP_H = 250, 64                     # includes a 5px margin on each side


def link_chip(theme, label, handle, idx):
    """A link as a connector pinout: J-number, label, handle, amber arrow."""
    t = THEMES[theme]
    x, w = 5, CHIP_W - 10
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CHIP_W}" height="{CHIP_H}" '
        f'viewBox="0 0 {CHIP_W} {CHIP_H}" role="img" '
        f'aria-label="{html.escape(label)}: {html.escape(handle)}">',
        f'<rect x="{x + 0.75}" y="0.75" width="{w - 1.5}" height="{CHIP_H - 1.5}" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<g font-family="{MONO}">',
        # a two-pin header, drawn like a connector footprint
        f'  <rect x="{x + 16}" y="16" width="18" height="32" rx="3" fill="none" '
        f'stroke="{t["trace"]}" stroke-width="1.5"/>',
        f'  <circle cx="{x + 25}" cy="25" r="3" fill="{t["trace"]}"/>',
        f'  <circle cx="{x + 25}" cy="39" r="3" fill="none" stroke="{t["trace"]}" '
        f'stroke-width="1.5"/>',
        f'  <text x="{x + 46}" y="28" font-size="13" font-weight="700" letter-spacing="1" '
        f'fill="{t["text"]}">{html.escape(label.upper())}</text>',
        f'  <text x="{x + 46}" y="45" font-size="11.5" fill="{t["muted"]}">'
        f'{html.escape(handle)}</text>',
        f'  <text x="{x + w - 30}" y="21" text-anchor="end" font-size="10" '
        f'fill="{t["muted"]}">J{idx + 1}</text>',
        f'  <text x="{x + w - 16}" y="40" text-anchor="end" font-size="18" '
        f'font-weight="700" fill="{t["hot"]}">&#8594;</text>',
        "</g>",
        "</svg>",
        "",
    ]
    return "\n".join(svg)


def picture(name, alt, width, href=None):
    """A dark/light <picture> on one line, so neighbours can sit flush."""
    alt = html.escape(alt, quote=True)
    tag = (f'<picture><source media="(prefers-color-scheme: dark)" '
           f'srcset="{RAW}{name}-dark.svg"><source media="(prefers-color-scheme: light)" '
           f'srcset="{RAW}{name}-light.svg"><img width="{width}" alt="{alt}" '
           f'src="{RAW}{name}-dark.svg"></picture>')
    return f'<a href="{href}">{tag}</a>' if href else tag


def splice(text, key, body):
    """Replace what sits between <!-- key:start --> and <!-- key:end -->."""
    start, end = f"<!-- {key}:start -->", f"<!-- {key}:end -->"
    if start not in text or end not in text:
        return text
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{body}\n{end}{tail}"


def update_readme(projects):
    """Rewrite the generated README blocks so links and repo names follow the
    data. Rows are written without whitespace between tiles, because a space
    between two 50% images is enough to push the second onto its own line."""
    with open(README) as fh:
        text = fh.read()
    chips = "".join(picture(f"link-{key}", f"{label}: {handle}", CHIP_W, url)
                    for key, label, handle, url in LINKS)
    rows = []
    for i in range(0, len(projects), 2):
        rows.append("".join(
            picture(f"project-{j + 1}", f'{repo["name"]}: {repo["description"] or ""}',
                    "50%", repo["url"])
            for j, repo in enumerate(projects[i:i + 2], start=i)))
    new = splice(text, "links", chips)
    new = splice(new, "projects", "<br>".join(rows))
    if new != text:
        with open(README, "w") as fh:
            fh.write(new)
        print(f"updated {README}")


BANNER = {
    "dark": {"name": "#E6EDF3", "accent": ("#0077B6", "#00B4D8", "#90E0EF"),
             "edge": "#00B4D8", "wave": ("#00B4D8", "#00B4D8", "#90E0EF"),
             "wave_op": (0.85, 0.45, 0.65), "dots": 0.10, "pill_text": "#48CAE4",
             "tagline": "#6E7681"},
    "light": {"name": "#1F2328", "accent": ("#023E8A", "#0077B6", "#00B4D8"),
              "edge": "#0096C7", "wave": ("#0077B6", "#0077B6", "#00B4D8"),
              "wave_op": (0.8, 0.4, 0.6), "dots": 0.13, "pill_text": "#0077B6",
              "tagline": "#6E7681"},
}


def arrival_pct(index):
    """Loop percentage at which the strip's cursor finishes the stop bit of
    MESSAGE[index], i.e. the moment the decoder could show that byte."""
    nbits = LEAD_BITS + len(MESSAGE) * (10 + GAP_BITS)
    end_bit = LEAD_BITS + index * (10 + GAP_BITS) + 10
    return end_bit / nbits * REVEAL * 100


def banner_card(theme):
    """The header. Each letter of NAME sits dim until the UART strip below
    delivers its byte, flashes amber, then settles to full brightness."""
    t, b = THEMES[theme], BANNER[theme]
    W, H = 1000, 220
    at = MESSAGE.upper().find(NAME.upper())
    css = [
        "<style>",
        f"  .nm tspan{{fill:{b['name']}}}",
    ]
    spans = []
    for k, ch in enumerate(NAME):
        if ch == " ":
            spans.append(" ")
            continue
        a = (arrival_pct(at + k) if at >= 0
             else REVEAL * 100 * (k + 1) / len(NAME))
        css.append(
            f"  .l{k}{{animation:l{k} {LOOP_S}s linear infinite}}"
            f"@keyframes l{k}{{0%,{a - 0.4:.2f}%{{fill:{b['name']};fill-opacity:.28}}"
            f"{a:.2f}%{{fill:{t['hot']};fill-opacity:1}}"
            f"{a + 6:.2f}%,100%{{fill:{b['name']};fill-opacity:1}}}}")
        spans.append(f'<tspan class="l{k}">{html.escape(ch)}</tspan>')
    css += ["  @media (prefers-reduced-motion:reduce){.nm tspan{animation:none}}",
            "</style>"]
    a1, a2, a3 = b["accent"]
    w1, w2, w3 = b["wave"]
    o_live, o_ghost, o_dot = b["wave_op"]
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="{html.escape(NAME.title())}, Developer, Embedded and Firmware">',
        *css,
        "<defs>",
        f'  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" '
        f'stop-color="{a1}"/><stop offset="50%" stop-color="{a2}"/><stop offset="100%" '
        f'stop-color="{a3}"/></linearGradient>',
        f'  <linearGradient id="edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" '
        f'stop-color="{b["edge"]}"/><stop offset="100%" stop-color="#023E8A"/></linearGradient>',
        f'  <linearGradient id="wave" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" '
        f'stop-color="{w1}" stop-opacity="0.12"/><stop offset="45%" stop-color="{w2}" '
        f'stop-opacity="{o_live}"/><stop offset="100%" stop-color="{w3}" '
        f'stop-opacity="0.9"/></linearGradient>',
        f'  <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
        f'<circle cx="1.5" cy="1.5" r="1.1" fill="{w1}" opacity="{b["dots"]}"/></pattern>',
        f'  <clipPath id="card"><rect x="0.75" y="0.75" width="998.5" height="218.5" '
        f'rx="14"/></clipPath>',
        "</defs>",
        f'<rect x="0.75" y="0.75" width="998.5" height="218.5" rx="14" fill="{t["bg"]}"/>',
        '<g clip-path="url(#card)">',
        '  <rect width="1000" height="220" fill="url(#dots)"/>',
        '  <rect x="0" y="0" width="5" height="220" fill="url(#edge)"/>',
        '  <g fill="none" stroke-linecap="round" stroke-linejoin="round">',
        f'    <path d="M646 108 H706 V84 H786 V108 H842 V84 H942" stroke="url(#wave)" '
        f'stroke-width="2" opacity="{o_ghost}"/>',
        '    <path d="M646 176 H686 V132 H726 V176 H766 V132 H826 V176 H866 V132 H942" '
        'stroke="url(#wave)" stroke-width="2.4"/>',
        "  </g>",
        f'  <circle cx="942" cy="132" r="3.6" fill="{t["hot"]}"/>',
        f'  <circle cx="646" cy="176" r="3" fill="{w1}" opacity="{o_dot}"/>',
        "</g>",
        f'<rect x="0.75" y="0.75" width="998.5" height="218.5" rx="14" fill="none" '
        f'stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<text class="nm" x="60" y="98" font-family="{MONO}" font-size="44" '
        f'font-weight="700" letter-spacing="3">{"".join(spans)}</text>',
        '<rect x="60" y="118" width="88" height="3" rx="1.5" fill="url(#accent)"/>',
        f'<text x="60" y="150" font-family="{MONO}" font-size="16" letter-spacing="1.6" '
        f'fill="{t["muted"]}">DEVELOPER &#183; EMBEDDED &#183; FIRMWARE</text>',
        f'<text x="60" y="177" font-family="{SANS}" font-size="14.5" fill="{b["tagline"]}">'
        f'Bare-metal firmware, FPGAs, and the layer in between.</text>',
        f'<rect x="784" y="26" width="158" height="30" rx="15" fill="{t["track"]}" '
        f'stroke="{t["border"]}"/>',
        f'<circle cx="803" cy="41" r="4" fill="{t["hot"]}"/>',
        f'<text x="815" y="45.8" font-family="{MONO}" font-size="13.5" textLength="112" '
        f'lengthAdjust="spacingAndGlyphs" fill="{b["pill_text"]}">github/{USER.lower()}</text>',
        "</svg>",
        "",
    ])


def write(name, svg):
    path = os.path.join(OUT, name)
    with open(path, "w") as fh:
        fh.write(svg)
    print(f"wrote {path}")


def main():
    if not TOKEN:
        sys.exit("set GH_TOKEN or GITHUB_TOKEN")
    s = summarize(fetch())
    for theme in THEMES:
        for name, svg in (("stats", stats_card(theme, s)),
                          ("langs", langs_card(theme, s)),
                          ("focus", focus_card(theme)),
                          ("channels", channels_card(theme, s)),
                          ("scope", scope_card(theme, s)),
                          ("logic", logic_card(theme)),
                          ("banner", banner_card(theme))):
            path = os.path.join(OUT, f"{name}-{theme}.svg")
            with open(path, "w") as fh:
                fh.write(svg)
            print(f"wrote {path}")
        for slot, repo in enumerate(s["projects"]):
            write(f"project-{slot + 1}-{theme}.svg", project_tile(theme, repo, slot))
        for idx, (key, label, handle, _) in enumerate(LINKS):
            write(f"link-{key}-{theme}.svg", link_chip(theme, label, handle, idx))
    if not os.environ.get("OUT_DIR"):
        update_readme(s["projects"])
    print(f"contributions={s['contributions']} commits={s['commits']} "
          f"repos={s['repos']} stars={s['stars']}")


if __name__ == "__main__":
    main()
