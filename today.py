import datetime
import json
import os
from html import escape
from io import BytesIO
from itertools import groupby
from pathlib import Path

import requests
from PIL import Image, ImageFilter, ImageOps
from dateutil import relativedelta

USER_NAME = os.environ.get("USER_NAME", "soummyaanon")
TOKEN = os.environ["ACCESS_TOKEN"]
START_DATE = datetime.datetime(2021, 9, 28)
ROOT = Path(__file__).parent
CACHE_FILE = ROOT / "cache" / "loc.json"
API = "https://api.github.com/graphql"
ART_FILE = ROOT / "art.json"
ART_COLS, ART_ROWS = 124, 166
ART_PIXEL = 3
ART_STYLE_FILE = ROOT / "art_style.txt"
ART_DEFAULT_STYLE = "violet"
ART_BG, ART_WHITE, ART_AMBER = "#0d1117", "#e6edf3", "#ffb054"
ART_VIOLET_RAMP = [ART_BG, "#403080", "#9676f0", "#ece4ff"]
ART_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
ART_X, ART_Y = 16, 16
CARD_W, CARD_H = 985, 530
TEXT_X, VALUE_X, TEXT_RIGHT = 416, 536, 961
FONT_SIZE, LINE_HEIGHT, SECTION_GAP = 15, 18, 9
FIRST_BASELINE = 40
BAYER_4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
HALFTONE_8 = [
    [24, 10, 12, 26, 35, 47, 49, 37], [8, 0, 2, 14, 45, 59, 61, 51], [22, 6, 4, 16, 43, 57, 63, 53], [30, 20, 18, 28, 33, 41, 55, 39],
    [34, 46, 48, 36, 25, 11, 13, 27], [44, 58, 60, 50, 9, 1, 3, 15], [42, 56, 62, 52, 23, 7, 5, 17], [32, 40, 54, 38, 31, 21, 19, 29],
]
FLOYD_STEINBERG = (16, ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)))
ATKINSON = (8, ((1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1), (1, 1, 1), (0, 2, 1)))
# name -> (method, argument, palette). Pick one in art_style.txt.
ART_STYLES = {
    "fs-mono": ("diffuse", FLOYD_STEINBERG, [ART_BG, ART_WHITE]),
    "atkinson": ("diffuse", ATKINSON, [ART_BG, ART_WHITE]),
    "bayer-mono": ("ordered", BAYER_4, [ART_BG, ART_WHITE]),
    "halftone": ("ordered", HALFTONE_8, [ART_BG, ART_WHITE]),
    "violet": ("ordered", BAYER_4, ART_VIOLET_RAMP),
    "amber": ("diffuse", ATKINSON, [ART_BG, ART_AMBER]),
    "colour": ("colour", BAYER_4, None),
}
DITHER_PIXEL = 3
REVEAL_STEP = 0.035
TEXT_START = 0.45
TEXT_STEP = 0.025
BEAM_H = 70

PROFILE = [
    ("title",),
    ("row", "sys", "OS", "macOS, Linux"),
    ("row", "sys", "Uptime", "{uptime}"),
    ("row", "sys", "Host", "Bixai.dev"),
    ("row", "sys", "Kernel", "AI Engineer & Founder"),
    ("row", "sys", "IDE", "VSCode, Cursor, Claude Code"),
    ("section", "Stack"),
    ("row", "lang", "Languages", "TypeScript, JavaScript, Python, Go"),
    ("row", "lang", "Frontend", "Next.js, React, Tailwind CSS, shadcn/ui"),
    ("row", "lang", "Backend", "Node.js, PostgreSQL, MongoDB, Prisma"),
    ("row", "lang", "AI & Tools", "OpenAI SDK, Anthropic SDK, Git, Vercel"),
    ("row", "lang", "Speaks", "English, Hindi, Odia"),
    ("section", "Hobbies"),
    ("row", "hobby", "Software", "Agentic Automation, Healthcare AI"),
    ("row", "hobby", "Building", "AI Agents, Developer Tools"),
    ("section", "Contact"),
    ("row", "contact", "Website", "soumyapanda.dev"),
    ("row", "contact", "LinkedIn", "soumyapanda12"),
    ("row", "contact", "X", "SoumyapX"),
    ("row", "contact", "GitHub", "soummyaanon"),
    ("section", "GitHub Stats"),
    ("stats",),
]

THEMES = {
    "dark_mode.svg": {
        "bg": "#161b22", "border": "#30363d", "text": "#e6edf3", "muted": "#8b949e", "rule": "#30363d",
        "sys": "#79c0ff", "lang": "#d2a8ff", "hobby": "#7ee787", "contact": "#ffa657",
        "add": "#3fb950", "del": "#f85149", "prompt": "#7ee787",
    },
    "light_mode.svg": {
        "bg": "#f6f8fa", "border": "#d0d7de", "text": "#1f2328", "muted": "#656d76", "rule": "#d0d7de",
        "sys": "#0550ae", "lang": "#8250df", "hobby": "#116329", "contact": "#953800",
        "add": "#1a7f37", "del": "#cf222e", "prompt": "#116329",
    },
}


def gql(query, variables):
    response = requests.post(
        API,
        json={"query": query, "variables": variables},
        headers={"Authorization": f"bearer {TOKEN}"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


def uptime():
    diff = relativedelta.relativedelta(datetime.datetime.today(), START_DATE)
    plural = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"
    return f"{plural(diff.years, 'year')}, {plural(diff.months, 'month')}, {plural(diff.days, 'day')}"


def user_info():
    data = gql(
        """
        query($login: String!) {
          user(login: $login) {
            id
            createdAt
            followers { totalCount }
            avatarUrl(size: 460)
          }
        }""",
        {"login": USER_NAME},
    )["user"]
    return data["id"], data["createdAt"], data["followers"]["totalCount"], data["avatarUrl"]


def art_style():
    name = os.environ.get("ART_STYLE", "").strip()
    if not name and ART_STYLE_FILE.exists():
        name = ART_STYLE_FILE.read_text().strip()
    if name not in ART_STYLES:
        if name:
            print(f"Unknown art style {name!r}, using {ART_DEFAULT_STYLE}. Choose from: {', '.join(ART_STYLES)}")
        name = ART_DEFAULT_STYLE
    return name


def threshold(matrix, x, y):
    size = len(matrix)
    return (matrix[y % size][x % size] + 0.5) / (size * size)


def dither_diffuse(values, kernel):
    """Error diffusion to two tones: each pixel's rounding error is pushed onto its neighbours."""
    divisor, offsets = kernel
    values = [row[:] for row in values]
    grid = []
    for y in range(ART_ROWS):
        row = []
        for x in range(ART_COLS):
            tone = 1 if values[y][x] >= 0.5 else 0
            row.append(tone)
            error = values[y][x] - tone
            for dx, dy, weight in offsets:
                nx, ny = x + dx, y + dy
                if 0 <= nx < ART_COLS and ny < ART_ROWS:
                    values[ny][nx] += error * weight / divisor
        grid.append(row)
    return grid


def dither_ordered(values, matrix, tones):
    """Ordered dither: each pixel picks the tone below or above its brightness by matrix position."""
    top = tones - 1
    grid = []
    for y in range(ART_ROWS):
        row = []
        for x in range(ART_COLS):
            value = min(1.0, max(0.0, values[y][x])) * top
            low = int(value)
            row.append(min(top, low + (value - low > threshold(matrix, x, y))))
        grid.append(row)
    return grid


def dither_colour(image, matrix, steps=3):
    """Ordered dither per RGB channel; the palette is whichever colours end up used."""
    palette, grid = [ART_BG], []
    for y in range(ART_ROWS):
        row = []
        for x in range(ART_COLS):
            channels = []
            for channel in image.getpixel((x, y)):
                value = channel / 255 * (steps - 1)
                low = int(value)
                level = min(steps - 1, low + (value - low > threshold(matrix, x, y)))
                channels.append(round(level / (steps - 1) * 255))
            colour = "#%02x%02x%02x" % tuple(channels)
            if colour == "#000000":
                colour = ART_BG
            if colour not in palette:
                palette.append(colour)
            row.append(palette.index(colour))
        grid.append(row)
    return palette, grid


def avatar_art(avatar_url):
    style = art_style()
    try:
        response = requests.get(avatar_url, timeout=60)
        response.raise_for_status()
        source = Image.open(BytesIO(response.content)).convert("RGB")
    except (requests.RequestException, OSError) as error:
        print(f"Avatar fetch failed, keeping previous art: {error}")
        return json.loads(ART_FILE.read_text())
    width, height = source.size
    crop_width = min(width, int(height * ART_COLS / ART_ROWS))
    left = (width - crop_width) // 2
    source = source.crop((left, 0, left + crop_width, height))

    image = ImageOps.autocontrast(source, cutoff=1, preserve_tone=True)
    image = image.filter(ImageFilter.UnsharpMask(radius=2, percent=140, threshold=2))
    image = image.resize((ART_COLS, ART_ROWS), Image.Resampling.LANCZOS)
    gray = ImageOps.autocontrast(image.convert("L"), cutoff=2)
    values = [[gray.getpixel((x, y)) / 255 for x in range(ART_COLS)] for y in range(ART_ROWS)]

    method, argument, palette = ART_STYLES[style]
    if method == "diffuse":
        grid = dither_diffuse(values, argument)
    elif method == "ordered":
        grid = dither_ordered(values, argument, len(palette))
    else:
        palette, grid = dither_colour(image, argument)
    # One digit per pixel, so a style can use at most len(ART_DIGITS) colours.
    rows = ["".join(ART_DIGITS[index] for index in row) for row in grid]
    art = {"style": style, "palette": palette, "rows": rows}
    ART_FILE.write_text(json.dumps(art) + "\n")
    return art


def luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def art_paths(art):
    """Return the panel background colour and one run-length path per other colour."""
    background = min(range(len(art["palette"])), key=lambda i: luminance(art["palette"][i]))
    runs = {}
    for y, row in enumerate(art["rows"]):
        for digit, group in groupby(enumerate(row), key=lambda cell: cell[1]):
            cells = list(group)
            index = ART_DIGITS.index(digit)
            if index != background:
                runs.setdefault(index, []).append(f"M{cells[0][0]} {y}h{len(cells)}v1h-{len(cells)}z")
    paths = [f'<path fill="{art["palette"][index]}" d="{"".join(parts)}"/>' for index, parts in sorted(runs.items())]
    return art["palette"][background], paths


def repositories(affiliations):
    query = """
    query($login: String!, $aff: [RepositoryAffiliation], $cursor: String) {
      user(login: $login) {
        repositories(first: 100, after: $cursor, ownerAffiliations: $aff, privacy: PUBLIC) {
          totalCount
          nodes {
            nameWithOwner
            stargazerCount
            defaultBranchRef { target { oid } }
          }
          pageInfo { endCursor hasNextPage }
        }
      }
    }"""
    nodes, cursor, total = [], None, 0
    while True:
        page = gql(query, {"login": USER_NAME, "aff": affiliations, "cursor": cursor})["user"]["repositories"]
        total = page["totalCount"]
        nodes.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return total, nodes
        cursor = page["pageInfo"]["endCursor"]


def total_commits(created_at):
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
        }
      }
    }"""
    start = datetime.datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    now = datetime.datetime.now(datetime.timezone.utc)
    total = 0
    while start < now:
        end = min(start + datetime.timedelta(days=365), now)
        collection = gql(query, {"login": USER_NAME, "from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]
        total += collection["totalCommitContributions"]
        start = end
    return total


def repo_loc(name_with_owner, author_id):
    owner, name = name_with_owner.split("/")
    query = """
    query($owner: String!, $name: String!, $author: ID!, $cursor: String) {
      repository(owner: $owner, name: $name) {
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 100, after: $cursor, author: {id: $author}) {
                nodes { additions deletions }
                pageInfo { endCursor hasNextPage }
              }
            }
          }
        }
      }
    }"""
    additions = deletions = commits = 0
    cursor = None
    while True:
        repo = gql(query, {"owner": owner, "name": name, "author": author_id, "cursor": cursor})["repository"]
        if not repo or not repo["defaultBranchRef"]:
            return additions, deletions, commits
        history = repo["defaultBranchRef"]["target"]["history"]
        for node in history["nodes"]:
            additions += node["additions"]
            deletions += node["deletions"]
            commits += 1
        if not history["pageInfo"]["hasNextPage"]:
            return additions, deletions, commits
        cursor = history["pageInfo"]["endCursor"]


def lines_of_code(repos, author_id):
    cache = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {}
    fresh = {}
    for repo in repos:
        name = repo["nameWithOwner"]
        head = (repo["defaultBranchRef"] or {}).get("target", {}).get("oid")
        cached = cache.get(name)
        if cached and cached["head"] == head:
            fresh[name] = cached
            continue
        additions, deletions, commits = repo_loc(name, author_id) if head else (0, 0, 0)
        fresh[name] = {"head": head, "additions": additions, "deletions": deletions, "commits": commits}
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
    additions = sum(r["additions"] for r in fresh.values())
    deletions = sum(r["deletions"] for r in fresh.values())
    return additions, deletions


def fmt(n):
    return f"{n:,}"


def tspan(text, cls=None, x=None):
    attrs = (f' x="{x}"' if x is not None else "") + (f' class="{cls}"' if cls else "")
    return f"<tspan{attrs}>{escape(text)}</tspan>"


def row_line(key, parts):
    """A key in the muted colour, then the value parts starting at the value column."""
    out = [tspan(key, "muted")]
    for i, (text, cls) in enumerate(parts):
        out.append(tspan(text, cls, VALUE_X if i == 0 else None))
    return "".join(out)


def stats_rows(stats):
    sep = ("  \u00b7  ", "muted")
    return [
        ("Repos", [(stats["repos"], None), sep, ("contributed ", "muted"), (stats["contributed"], None), sep, ("stars ", "muted"), (stats["stars"], None)]),
        ("Commits", [(stats["commits"], None), sep, ("followers ", "muted"), (stats["followers"], None)]),
        ("Lines", [(stats["loc"], None), ("   ", None), ("+" + stats["loc_add"], "add"), ("  ", None), ("\u2212" + stats["loc_del"], "del")]),
    ]


def render(theme, art, stats):
    panel_w, panel_h = ART_COLS * ART_PIXEL, ART_ROWS * ART_PIXEL
    panel_bg, paths = art_paths(art)
    out = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        f'<svg xmlns="http://www.w3.org/2000/svg" font-family="ConsolasFallback,ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" width="{CARD_W}px" height="{CARD_H}px" font-size="{FONT_SIZE}px">',
        "<style>",
        "@font-face {",
        "src: local('Consolas'), local('Consolas Bold');",
        "font-family: 'ConsolasFallback';",
        "font-display: swap;",
        "-webkit-size-adjust: 109%;",
        "size-adjust: 109%;",
        "}",
    ]
    for cls in ("muted", "sys", "lang", "hobby", "contact", "add", "del", "prompt"):
        out.append(f".{cls} {{fill: {theme[cls]};}}")
    out += [
        ".title {font-weight: bold;}",
        ".section {font-size: 11px; letter-spacing: 1.5px;}",
        "text, tspan {white-space: pre;}",
        "@keyframes show {from {opacity: 0;} to {opacity: 1;}}",
        "@keyframes rise {from {opacity: 0; transform: translateX(-6px);} to {opacity: 1; transform: none;}}",
        f"@keyframes sweep {{0% {{transform: translateY(-{BEAM_H}px); opacity: 0;}} 6% {{opacity: 1;}} 62% {{opacity: 1;}} 70%, 100% {{transform: translateY({CARD_H}px); opacity: 0;}}}}",
        "@keyframes blink {0%, 49% {opacity: 1;} 50%, 100% {opacity: 0;}}",
        ".dither {opacity: 0; animation: show 0.01s steps(1) forwards;}",
        ".line {opacity: 0; animation: rise 0.35s ease-out forwards;}",
        ".beam {opacity: 0; animation: sweep 2.2s linear 0.1s infinite;}",
        ".cursor {animation: blink 1.1s steps(1) infinite;}",
        "@media (prefers-reduced-motion: reduce) {.dither, .line {animation: none; opacity: 1;} .beam {display: none;} .cursor {animation: none;}}",
        "</style>",
        f'<rect x="0.5" y="0.5" width="{CARD_W - 1}" height="{CARD_H - 1}" fill="{theme["bg"]}" stroke="{theme["border"]}" rx="14"/>',
    ]
    tile = DITHER_PIXEL * 4
    out.append("<defs>")
    for row in range(4):
        for col in range(4):
            level = BAYER_4[row][col]
            out.append(
                f'<pattern id="bayer{level}" width="{tile}" height="{tile}" patternUnits="userSpaceOnUse">'
                f'<rect x="{col * DITHER_PIXEL}" y="{row * DITHER_PIXEL}" width="{DITHER_PIXEL}" height="{DITHER_PIXEL}" fill="#fff"/></pattern>'
            )
    out.append('<linearGradient id="beamFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity="0"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.35"/></linearGradient>')
    out.append(f'<clipPath id="panelClip"><rect x="{ART_X}" y="{ART_Y}" width="{panel_w}" height="{panel_h}" rx="9"/></clipPath>')
    out.append('<mask id="reveal">')
    for level in range(16):
        out.append(f'<rect class="dither" style="animation-delay: {level * REVEAL_STEP:.2f}s" width="{CARD_W}" height="{CARD_H}" fill="url(#bayer{level})"/>')
    # A solid cover once the reveal finishes, so pattern seams never show through the art.
    out.append(f'<rect class="dither" style="animation-delay: {16 * REVEAL_STEP:.2f}s" width="{CARD_W}" height="{CARD_H}" fill="#fff"/>')
    out.append("</mask>")
    out.append("</defs>")
    out.append('<g clip-path="url(#panelClip)">')
    out.append(f'<rect x="{ART_X}" y="{ART_Y}" width="{panel_w}" height="{panel_h}" fill="{panel_bg}"/>')
    out.append(f'<g mask="url(#reveal)"><g transform="translate({ART_X} {ART_Y}) scale({ART_PIXEL})" shape-rendering="crispEdges">')
    out.extend(paths)
    out.append("</g></g>")
    # The scan beam: a soft glow, a band of dither pixels trailing it, and a bright leading edge.
    out.append(
        f'<g class="beam"><rect x="{ART_X}" y="0" width="{panel_w}" height="{BEAM_H}" fill="url(#beamFill)"/>'
        f'<rect x="{ART_X}" y="{BEAM_H - 36}" width="{panel_w}" height="36" fill="url(#bayer5)" opacity="0.45"/>'
        f'<rect x="{ART_X}" y="{BEAM_H - 2}" width="{panel_w}" height="2" fill="#fff" opacity="0.85"/></g>'
    )
    out.append("</g>")

    lines = []
    y = FIRST_BASELINE
    for item in PROFILE:
        kind = item[0]
        if kind == "title":
            lines.append((y, f'<tspan class="title">soumya</tspan><tspan class="muted">@</tspan><tspan class="title">panda</tspan>', None))
        elif kind == "section":
            y += SECTION_GAP
            label = item[1].upper()
            rule_x = TEXT_X + len(label) * 8.2 + 10
            lines.append((y, tspan(label, "section muted"), f'<line x1="{rule_x:g}" y1="{y - 4}" x2="{TEXT_RIGHT}" y2="{y - 4}" stroke="{theme["rule"]}"/>'))
        elif kind == "row":
            lines.append((y, row_line(item[2], [(item[3].format(uptime=stats["uptime"]), item[1])]), None))
        elif kind == "stats":
            for key, parts in stats_rows(stats):
                lines.append((y, row_line(key, parts), None))
                y += LINE_HEIGHT
            continue
        y += LINE_HEIGHT
    y += SECTION_GAP
    lines.append((y, '<tspan class="prompt">\u276f</tspan> <tspan class="muted">~</tspan> <tspan class="cursor">\u2588</tspan>', None))
    for index, (line_y, content, extra) in enumerate(lines):
        out.append(
            f'<g class="line" style="animation-delay: {TEXT_START + index * TEXT_STEP:.2f}s">'
            f'<text x="{TEXT_X}" y="{line_y}" fill="{theme["text"]}">{content}</text>{extra or ""}</g>'
        )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    author_id, created_at, followers, avatar_url = user_info()
    owned_count, owned = repositories(["OWNER"])
    contributed_count, contributed = repositories(["OWNER", "COLLABORATOR", "ORGANIZATION_MEMBER"])
    loc_add, loc_del = lines_of_code(contributed, author_id)
    stats = {
        "uptime": uptime(),
        "repos": fmt(owned_count),
        "contributed": fmt(contributed_count),
        "stars": fmt(sum(r["stargazerCount"] for r in owned)),
        "commits": fmt(total_commits(created_at)),
        "followers": fmt(followers),
        "loc": fmt(loc_add - loc_del),
        "loc_add": fmt(loc_add),
        "loc_del": fmt(loc_del),
    }
    art = avatar_art(avatar_url)
    for filename, theme in THEMES.items():
        (ROOT / filename).write_text(render(theme, art, stats))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
