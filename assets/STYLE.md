# Profile Visual Style

One palette, one card shape, one type scale. Every surface in the README is built
from the tokens below, so generated cards and hand-made SVGs read as one system.

## Color

| Token | Dark | Light | Used for |
| :--- | :--- | :--- | :--- |
| Surface | `#0D1117` | `#FFFFFF` | card and banner backgrounds |
| Surface raised | `#161B22` | `#F6F8FA` | badges, chips |
| Border | `#21262D` | `#D0D7DE` | every card outline, 1px |
| Text | `#C9D1D9` / `#E6EDF3` | `#1F2328` | headings, values |
| Muted | `#8B949E` | `#57606A` | labels, secondary copy |
| Accent | `#00B4D8` | `#0077B6` | titles, rings, markers |
| Accent light | `#48CAE4` | `#0096C7` | badge logos, highlights |
| Accent deep | `#023E8A` | `#023E8A` | gradient anchor |
| Signal (amber) | `#FFB020` | `#B45309` | the few things that should pop: decoded bytes, scope beam and RUN light, peak cursor, banner status dot |

Accent ramp: `#023E8A` to `#0077B6` to `#00B4D8` to `#48CAE4` to `#90E0EF`.
Gradients move along that ramp only, never across hues.

Amber is the only second hue, and it is rationed: it marks live or measured signal,
never structure. Chips, borders, traces and headings stay on the blue ramp. If more
than a handful of amber marks are visible at once, it stops doing its job.

## Shape and spacing

- Cards: 1.5px border, radius 14, the same as the banner
- Banner: radius 14, 5px accent bar on the left edge
- Card padding: 25px; row rhythm: 25px
- Card headers: an accent channel chip (`CH1`, `CH2`, ...) then the title in uppercase
  monospace, 15px, weight 600
- Full-width cards are 1000 wide so their edges line up with the banner. Smaller cards
  share a frame (`channels-*.svg`) rather than sitting side by side, because two
  separate images never line up exactly with the edges of a full-width card

## Type

- Identity and headings in the banner: system monospace, 44px bold, 3px tracking
- Card titles: system sans, 18px, weight 600, accent color
- Labels: 13px weight 600 in text color; values 13px regular in muted

## Badges

Uniform shields.io chips instead of brand colors:
`style=flat-square`, `labelColor=161B22`, `color=161B22`, `logoColor=48CAE4`.
All tech badges sit in one row under About, with no sub-headings. Contact links
are link chips (see below), not badges.

## Theme handling

Every image ships a dark and light variant behind a `<picture>` element keyed to
`prefers-color-scheme`. Editing a color means editing it in three places: this file,
the two SVG variants, and the card query strings in the README.

## Cards and where they come from

| Card | Source | Palette control |
| :--- | :--- | :--- |
| GitHub stats | `scripts/build_stats.py`, refreshed daily by Actions (not shown in the README) | built from these tokens |
| Languages + focus panel | `scripts/build_stats.py` (`channels_card`), refreshed daily | built from these tokens |
| Top languages | `scripts/build_stats.py`, also drawn standalone (not shown in the README) | built from these tokens |
| Contribution scope | `scripts/build_stats.py`, refreshed daily by Actions | built from these tokens |
| UART logic capture | `scripts/build_stats.py`, text set by `MESSAGE` | built from these tokens |
| Current focus | `scripts/build_stats.py`, rows from `FOCUS` (standalone copy not shown) | built from these tokens |
| Banner | `scripts/build_stats.py` (`banner_card`), name decodes with the UART strip | built from these tokens |
| Project tiles | `scripts/build_stats.py` (`project_tile`), pinned repos first, refreshed daily | built from these tokens |
| Link chips | `scripts/build_stats.py` (`link_chip`), rows from `LINKS` | built from these tokens |
| Badges | `img.shields.io` | uniform chips, see above |

Every card the README shows is generated inside this repo, which is deliberate.
Third-party cards (streak stats, activity graph) were removed for that reason: the widely
used `github-readme-stats.vercel.app` returns `DEPLOYMENT_PAUSED` and
`github-profile-trophy.vercel.app` returns `402 Payment Required`, so any card that
depends on someone else's free Vercel quota can disappear without warning.

## Generated README blocks

An image in a README can carry only one link, so anything clickable is split into
one image per target: a tile per project, a chip per link. The script writes those
images and also rewrites the README between `<!-- projects:start/end -->` and
`<!-- links:start/end -->`, so repo names and URLs follow the data. Don't hand-edit
inside the markers; change `LINKS`, your pinned repos, or a repo's description.

Tiles sit two to a row at `width="50%"` with no whitespace between them, since one
space is enough to wrap the second tile. The 10px gap between them is transparent
padding on each tile's inner side, so the outer edges line up with the full-width
cards.

## Motion

The scope and logic cards animate with CSS keyframes (plus one SMIL `animateMotion`
for the scope's beam), which GitHub keeps when it serves an SVG as an image. Both
loop every 7 to 9 seconds and hold still under `prefers-reduced-motion`. GitHub strips
scripts, so never rely on JavaScript in a card.

The banner and the UART strip share one clock: `LOOP_S` and `REVEAL` in the
script. Each letter of `NAME` stays dim until the strip's cursor finishes that
byte's stop bit, flashes amber, then settles. Separate images can't talk to each
other, so this works only because both start animating when the page loads. Keep
`NAME` inside `MESSAGE`, and change timing in those constants, never in one card.

## Regenerating the stat cards

    GH_TOKEN=$(gh auth token) python3 scripts/build_stats.py

`.github/workflows/stats.yml` runs the same command daily at 06:17 UTC and commits
the SVGs only when the numbers change.

Adding a metric means editing the `cells` list in `stats_card`. The card is a fixed
400 by 165 with a two column by three row grid, so a seventh metric needs the grid
geometry adjusted, not just a new entry.

## A note on token scope

The stats workflow falls back to the built-in `GITHUB_TOKEN`, which can only see
public repositories. On this account that produces a misleading language card,
because the C and firmware work sits in private repos while the public ones are
coursework and a website, so HTML and CSS float to the top.

To count private work, create a classic personal access token with `repo` and
`read:user` scope, save it as a repository secret named `PROFILE_TOKEN`, and rerun
the workflow. The script picks it up automatically.
