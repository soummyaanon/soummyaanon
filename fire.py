"""Render the looping ASCII fire at the bottom of the README.

Run `python fire.py` after changing a setting; it only needs the standard library.
"""
import random
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent

WIDTH = 985  # same as the profile card
COLS, ROWS = 149, 20
CELL_W, CELL_H = WIDTH / COLS, 11
FRAMES = 48
FPS = 12
SEED = 7

GLYPHS = " .:^*xsS#$"
COOLING = 0.09
EMBER_WIDTH = 6
EMBER_STEPS = 12  # steps an ember takes to flare or fade; low values give bands, not tongues

# Coolest (flame tips) to hottest (base).
THEMES = {
    "fire_dark.svg": ["#a16207", "#d99a06", "#facc15", "#fde047", "#fef9c3"],
    "fire_light.svg": ["#f5c842", "#eab308", "#e0a100", "#cf8a00", "#b87400"],
}


def simulate():
    """Return FRAMES grids of heat (0..1) that loop without a visible seam.

    Heat climbs exactly one row per step, so a grid depends only on the last ROWS
    steps. Replaying the same FRAMES steps of noise therefore makes it periodic.
    """
    rng = random.Random(SEED)
    embers = [[rng.random() for _ in range(COLS // EMBER_WIDTH + 2)] for _ in range(FRAMES // EMBER_STEPS)]
    flicker = [[rng.random() * 0.25 for _ in range(COLS)] for _ in range(FRAMES)]
    cooling = [[[rng.random() * COOLING for _ in range(COLS)] for _ in range(ROWS)] for _ in range(FRAMES)]
    drift = [[[rng.choice((-1, 0, 0, 1)) for _ in range(COLS)] for _ in range(ROWS)] for _ in range(FRAMES)]

    def ember(step, x):
        t, u = step / EMBER_STEPS, x / EMBER_WIDTH
        t0, u0 = int(t), int(u)
        ft, fu = t - t0, u - u0
        now, then = embers[t0 % len(embers)], embers[(t0 + 1) % len(embers)]
        a = now[u0] * (1 - fu) + now[u0 + 1] * fu
        b = then[u0] * (1 - fu) + then[u0 + 1] * fu
        glow = a * (1 - ft) + b * ft
        return min(1.0, 0.3 + 1.1 * glow * glow + flicker[step][x])

    grid = [[0.0] * COLS for _ in range(ROWS)]
    frames = []
    for tick in range(ROWS + FRAMES):
        step = tick % FRAMES
        rising = []
        for y in range(ROWS - 1):
            below, row = grid[y + 1], []
            for x in range(COLS):
                c = x + drift[step][y][x]
                heat = (below[(c - 1) % COLS] + 2 * below[c % COLS] + below[(c + 1) % COLS]) / 4
                row.append(max(0.0, heat - cooling[step][y][x]))
            rising.append(row)
        grid = rising + [[ember(step, x) for x in range(COLS)]]
        if tick >= ROWS:
            frames.append(grid)
    return frames


def runs(row, tones):
    """Yield (column, tone, text) for each stretch of one colour, skipping blanks."""
    start, tone, text = 0, None, ""
    for x, heat in enumerate(row):
        glyph = GLYPHS[min(len(GLYPHS) - 1, int(heat * len(GLYPHS)))]
        this = None if glyph == " " else min(tones - 1, int(heat * tones))
        if this != tone:
            if tone is not None:
                yield start, tone, text
            start, tone, text = x, this, ""
        text += glyph
    if tone is not None:
        yield start, tone, text


def render(frames, palette):
    height = ROWS * CELL_H
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="ASCII fire" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
        f'font-size="{CELL_H}px" font-weight="bold">',
        "<style>",
        "text {white-space: pre;}",
        *(f".h{i} {{fill: {colour};}}" for i, colour in enumerate(palette)),
        f"@keyframes burn {{to {{transform: translateY(-{height * len(frames)}px);}}}}",
        f".reel {{animation: burn {len(frames) / FPS:g}s steps({len(frames)}) infinite;}}",
        "@media (prefers-reduced-motion: reduce) {.reel {animation: none;}}",
        "</style>",
        '<g class="reel">',
    ]
    for n, grid in enumerate(frames):
        for y, row in enumerate(grid):
            baseline = n * height + (y + 1) * CELL_H - 2
            spans = "".join(
                f'<tspan x="{x * CELL_W:.1f}" class="h{tone}">{escape(text)}</tspan>'
                for x, tone, text in runs(row, len(palette))
            )
            if spans:
                out.append(f'<text y="{baseline}">{spans}</text>')
    out += ["</g>", "</svg>", ""]
    return "\n".join(out)


def main():
    frames = simulate()
    for name, palette in THEMES.items():
        (ROOT / name).write_text(render(frames, palette), encoding="utf-8")


if __name__ == "__main__":
    main()
