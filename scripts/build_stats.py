#!/usr/bin/env python3
"""Render the profile README's cards as SVG, in the palette from assets/STYLE.md.

The profile is drawn as a circuit board. Queries the GitHub GraphQL API and writes
a dark and a light variant of each:

  assets/banner-*.svg          hero: name, role, tagline, github pill
  assets/board-rRcC-*.svg      the board, sliced 3x3 so each connector can link
  assets/chip-N-*.svg          expansion header chips, J5 onward
  assets/memory-*.svg          memory map (the skills), from MEMORY
  assets/bom-*.svg             bill of materials (experience), from BOM
  assets/scope-*.svg           contributions per week as an oscilloscope trace

It also rewrites the README blocks between <!-- board:start/end --> and
<!-- exp:start/end --> so repo names and links follow the data.

Run locally with:  GH_TOKEN=$(gh auth token) python3 scripts/build_stats.py
Set OUT_DIR to write the SVGs somewhere else for a preview; the README is then
left alone. The stats workflow runs the same command daily.

Token scope decides what the cards show. The default GITHUB_TOKEN in Actions can
only see public repositories, which hides any work living in private ones. Add a
classic PAT with repo and read:user scope as the PROFILE_TOKEN secret to count
private work too.
"""

import datetime
import html
import json
import math
import os
import re
import sys
import textwrap
import urllib.request

USER = os.environ.get("GH_USER", "Cereal9")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("OUT_DIR") or os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")
RAW = "https://raw.githubusercontent.com/Cereal9/Cereal9/main/assets/"
PROFILE = f"https://github.com/{USER}"

MONO = ("ui-monospace, 'SF Mono', 'JetBrains Mono', Menlo, Consolas, "
        "'DejaVu Sans Mono', monospace")
SANS = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', Ubuntu, "
        "Helvetica, Arial, sans-serif")

# ---------------------------------------------------------------------------
# Content. Everything a visitor reads that doesn't come from the API lives here.
# ---------------------------------------------------------------------------

NAME = "CESAR REAL"
ROLE = "DEVELOPER · EMBEDDED · FIRMWARE"
TAGLINE = ("Register-level C, no HAL, no external libraries. "
           "The protocol layers underneath, by hand.")

# Connectors J1-J4 show the pinned repos. A repo's GitHub description is usually
# a sentence, too long for a connector, so give each a short line here; repos not
# listed fall back to their clipped description.
BLURBS = {
    "STM32L4": "bare-metal L432KC, own Makefile",
    "CSCE-327-Linux-Programming": "threads, sockets, HTTP proxy",
    "ELEC-200-Digital-Logic": "Quartus, gates to modules",
    "CSCE-320-Computer-Architecture": "MIPS at the lowest level",
}

# The expansion header: up to EXTRA_REPOS more public repos (most recently pushed,
# not already on J1-J4), then these fixed links. Numbered from J5 in order.
EXTRA_REPOS = 2
LINKS = [
    ("ALL REPOS", "github/cereal9", f"https://github.com/{USER}?tab=repositories"),
    ("LINKEDIN", "in/cesarreal1", "https://linkedin.com/in/cesarreal1"),
]

# Memory map sections: (name, address, weight, skills, detail). Weight sets the
# segment's share of the bar; a None name is an unlabeled gap.
MEMORY = [
    (".text", "0x0800_0000", 4.0, "C · ASM · C++", "STM32, Cortex-M, register level"),
    (".rodata", "0x0802_4000", 2.4, "I2C · SPI · USART", "hand-built"),
    (None, None, 0.4, None, None),
    (".data", "0x2000_0000", 2.6, "VHDL · Linux", "Quartus, Vivado, Buildroot"),
    (".bss", "0x2000_A000", 2.2, "Python · Bash", "GCC, Make, IAR, J-Link"),
]

# Bill of materials: (ref, value, description, current). The current part gets
# the amber reference.
BOM = [
    ("U2", "Phase 3D · 2026 →",
     "Embedded Software Engineer, Chicago IL. Non-blocking bare-metal STM32; concurrent "
     "I2C, USART, SPI state machines from scratch.", True),
    ("U3", "TBR Electronics · 2024, 2025",
     "Electronics technician, Romeoville IL. Signal integrity on 50+ assemblies, "
     "+20% test pass rate, ITAR prototypes.", False),
    ("U4", "North Central College",
     "BS Computer Engineering, mathematics minor.", False),
]

# ---------------------------------------------------------------------------
# Palette. Light values mirror the dark ones role for role.
# ---------------------------------------------------------------------------

THEMES = {
    "dark": {
        "bg": "#0D1117", "border": "#21262D", "title": "#00B4D8",
        "text": "#C9D1D9", "bright": "#E6EDF3", "muted": "#8B949E", "dim": "#6E7681",
        "track": "#161B22", "screen": "#0A0E13", "grid": "#1B2530", "axis": "#2B3A4A",
        "trace": "#48CAE4", "beam": "#E0F7FC", "glow": 0.75, "hot": "#FFB020",
        "copper": "#00B4D8", "dots": 0.10,
    },
    "light": {
        "bg": "#FFFFFF", "border": "#D0D7DE", "title": "#0077B6",
        "text": "#1F2328", "bright": "#1F2328", "muted": "#57606A", "dim": "#6E7681",
        "track": "#F6F8FA", "screen": "#F6F8FA", "grid": "#DCE3EA", "axis": "#C5CED8",
        "trace": "#0077B6", "beam": "#023E8A", "glow": 0.25, "hot": "#B45309",
        "copper": "#0077B6", "dots": 0.13,
    },
}
# Memory map segments read the same on either background, so they don't switch.
SEGMENTS = [("#023E8A", "#E6EDF3"), ("#0077B6", "#E6EDF3"),
            ("#00B4D8", "#0D1117"), ("#90E0EF", "#0D1117")]
LANG_SHORT = {"Assembly": "ASM", "JavaScript": "JS", "TypeScript": "TS"}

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
    """Pinned repositories first, in pinned order, then the most recently pushed
    public ones. The profile repo itself never shows."""
    seen, out = {USER.lower()}, []
    for node in user["pinnedItems"]["nodes"] + user["recent"]["nodes"]:
        if node and node["name"].lower() not in seen:
            seen.add(node["name"].lower())
            out.append(node)
    return out


def summarize(user):
    contrib = user["contributionsCollection"]
    weeks = contrib["contributionCalendar"]["weeks"]
    days = [d["contributionCount"] for w in weeks for d in w["contributionDays"]]
    repos = pick_projects(user)
    return {
        "contributions": contrib["contributionCalendar"]["totalContributions"],
        "weekly": [sum(d["contributionCount"] for d in w["contributionDays"])
                   for w in weeks][-52:],
        "last7": sum(days[-7:]),
        "pinned": repos[:4],
        "extras": repos[4:4 + EXTRA_REPOS],
    }


def human(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "m"
    if n >= 1_000:
        return f"{n / 1_000:.1f}".rstrip("0").rstrip(".") + "k"
    return str(n)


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


def lang_of(repo):
    name = (repo.get("primaryLanguage") or {}).get("name", "")
    return LANG_SHORT.get(name, name)


def svg_open(w, h, label, view=None):
    view = view or f"0 0 {w} {h}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="{view}" role="img" aria-label="{html.escape(label, quote=True)}">')


PAD = 28


def card_head(theme, chip, title, right, width):
    """The shared card header: accent chip, uppercase mono title, muted note on
    the right. Returns SVG lines that belong inside a MONO <g>."""
    t = THEMES[theme]
    return [
        f'  <rect x="{PAD}" y="22" width="40" height="22" rx="4" fill="{t["trace"]}"/>',
        f'  <text x="{PAD + 20}" y="37.5" text-anchor="middle" font-weight="700" '
        f'fill="{t["bg"]}">{chip}</text>',
        f'  <text x="{PAD + 54}" y="38" font-size="15" font-weight="600" '
        f'letter-spacing="1" fill="{t["text"]}">{title}</text>',
        f'  <text x="{width - PAD}" y="38" text-anchor="end" fill="{t["muted"]}">'
        f'{html.escape(right)}</text>',
    ]


def frame(theme, w, h):
    t = THEMES[theme]
    return (f'<rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="14" '
            f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>')


# ---------------------------------------------------------------------------
# Hero
# ---------------------------------------------------------------------------

def hero_card(theme):
    """Name, role and tagline on the page background, github pill at the right."""
    t = THEMES[theme]
    W, H = 1000, 150
    px, py, pw, ph = W - 4 - 158, 104, 158, 30
    return "\n".join([
        svg_open(W, H, f"{NAME.title()}, {ROLE.title()}"),
        "<defs>",
        '  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#0077B6"/><stop offset="50%" stop-color="#00B4D8"/>'
        '<stop offset="100%" stop-color="#90E0EF"/></linearGradient>',
        "</defs>",
        f'<text x="4" y="46" font-family="{MONO}" font-size="44" font-weight="700" '
        f'letter-spacing="3" fill="{t["bright"]}">{html.escape(NAME)}</text>',
        '<rect x="4" y="60" width="88" height="3" rx="1.5" fill="url(#accent)"/>',
        f'<text x="4" y="92" font-family="{MONO}" font-size="15" letter-spacing="1.6" '
        f'fill="{t["muted"]}">{html.escape(ROLE)}</text>',
        f'<text x="4" y="124" font-family="{SANS}" font-size="14.5" fill="{t["dim"]}">'
        f'{html.escape(TAGLINE)}</text>',
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="15" fill="{t["track"]}" '
        f'stroke="{t["border"]}"/>',
        f'<circle cx="{px + 19}" cy="{py + 15}" r="4" fill="{t["hot"]}"/>',
        f'<text x="{px + 31}" y="{py + 19.8}" font-family="{MONO}" font-size="13.5" '
        f'textLength="112" lengthAdjust="spacingAndGlyphs" fill="{t["trace"]}">'
        f'github/{USER.lower()}</text>',
        "</svg>",
        "",
    ])


# ---------------------------------------------------------------------------
# Board
# ---------------------------------------------------------------------------

BOARD_W, BOARD_H = 1000, 420
# Slice grid: an image carries one link, so the board ships as 3x3 crops of the
# same drawing and the four corner crops each link to their connector's repo.
# Separate images keep separate animation clocks, so a pulse must never cross a
# slice edge or two slices draw it out of step. The row cuts are placed so all of
# J1/J2's traces sit in the top-middle slice and J3/J4's in the bottom-middle one,
# and only those two slices draw pulses (see PULSE_SLICE).
COLS = [(0, 300), (300, 700), (700, 1000)]
ROWS = [(0, 190), (190, 230), (230, 420)]
# Connector boxes, J1..J4: top left, top right, bottom left, bottom right.
CONNECTORS = [(52, 50), (708, 50), (52, 290), (708, 290)]
CONN_W, CONN_H = 240, 80
SLICE_OF = {0: (0, 0), 1: (0, 2), 2: (2, 0), 3: (2, 2)}   # connector -> (row, col)

TRACES = [
    # three traces per connector; the middle one carries the amber pulse
    ("M422 164 H400 L314 78 H300", "M422 174 H392 L308 90 H300", "M422 184 H384 L302 102 H300"),
    ("M578 164 H600 L686 78 H700", "M578 174 H608 L692 90 H700", "M578 184 H616 L698 102 H700"),
    ("M422 256 H400 L314 342 H300", "M422 246 H392 L308 330 H300", "M422 236 H384 L302 318 H300"),
    ("M578 256 H600 L686 342 H700", "M578 246 H608 L692 330 H700", "M578 236 H616 L698 318 H700"),
]
VIAS = [(392, 174), (608, 174), (392, 246), (608, 246)]
PULSE_BEGIN = ["0s", "-0.6s", "-1.8s", "-1.2s"]   # per connector J1..J4
PULSE_SLICE = {(0, 1): (0, 1), (2, 1): (2, 3)}    # slice -> connectors it animates
CONN_PADS = [(292, (74, 86, 98)), (696, (74, 86, 98)),
             (292, (314, 326, 338)), (696, (314, 326, 338))]


def connector(theme, slot, repo):
    t = THEMES[theme]
    x, y = CONNECTORS[slot]
    name = repo["name"]
    blurb = BLURBS.get(name) or clip(re.sub(r"\s+", " ", repo["description"] or ""), 34)
    meta = f'{lang_of(repo)} · {ago(repo["pushedAt"]).replace(" ago", "")}'.strip(" ·")
    size = 12.5 if len(name) <= 24 else 11.5
    return [
        f'  <rect x="{x + 0.75}" y="{y + 0.75}" width="{CONN_W - 1.5}" '
        f'height="{CONN_H - 1.5}" rx="8" fill="{t["bg"]}" stroke="{t["axis"]}" '
        f'stroke-width="1.5"/>',
        f'  <rect x="{x + 14}" y="{y + 11}" width="24" height="16" rx="4" fill="{t["trace"]}"/>',
        f'  <text x="{x + 26}" y="{y + 23}" text-anchor="middle" font-size="11" '
        f'font-weight="700" fill="{t["bg"]}">J{slot + 1}</text>',
        f'  <text x="{x + 46}" y="{y + 23}" font-size="11" fill="{t["muted"]}">'
        f'{html.escape(meta)}</text>',
        f'  <text x="{x + CONN_W - 14}" y="{y + 23}" text-anchor="end" font-size="12" '
        f'font-weight="700" fill="{t["hot"]}">&#8594;</text>',
        f'  <text x="{x + 14}" y="{y + 47}" font-size="{size}" font-weight="700" '
        f'fill="{t["bright"]}">{html.escape(clip(name, 30))}</text>',
        f'  <text x="{x + 14}" y="{y + 66}" font-size="11" fill="{t["muted"]}">'
        f'{html.escape(blurb)}</text>',
    ]


def board_svg(theme, repos, view=(0, 0, BOARD_W, BOARD_H), label="Circuit board",
              pulses=(0, 1, 2, 3)):
    """The whole board, cropped to `view` (x, y, w, h). Every slice draws the
    full board, so geometry and animation are written once."""
    t = THEMES[theme]
    vx, vy, vw, vh = view
    out = [
        svg_open(vw, vh, label, f"{vx} {vy} {vw} {vh}"),
        "<style>@media (prefers-reduced-motion:reduce){.pulse{display:none}}</style>",
        "<defs>",
        f'  <pattern id="pcb-{theme}" width="20" height="20" patternUnits="userSpaceOnUse">'
        f'<circle cx="1.5" cy="1.5" r="1" fill="{t["grid"]}"/></pattern>',
        "</defs>",
        f'<rect x="0.75" y="0.75" width="{BOARD_W - 1.5}" height="{BOARD_H - 1.5}" rx="14" '
        f'fill="{t["screen"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<rect x="8" y="8" width="{BOARD_W - 16}" height="{BOARD_H - 16}" rx="10" '
        f'fill="url(#pcb-{theme})"/>',
    ]
    holes = [(28, 28), (972, 28), (28, 392), (972, 392)]
    out += [f'<circle cx="{x}" cy="{y}" r="8" fill="none" stroke="{t["axis"]}" '
            f'stroke-width="1.5"/><circle cx="{x}" cy="{y}" r="3" fill="{t["axis"]}"/>'
            for x, y in holes]
    out.append(f'<g fill="none" stroke="{t["copper"]}" stroke-width="2.2" '
               f'stroke-linejoin="round" stroke-linecap="round" opacity="0.9">')
    for j, (a, mid, b) in enumerate(TRACES):
        out.append(f'  <path d="{a}"/><path id="tr{j + 1}-{theme}" d="{mid}"/><path d="{b}"/>')
    out.append("</g>")
    out += [f'<circle cx="{x}" cy="{y}" r="4" fill="{t["screen"]}" stroke="{t["trace"]}" '
            f'stroke-width="2"/>' for x, y in VIAS]
    out.append(f'<g class="pulse" fill="{t["hot"]}">')
    for j, begin in enumerate(PULSE_BEGIN):
        if j not in pulses:
            continue
        out.append(f'  <circle r="3.2"><animateMotion dur="2.4s" '
                   f'repeatCount="indefinite" begin="{begin}">'
                   f'<mpath href="#tr{j + 1}-{theme}"/></animateMotion></circle>')
    out.append("</g>")
    # U1 and its pads
    out.append(f'<rect x="430" y="150" width="140" height="120" rx="4" fill="{t["track"]}" '
               f'stroke="{t["axis"]}" stroke-width="1.5"/>')
    pads = []
    ys = [161.5, 171.5, 181.5, 191.5, 201.5, 213.5, 223.5, 233.5, 243.5, 253.5]
    xs = [446 + 12 * i for i in range(10)]
    pads += [f'<rect x="422" y="{y}" width="8" height="5"/>' for y in ys]
    pads += [f'<rect x="570" y="{y}" width="8" height="5"/>' for y in ys]
    pads += [f'<rect x="{x}" y="142" width="5" height="8"/>' for x in xs]
    pads += [f'<rect x="{x}" y="270" width="5" height="8"/>' for x in xs]
    for px_, rows in CONN_PADS:
        pads += [f'<rect x="{px_}" y="{y}" width="12" height="8" rx="1.5"/>' for y in rows]
    out.append(f'<g fill="{t["trace"]}">' + "".join(pads) + "</g>")
    out += [
        f'<circle cx="444" cy="256" r="3.5" fill="{t["copper"]}"/>',
        f'<g font-family="{MONO}">',
        f'  <text x="442" y="170" font-size="10" fill="{t["muted"]}">U1</text>',
        f'  <text x="500" y="206" text-anchor="middle" font-size="13" font-weight="700" '
        f'letter-spacing="1.5" fill="{t["bright"]}">{html.escape(NAME)}</text>',
        f'  <text x="500" y="224" text-anchor="middle" font-size="10" letter-spacing="1" '
        f'fill="{t["muted"]}">FIRMWARE ENG</text>',
        f'  <text x="500" y="70" text-anchor="middle" font-size="13" font-weight="700" '
        f'letter-spacing="3" fill="{t["muted"]}">CR9-FW</text>',
        f'  <text x="500" y="88" text-anchor="middle" font-size="10" letter-spacing="1" '
        f'fill="{t["dim"]}">REV {datetime.date.today():%y.%m}</text>',
        f'  <rect x="490" y="106" width="20" height="10" rx="2" fill="{t["hot"]}"/>',
        f'  <text x="516" y="115" font-size="10" fill="{t["muted"]}">D1</text>',
        f'  <text x="500" y="340" text-anchor="middle" font-size="11" letter-spacing="1" '
        f'fill="{t["dim"]}">NO HAL · NO LIBS</text>',
        f'  <text x="500" y="358" text-anchor="middle" font-size="10" letter-spacing="1" '
        f'fill="{t["dim"]}">PINNED REPOS ON J1–J{len(repos)}</text>',
    ]
    for slot, repo in enumerate(repos):
        out += connector(theme, slot, repo)
    out += ["</g>", "</svg>", ""]
    return "\n".join(out)


def board_slices(theme, repos):
    """{(row, col): svg} for the nine crops."""
    alts = {v: f'J{k + 1}: {repos[k]["name"]}' for k, v in SLICE_OF.items() if k < len(repos)}
    out = {}
    for r, (y0, y1) in enumerate(ROWS):
        for c, (x0, x1) in enumerate(COLS):
            label = alts.get((r, c), "Circuit board, U1 Cesar Real")
            out[(r, c)] = board_svg(theme, repos, (x0, y0, x1 - x0, y1 - y0), label,
                                    PULSE_SLICE.get((r, c), ()))
    return out


# ---------------------------------------------------------------------------
# Expansion header chips
# ---------------------------------------------------------------------------

CHIP_W, CHIP_H = 250, 64                     # includes a 5px margin on each side


def link_chip(theme, label, handle, ref):
    """A link as a connector pinout: two-pin header, label, handle, J-number,
    amber arrow."""
    t = THEMES[theme]
    x, w = 5, CHIP_W - 10
    return "\n".join([
        svg_open(CHIP_W, CHIP_H, f"{ref} {label}: {handle}"),
        f'<rect x="{x + 0.75}" y="0.75" width="{w - 1.5}" height="{CHIP_H - 1.5}" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'<g font-family="{MONO}">',
        f'  <rect x="{x + 15}" y="17" width="16" height="30" rx="3" fill="none" '
        f'stroke="{t["copper"]}" stroke-width="1.5"/>',
        f'  <circle cx="{x + 23}" cy="26" r="3" fill="{t["copper"]}"/>',
        f'  <circle cx="{x + 23}" cy="38" r="2.6" fill="none" stroke="{t["copper"]}" '
        f'stroke-width="1.5"/>',
        f'  <text x="{x + 43}" y="29" font-size="12.5" font-weight="700" letter-spacing="1" '
        f'fill="{t["bright"]}">{html.escape(clip(label.upper(), 17))}</text>',
        f'  <text x="{x + 43}" y="46" font-size="11" fill="{t["muted"]}">'
        f'{html.escape(clip(handle, 22))}</text>',
        f'  <text x="{x + w - 14}" y="24" text-anchor="end" font-size="10" '
        f'fill="{t["muted"]}">{ref}</text>',
        f'  <text x="{x + w - 14}" y="44" text-anchor="end" font-size="17" '
        f'font-weight="700" fill="{t["hot"]}">&#8594;</text>',
        "</g>",
        "</svg>",
        "",
    ])


def expansion(extras):
    """(label, handle, url) rows for the expansion header, extras first."""
    rows = [(r["name"], f'{lang_of(r)} · {ago(r["pushedAt"])}'.strip(" ·"), r["url"])
            for r in extras]
    return rows + LINKS


# ---------------------------------------------------------------------------
# Memory map and bill of materials
# ---------------------------------------------------------------------------

def memory_card(theme):
    t = THEMES[theme]
    W, H = 1000, 176
    x0, x1, y, bh, gap = PAD, 1000 - PAD, 58, 34, 3
    total = sum(m[2] for m in MEMORY)
    usable = (x1 - x0) - gap * (len(MEMORY) - 1)
    out = [svg_open(W, H, "Memory map: " + "; ".join(
        f"{m[0]} {m[3]}" for m in MEMORY if m[0])), frame(theme, W, H),
        "<defs>",
        f'  <clipPath id="bar-{theme}"><rect x="{x0}" y="{y}" width="{x1 - x0}" '
        f'height="{bh}" rx="6"/></clipPath>',
        "</defs>",
        f'<g font-family="{MONO}" font-size="13">']
    out += card_head(theme, "MAP", "MEMORY MAP", "cesar.ld", W)
    bars, labels = [f'  <g clip-path="url(#bar-{theme})">'], []
    x, seg = float(x0), 0
    for name, addr, weight, skills, detail in MEMORY:
        w = usable * weight / total
        if name is None:
            bars.append(f'    <rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bh}" '
                        f'fill="{t["track"]}"/>')
        else:
            fill, ink = SEGMENTS[seg % len(SEGMENTS)]
            seg += 1
            bars.append(f'    <rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bh}" '
                        f'fill="{fill}"/>')
            labels += [
                f'  <text x="{x + 12:.1f}" y="{y + 21}" font-size="12" font-weight="700" '
                f'fill="{ink}">{html.escape(name)}</text>',
                f'  <text x="{x:.1f}" y="{y + bh + 26}" font-size="12" '
                f'fill="{t["muted"]}">{addr}</text>',
                f'  <text x="{x:.1f}" y="{y + bh + 46}" font-size="12" font-weight="600" '
                f'fill="{t["bright"]}">{html.escape(skills)}</text>',
                f'  <text x="{x:.1f}" y="{y + bh + 66}" font-size="12" '
                f'fill="{t["muted"]}">{html.escape(detail)}</text>',
            ]
        x += w + gap
    out += bars + ["  </g>"] + labels + ["</g>", "</svg>", ""]
    return "\n".join(out)


def bom_card(theme):
    t = THEMES[theme]
    W = 1000
    c_ref, c_val, c_desc = PAD, PAD + 70, PAD + 300
    line_h, row_pad = 19, 11
    rows, y = [], 78
    for ref, value, desc, current in BOM:
        lines = textwrap.wrap(desc, 78)
        top = y + row_pad + 13
        rows.append(f'  <text x="{c_ref}" y="{top}" font-weight="700" '
                    f'fill="{t["hot"] if current else t["trace"]}">{ref}</text>')
        rows.append(f'  <text x="{c_val}" y="{top}" font-weight="600" '
                    f'fill="{t["bright"]}">{html.escape(value)}</text>')
        for i, line in enumerate(lines):
            rows.append(f'  <text x="{c_desc}" y="{top + i * line_h}" '
                        f'fill="{t["muted"]}">{html.escape(line)}</text>')
        y += row_pad * 2 + 13 + (len(lines) - 1) * line_h + 4
        rows.append(f'  <line x1="{PAD}" y1="{y}" x2="{W - PAD}" y2="{y}" '
                    f'stroke="{t["border"]}"/>')
    H = y + 22
    out = [svg_open(W, H, "Bill of materials: " + "; ".join(f"{r[1]}, {r[2]}" for r in BOM)),
           frame(theme, W, H), f'<g font-family="{MONO}" font-size="13">']
    out += card_head(theme, "BOM", "BILL OF MATERIALS", "cr9-fw.csv", W)
    out += [f'  <text x="{x}" y="70" font-size="11" letter-spacing="1" fill="{t["muted"]}">'
            f'{h}</text>' for x, h in ((c_ref, "REF"), (c_val, "VALUE"), (c_desc, "DESCRIPTION"))]
    out.append(f'  <line x1="{PAD}" y1="78" x2="{W - PAD}" y2="78" stroke="{t["border"]}" '
               f'stroke-width="1.5"/>')
    out += rows + ["</g>", "</svg>", ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Scope (contributions)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# README
# ---------------------------------------------------------------------------

def picture(name, alt, width, href=None):
    """A dark/light <picture> on one line, so neighbours can sit flush.
    align="top" drops the image off the text baseline; without it each row of
    images gets a few pixels of descender space under it, a visible seam."""
    alt = html.escape(alt, quote=True)
    tag = (f'<picture><source media="(prefers-color-scheme: dark)" '
           f'srcset="{RAW}{name}-dark.svg"><source media="(prefers-color-scheme: light)" '
           f'srcset="{RAW}{name}-light.svg"><img width="{width}" align="top" alt="{alt}" '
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


def update_readme(pinned, chips):
    """Rewrite the generated README blocks. Images in a row are written with no
    whitespace between them, since one space is enough to wrap the last one or
    open a seam in the board."""
    with open(README) as fh:
        text = fh.read()
    widths = ["30%", "40%", "30%"]
    links = {v: pinned[k]["url"] for k, v in SLICE_OF.items() if k < len(pinned)}
    alts = {v: f'J{k + 1}: {pinned[k]["name"]}' for k, v in SLICE_OF.items()
            if k < len(pinned)}
    rows = []
    for r in range(len(ROWS)):
        rows.append("".join(
            picture(f"board-r{r + 1}c{c + 1}", alts.get((r, c), ""), widths[c],
                    links.get((r, c)))
            for c in range(len(COLS))))
    exp = "".join(picture(f"chip-{i + 5}", f"J{i + 5} {label}: {handle}", "25%", url)
                  for i, (label, handle, url) in enumerate(chips))
    new = splice(text, "board", "<br>".join(rows))
    new = splice(new, "exp", exp)
    if new != text:
        with open(README, "w") as fh:
            fh.write(new)
        print(f"updated {README}")


def write(name, svg):
    path = os.path.join(OUT, name)
    with open(path, "w") as fh:
        fh.write(svg)
    print(f"wrote {path}")


def main():
    if not TOKEN:
        sys.exit("set GH_TOKEN or GITHUB_TOKEN")
    s = summarize(fetch())
    chips = expansion(s["extras"])
    for theme in THEMES:
        write(f"banner-{theme}.svg", hero_card(theme))
        for (r, c), svg in board_slices(theme, s["pinned"]).items():
            write(f"board-r{r + 1}c{c + 1}-{theme}.svg", svg)
        for i, (label, handle, _) in enumerate(chips):
            write(f"chip-{i + 5}-{theme}.svg", link_chip(theme, label, handle, f"J{i + 5}"))
        write(f"memory-{theme}.svg", memory_card(theme))
        write(f"bom-{theme}.svg", bom_card(theme))
        write(f"scope-{theme}.svg", scope_card(theme, s))
    if not os.environ.get("OUT_DIR"):
        update_readme(s["pinned"], chips)
    print(f"contributions={s['contributions']} pinned={len(s['pinned'])} "
          f"extras={len(s['extras'])}")


if __name__ == "__main__":
    main()
