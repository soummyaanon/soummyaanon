import datetime
import json
import os
from html import escape
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from dateutil import relativedelta

USER_NAME = os.environ.get("USER_NAME", "soummyaanon")
TOKEN = os.environ["ACCESS_TOKEN"]
START_DATE = datetime.datetime(2021, 9, 28)
ROOT = Path(__file__).parent
CACHE_FILE = ROOT / "cache" / "loc.json"
LINE_WIDTH = 58
API = "https://api.github.com/graphql"
ART_FILE = ROOT / "ascii_art.json"
ART_COLS, ART_ROWS = 86, 61
ART_CELL_W, ART_CELL_H = 4.2, 8
ART_FONT_SIZE = 7
ART_RAMP = "+*#%@@"
ART_GAMMA = 0.75
ART_SATURATION = 1.15
ART_BRIGHTNESS = 1.25
ART_COLOR_STEP = 8
ART_X, ART_Y = 15, 20
BAYER_4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
DITHER_PIXEL = 3
REVEAL_STEP = 0.07
TEXT_START = 1.0
TEXT_STEP = 0.05

PROFILE = [
    ("header", "soumya@panda"),
    ("row", ["OS"], "macOS, Linux"),
    ("row", ["Uptime"], "{uptime}"),
    ("row", ["Host"], "Bixai.dev"),
    ("row", ["Kernel"], "AI Engineer & Founder"),
    ("row", ["IDE"], "VSCode, Cursor, Claude Code"),
    ("blank",),
    ("row", ["Languages", "Programming"], "TypeScript, JavaScript, Python"),
    ("row", ["Languages", "Computer"], "HTML, CSS, JSON, YAML, Markdown"),
    ("row", ["Languages", "Real"], "English, Hindi, Odia"),
    ("blank",),
    ("row", ["Hobbies", "Software"], "Agentic Automation, Healthcare AI"),
    ("row", ["Hobbies", "Building"], "AI Agents, Developer Tools"),
    ("gap",),
    ("header", "- Contact"),
    ("row", ["Website"], "soumyapanda.dev"),
    ("row", ["LinkedIn"], "soumyapanda12"),
    ("row", ["X"], "SoumyapX"),
    ("row", ["GitHub"], "soummyaanon"),
    ("gap",),
    ("header", "- GitHub Stats"),
    ("stats",),
]

THEMES = {
    "dark_mode.svg": {
        "bg": "#161b22", "text": "#c9d1d9", "key": "#ffa657", "value": "#a5d6ff",
        "add": "#3fb950", "del": "#f85149", "cc": "#616e7f", "art_shade": 1.3,
    },
    "light_mode.svg": {
        "bg": "#f6f8fa", "text": "#24292f", "key": "#953800", "value": "#0a3069",
        "add": "#1a7f37", "del": "#cf222e", "cc": "#c2cfde", "art_shade": 1.3,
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


def avatar_art(avatar_url):
    try:
        response = requests.get(avatar_url, timeout=60)
        response.raise_for_status()
        source = Image.open(BytesIO(response.content)).convert("RGB")
    except (requests.RequestException, OSError) as error:
        print(f"Avatar fetch failed, keeping previous art: {error}")
        return json.loads(ART_FILE.read_text())
    width, height = source.size
    crop_width = min(width, int(height * ART_COLS * ART_CELL_W / (ART_ROWS * ART_CELL_H)))
    left = (width - crop_width) // 2
    source = source.crop((left, 0, left + crop_width, height))

    gray = ImageOps.autocontrast(source.convert("L"), cutoff=2)
    gray = gray.filter(ImageFilter.UnsharpMask(radius=2, percent=160, threshold=2))
    gray = gray.resize((ART_COLS, ART_ROWS), Image.LANCZOS)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = gray.point(lambda v: round(255 * (v / 255) ** ART_GAMMA))

    color = ImageOps.autocontrast(source, cutoff=1, preserve_tone=True)
    color = ImageEnhance.Color(color).enhance(ART_SATURATION)
    color = ImageEnhance.Brightness(color).enhance(ART_BRIGHTNESS)
    color = color.resize((ART_COLS, ART_ROWS), Image.LANCZOS)

    def quantize(channel):
        return min(255, round(channel / ART_COLOR_STEP) * ART_COLOR_STEP)

    levels = len(ART_RAMP) - 1
    values = [[gray.getpixel((x, y)) / 255 * levels for x in range(ART_COLS)] for y in range(ART_ROWS)]
    indices = [[0] * ART_COLS for _ in range(ART_ROWS)]
    for y in range(ART_ROWS):
        for x in range(ART_COLS):
            level = min(levels, max(0, round(values[y][x])))
            indices[y][x] = level
            error = values[y][x] - level
            for dx, dy, weight in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < ART_COLS and ny < ART_ROWS:
                    values[ny][nx] += error * weight / 16

    art = {"lines": [], "colors": []}
    for y in range(ART_ROWS):
        art["lines"].append("".join(ART_RAMP[indices[y][x]] for x in range(ART_COLS)))
        art["colors"].append(["#%02x%02x%02x" % tuple(quantize(c) for c in color.getpixel((x, y))) for x in range(ART_COLS)])
    ART_FILE.write_text(json.dumps(art) + "\n")
    return art


def shade(hex_color, factor):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(min(255, round(c * factor)) for c in (r, g, b))


def art_line(line, colors, factor):
    parts, run_color, run = [], None, ""
    for char, hex_color in zip(line, colors):
        cell_color = None if char == " " else shade(hex_color, factor)
        if cell_color != run_color and run:
            parts.append(f'<tspan fill="{run_color}">{escape(run)}</tspan>' if run_color else escape(run))
            run = ""
        if char != " " or not run:
            run_color = cell_color
        run += char
    if run:
        parts.append(f'<tspan fill="{run_color}">{escape(run)}</tspan>' if run_color else escape(run))
    return "".join(parts)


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


def tspan(text, cls=None):
    attr = f' class="{cls}"' if cls else ""
    return f"<tspan{attr}>{escape(text)}</tspan>"


def dots(length):
    if length <= 0:
        return " "
    if length <= 2:
        return " " * length
    return " " + "." * (length - 2) + " "


def row_line(keys, value):
    key_text = ".".join(keys)
    pad = LINE_WIDTH - len(". ") - len(key_text) - 1 - len(value)
    parts = [tspan(". ", "cc")]
    for i, key in enumerate(keys):
        if i:
            parts.append(".")
        parts.append(tspan(key, "key"))
    parts.append(":")
    parts.append(tspan(dots(pad), "cc"))
    parts.append(tspan(value, "value"))
    return "".join(parts)


def header_line(label):
    return f"{escape(label)} -" + "—" * (LINE_WIDTH - len(label) - 5) + "-—-"


def segment(key, value, width):
    pad = width - len(key) - 1 - len(value)
    return [tspan(key, "key"), ":", tspan(dots(pad), "cc"), tspan(value, "value")]


def stats_lines(stats):
    first = [tspan(". ", "cc")]
    first += segment("Repos", stats["repos"], 12)
    first += [" {", tspan("Contributed", "key"), ": ", tspan(stats["contributed"], "value"), "}"]
    used = 2 + 12 + 2 + len("Contributed") + 2 + len(stats["contributed"]) + 1
    first += [" | "] + segment("Stars", stats["stars"], LINE_WIDTH - used - 3)

    second = [tspan(". ", "cc")]
    second += segment("Commits", stats["commits"], 30)
    second += [" | "] + segment("Followers", stats["followers"], LINE_WIDTH - 2 - 30 - 3)

    third = [tspan(". ", "cc")]
    loc_tail = f" ( {stats['loc_add']}++, {stats['loc_del']}-- )"
    third += segment("Lines of Code", stats["loc"], LINE_WIDTH - 2 - len(loc_tail))
    third += [" ( ", tspan(stats["loc_add"] + "++", "addColor"), ", ", tspan(stats["loc_del"] + "--", "delColor"), " )"]
    return ["".join(first), "".join(second), "".join(third)]


def render(theme, art, stats):
    width, height = 985, 530
    out = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        f'<svg xmlns="http://www.w3.org/2000/svg" font-family="ConsolasFallback,Consolas,monospace" width="{width}px" height="{height}px" font-size="16px">',
        "<style>",
        "@font-face {",
        "src: local('Consolas'), local('Consolas Bold');",
        "font-family: 'ConsolasFallback';",
        "font-display: swap;",
        "-webkit-size-adjust: 109%;",
        "size-adjust: 109%;",
        "}",
        f".key {{fill: {theme['key']};}}",
        f".value {{fill: {theme['value']};}}",
        f".addColor {{fill: {theme['add']};}}",
        f".delColor {{fill: {theme['del']};}}",
        f".cc {{fill: {theme['cc']};}}",
        "text, tspan {white-space: pre;}",
        "@keyframes show {from {opacity: 0;} to {opacity: 1;}}",
        "@keyframes rise {from {opacity: 0; transform: translateX(-6px);} to {opacity: 1; transform: none;}}",
        "@keyframes sweep {0% {transform: translateY(-60px); opacity: 0;} 8% {opacity: 1;} 60% {transform: translateY(520px); opacity: 1;} 61%, 100% {transform: translateY(520px); opacity: 0;}}",
        "@keyframes blink {0%, 49% {opacity: 1;} 50%, 100% {opacity: 0;}}",
        ".dither {opacity: 0; animation: show 0.01s steps(1) forwards;}",
        ".line {opacity: 0; animation: rise 0.35s ease-out forwards;}",
        ".beam {animation: sweep 6s cubic-bezier(0.4, 0, 0.2, 1) 0.3s infinite;}",
        ".cursor {animation: blink 1.1s steps(1) infinite;}",
        "@media (prefers-reduced-motion: reduce) {.dither, .line {animation: none; opacity: 1;} .beam {display: none;} .cursor {animation: none;}}",
        "</style>",
        f'<rect width="{width}px" height="{height}px" fill="{theme["bg"]}" rx="15"/>',
    ]
    panel_w, panel_h = ART_COLS * ART_CELL_W + 14, ART_ROWS * ART_CELL_H + 12
    tile = DITHER_PIXEL * 4
    out.append("<defs>")
    for row in range(4):
        for col in range(4):
            level = BAYER_4[row][col]
            out.append(
                f'<pattern id="bayer{level}" width="{tile}" height="{tile}" patternUnits="userSpaceOnUse">'
                f'<rect x="{col * DITHER_PIXEL}" y="{row * DITHER_PIXEL}" width="{DITHER_PIXEL}" height="{DITHER_PIXEL}" fill="#fff"/></pattern>'
            )
    out.append('<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000"/></pattern>')
    out.append('<linearGradient id="beamFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a5d6ff" stop-opacity="0"/><stop offset="0.85" stop-color="#a5d6ff" stop-opacity="0.22"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.55"/></linearGradient>')
    out.append(f'<clipPath id="panelClip"><rect x="8" y="10" width="{panel_w:g}" height="{panel_h:g}" rx="10"/></clipPath>')
    out.append('<mask id="reveal">')
    for level in range(16):
        out.append(f'<rect class="dither" style="animation-delay: {level * REVEAL_STEP:.2f}s" width="{width}" height="{height}" fill="url(#bayer{level})"/>')
    out.append("</mask>")
    out.append("</defs>")
    out.append(f'<rect x="8" y="10" width="{panel_w:g}" height="{panel_h:g}" fill="#161b22" rx="10"/>')
    out.append('<g clip-path="url(#panelClip)">')
    out.append('<g mask="url(#reveal)">')
    out.append(f'<text x="{ART_X}" y="{ART_Y}" fill="{theme["text"]}" font-size="{ART_FONT_SIZE}px" font-weight="bold" class="ascii">')
    for i, (line, colors) in enumerate(zip(art["lines"], art["colors"])):
        out.append(f'<tspan x="{ART_X}" y="{ART_Y + ART_CELL_H * i:g}">{art_line(line, colors, theme["art_shade"])}</tspan>')
    out.append("</text>")
    out.append("</g>")
    out.append(f'<rect x="8" y="10" width="{panel_w:g}" height="{panel_h:g}" fill="url(#scan)" opacity="0.35"/>')
    out.append(f'<rect class="beam" x="8" y="0" width="{panel_w:g}" height="60" fill="url(#beamFill)"/>')
    out.append("</g>")

    lines = []

    y = 30
    for item in PROFILE:
        kind = item[0]
        if kind == "header":
            lines.append((y, header_line(item[1]), ""))
        elif kind == "row":
            value = item[2].format(uptime=stats["uptime"])
            lines.append((y, row_line(item[1], value), ""))
        elif kind == "blank":
            lines.append((y, ". ", "cc"))
        elif kind == "stats":
            for line in stats_lines(stats):
                lines.append((y, line, ""))
                y += 20
            continue
        y += 20
    lines.append((y, f'<tspan class="key">soumya@panda</tspan>:<tspan class="value">~</tspan>$ <tspan class="cursor">\u2588</tspan>', ""))
    for index, (line_y, content, cls) in enumerate(lines):
        extra = f" {cls}" if cls else ""
        out.append(
            f'<text class="line{extra}" style="animation-delay: {TEXT_START + index * TEXT_STEP:.2f}s" '
            f'x="390" y="{line_y}" fill="{theme["text"]}">{content}</text>'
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
