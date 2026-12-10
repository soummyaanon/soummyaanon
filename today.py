import datetime
import json
import os
from html import escape
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageFilter, ImageOps
from dateutil import relativedelta

USER_NAME = os.environ.get("USER_NAME", "soummyaanon")
TOKEN = os.environ["ACCESS_TOKEN"]
START_DATE = datetime.datetime(2021, 9, 28)
ROOT = Path(__file__).parent
CACHE_FILE = ROOT / "cache" / "loc.json"
LINE_WIDTH = 58
API = "https://api.github.com/graphql"
ART_FILE = ROOT / "ascii_art.txt"
ART_COLS, ART_ROWS = 68, 50
ART_CELL_W, ART_CELL_H = 5.4, 10
ART_FONT_SIZE = 9
ART_RAMP = " .:-=+*#%@"
ART_GAMMA = 0.75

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
        "add": "#3fb950", "del": "#f85149", "cc": "#616e7f",
    },
    "light_mode.svg": {
        "bg": "#f6f8fa", "text": "#24292f", "key": "#953800", "value": "#0a3069",
        "add": "#1a7f37", "del": "#cf222e", "cc": "#c2cfde",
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
        img = Image.open(BytesIO(response.content)).convert("L")
    except (requests.RequestException, OSError) as error:
        print(f"Avatar fetch failed, keeping previous art: {error}")
        return ART_FILE.read_text().splitlines()
    width, height = img.size
    crop_width = min(width, int(height * ART_COLS * ART_CELL_W / (ART_ROWS * ART_CELL_H)))
    left = (width - crop_width) // 2
    img = img.crop((left, 0, left + crop_width, height))
    img = ImageOps.autocontrast(img, cutoff=2)
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=160, threshold=2))
    img = img.resize((ART_COLS, ART_ROWS), Image.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)
    img = img.point(lambda v: round(255 * (v / 255) ** ART_GAMMA))
    lines = [
        "".join(ART_RAMP[img.getpixel((x, y)) * len(ART_RAMP) // 256] for x in range(ART_COLS))
        for y in range(ART_ROWS)
    ]
    ART_FILE.write_text("\n".join(lines) + "\n")
    return lines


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
        "</style>",
        f'<rect width="{width}px" height="{height}px" fill="{theme["bg"]}" rx="15"/>',
        f'<text x="15" y="20" fill="{theme["text"]}" font-size="{ART_FONT_SIZE}px" font-weight="bold" class="ascii">',
    ]
    for i, line in enumerate(art):
        out.append(f'<tspan x="15" y="{20 + ART_CELL_H * i:g}">{escape(line)}</tspan>')
    out.append("</text>")
    out.append(f'<text x="390" y="30" fill="{theme["text"]}">')

    y = 30
    for item in PROFILE:
        kind = item[0]
        if kind == "header":
            out.append(f'<tspan x="390" y="{y}">{header_line(item[1])}</tspan>')
        elif kind == "row":
            value = item[2].format(uptime=stats["uptime"])
            out.append(f'<tspan x="390" y="{y}">{row_line(item[1], value)}</tspan>')
        elif kind == "blank":
            out.append(f'<tspan x="390" y="{y}" class="cc">. </tspan>')
        elif kind == "stats":
            for line in stats_lines(stats):
                out.append(f'<tspan x="390" y="{y}">{line}</tspan>')
                y += 20
            continue
        y += 20
    out.append("</text>")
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
