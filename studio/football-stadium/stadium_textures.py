"""Procedural textures for the football stadium (numpy + Pillow, no bpy).

Writes into OUT_DIR:
  T_FB_Pitch.png   2048x1024  grass with mowing stripes and all markings (36 x 23 m area)
  T_FB_Atlas.png   2048x2048  16 cells of 1024x256: ads, concrete, seats, metal ...
  T_FB_Crowd.png   1024x1024  4 crowd rows (RGBA, alpha = people)
  T_FB_Net.png     256x256    net mesh (RGBA, alpha = strings)

Usage: python stadium_textures.py OUT_DIR
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import stadium_layout as L

RNG = np.random.default_rng(7)
FONT = "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf"


# ---------------------------------------------------------------- pitch
def _smooth_noise(h, w, cells, rng):
    """Bilinear value noise in [0,1]."""
    g = rng.random((cells[0] + 2, cells[1] + 2))
    ys = np.linspace(0, cells[0], h)
    xs = np.linspace(0, cells[1], w)
    y0 = ys.astype(int)
    x0 = xs.astype(int)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    a = g[y0][:, x0]
    b = g[y0][:, x0 + 1]
    c = g[y0 + 1][:, x0]
    d = g[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _line_mask(px, py, pix):
    """Coverage of all pitch markings at world coords (px, py) in metres."""
    hw = L.LINE_W / 2
    aa = pix  # anti-alias width in metres

    def seg(x0, y0, x1, y1):
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy), 0, 1)
        return np.hypot(px - (x0 + t * dx), py - (y0 + t * dy))

    def ring(cx, cy, r):
        return np.abs(np.hypot(px - cx, py - cy) - r)

    def disc(cx, cy, r):
        return np.maximum(np.hypot(px - cx, py - cy) - r + hw, 0)

    HX, HY = L.PITCH_LEN / 2, L.PITCH_WID / 2
    d = np.full(px.shape, 1e9)
    # boundary and halfway line
    for s in [(-HX, -HY, HX, -HY), (-HX, HY, HX, HY), (-HX, -HY, -HX, HY),
              (HX, -HY, HX, HY), (0, -HY, 0, HY)]:
        d = np.minimum(d, seg(*s))
    d = np.minimum(d, ring(0, 0, L.CENTRE_R))
    d = np.minimum(d, disc(0, 0, 0.15))
    for sx in (-1, 1):
        gx = sx * HX
        # penalty area
        bx = gx - sx * L.PEN_DEPTH
        for s in [(gx, -L.PEN_HALF_W, bx, -L.PEN_HALF_W), (gx, L.PEN_HALF_W, bx, L.PEN_HALF_W),
                  (bx, -L.PEN_HALF_W, bx, L.PEN_HALF_W)]:
            d = np.minimum(d, seg(*s))
        # goal area
        ax = gx - sx * L.GA_DEPTH
        for s in [(gx, -L.GA_HALF_W, ax, -L.GA_HALF_W), (gx, L.GA_HALF_W, ax, L.GA_HALF_W),
                  (ax, -L.GA_HALF_W, ax, L.GA_HALF_W)]:
            d = np.minimum(d, seg(*s))
        # penalty spot and arc (only the part outside the box)
        spx = gx - sx * L.PEN_SPOT
        d = np.minimum(d, disc(spx, 0, 0.12))
        arc = ring(spx, 0, L.PEN_ARC_R)
        outside = (sx * (px - bx)) < 0
        d = np.minimum(d, np.where(outside, arc, 1e9))
        # corner arcs (quarter inside the pitch)
        for sy in (-1, 1):
            cy = sy * HY
            q = ring(gx, cy, L.CORNER_R)
            inside = (sx * (gx - px) >= 0) & (sy * (cy - py) >= 0)
            d = np.minimum(d, np.where(inside, q, 1e9))
    return np.clip((hw - d) / aa + 0.5, 0, 1)


def make_pitch(out):
    W, H = 2048, 1024
    sx, sy = L.TURF_LEN, L.TURF_WID
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    px = (u - 0.5) * sx
    py = (0.5 - v) * sy  # image top = +Y
    PX, PY = np.meshgrid(px, py)
    pix = max(sx / W, sy / H)

    base = np.array([54, 124, 44], float) / 255
    stripe = (np.floor((PX + L.PITCH_LEN / 2) / L.STRIPE_W).astype(int) % 2) * 2 - 1
    shade = 1 + 0.07 * stripe
    n1 = _smooth_noise(H, W, (12, 24), RNG)
    n2 = _smooth_noise(H, W, (64, 128), RNG)
    grain = RNG.normal(0, 1, (H, W))
    shade = shade * (0.92 + 0.10 * n1 + 0.06 * n2) + 0.025 * grain
    # run-off outside the lines is a touch darker (less worn but shaded by boards)
    out_mask = (np.abs(PX) > L.PITCH_LEN / 2 + 0.1) | (np.abs(PY) > L.PITCH_WID / 2 + 0.1)
    shade = np.where(out_mask, shade * 0.9, shade)
    # wear: goal mouths and centre
    wear = np.exp(-((np.abs(PX) - L.PITCH_LEN / 2 + 1.5) ** 2 / 4 + PY ** 2 / 3))
    wear += 0.6 * np.exp(-(PX ** 2 + PY ** 2) / 6)
    col = base[None, None, :] * shade[..., None]
    dirt = np.array([110, 96, 60], float) / 255
    w = np.clip(wear * 0.35 * (0.6 + 0.8 * n2), 0, 0.5)[..., None]
    col = col * (1 - w) + dirt * w
    m = _line_mask(PX, PY, pix)[..., None]
    white = np.array([236, 238, 232], float) / 255
    col = col * (1 - m) + white * (0.95 + 0.05 * n2[..., None]) * m
    img = (np.clip(col, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(img, "RGB").save(out / "T_FB_Pitch.png", optimize=True)


# ---------------------------------------------------------------- atlas
ADS = [
    ("TOP BIN", (230, 40, 40), (255, 255, 255)),
    ("MATCH DAY", (20, 40, 120), (255, 210, 40)),
    ("STRIKER ENERGY", (15, 15, 15), (120, 255, 60)),
    ("GOAL!", (255, 200, 0), (20, 20, 20)),
]


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def _cell_box(i):
    cw, ch = L.CELL_W, L.CELL_H
    c, r = i % L.ATLAS_COLS, i // L.ATLAS_COLS
    return c * cw, r * ch, (c + 1) * cw, (r + 1) * ch


def _ad_cell(draw, box, text, bg, fg):
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=bg)
    draw.rectangle((x0, y0, x1 - 1, y0 + 10), fill=tuple(max(0, c - 40) for c in bg))
    draw.rectangle((x0, y1 - 11, x1 - 1, y1 - 1), fill=tuple(max(0, c - 40) for c in bg))
    size = 150
    f = _font(size)
    while draw.textlength(text, font=f) > (x1 - x0) * 0.86 and size > 40:
        size -= 6
        f = _font(size)
    tw = draw.textlength(text, font=f)
    asc, desc = f.getmetrics()
    draw.text((x0 + (x1 - x0 - tw) / 2, y0 + (y1 - y0 - asc - desc) / 2 + 4), text, font=f, fill=fg)


def _seats_cell(img, box, color):
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    d.rectangle(box, fill=(70, 72, 76))
    seat_w = 64
    for sx in range(x0, x1, seat_w):
        d.rounded_rectangle((sx + 6, y0 + 40, sx + seat_w - 6, y1 - 60), 10, fill=color)
        d.rectangle((sx + 6, y1 - 70, sx + seat_w - 6, y1 - 56),
                    fill=tuple(int(c * 0.7) for c in color))


def make_atlas(out):
    S = L.ATLAS_SIZE
    img = Image.new("RGB", (S, S), (128, 128, 128))
    d = ImageDraw.Draw(img)
    for i, (t, bg, fg) in enumerate(ADS):
        _ad_cell(d, _cell_box(L.CELL["ad0"] + i), t, bg, fg)
    solid = {
        "concrete": (150, 148, 142), "metal": (235, 236, 238), "dark": (40, 42, 48),
        "roof_under": (190, 192, 196), "roof_top": (90, 96, 104), "light": (255, 252, 235),
        "board_back": (22, 34, 80), "wall": (176, 50, 46), "grass_dark": (40, 92, 34),
    }
    for name, col in solid.items():
        box = _cell_box(L.CELL[name])
        d.rectangle(box, fill=col)
    # concrete gets a little noise
    arr = np.asarray(img).astype(float)
    for name in ("concrete", "roof_top", "wall"):
        x0, y0, x1, y1 = _cell_box(L.CELL[name])
        arr[y0:y1, x0:x1] += RNG.normal(0, 5, (y1 - y0, x1 - x0, 1))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    _seats_cell(img, _cell_box(L.CELL["seats_blue"]), (30, 80, 200))
    _seats_cell(img, _cell_box(L.CELL["seats_red"]), (200, 40, 40))
    img.save(out / "T_FB_Atlas.png", optimize=True)


# ---------------------------------------------------------------- crowd
SHIRTS = [(30, 80, 200), (200, 35, 35), (240, 240, 240), (250, 200, 30),
          (25, 25, 30), (30, 140, 60), (40, 110, 220), (220, 60, 50)]
SKIN = [(241, 194, 160), (224, 172, 128), (198, 134, 90), (141, 85, 54), (95, 60, 40)]
HAIR = [(30, 20, 15), (70, 45, 25), (15, 15, 15), (160, 120, 70), (200, 200, 200)]


def _person(d, cx, base, scale, rng, home_bias):
    s = scale
    shirt = SHIRTS[int(rng.integers(len(SHIRTS)))]
    if rng.random() < 0.55:
        shirt = SHIRTS[0] if home_bias else SHIRTS[1]
    skin = SKIN[int(rng.integers(len(SKIN)))]
    hair = HAIR[int(rng.integers(len(HAIR)))]
    lean = rng.normal(0, 4)
    # torso
    tw, th = 74 * s, 105 * s
    top = base - 60 * s - th
    d.rounded_rectangle((cx - tw / 2 + lean, top, cx + tw / 2 + lean, base - 40 * s), 22 * s, fill=shirt)
    # arms: raised or down
    if rng.random() < 0.22:
        for sgn in (-1, 1):
            ax = cx + sgn * tw * 0.42 + lean
            d.line((ax, top + 12 * s, ax + sgn * 18 * s, top - 70 * s), fill=shirt, width=int(20 * s))
            d.ellipse((ax + sgn * 18 * s - 10 * s, top - 82 * s, ax + sgn * 18 * s + 10 * s, top - 62 * s), fill=skin)
    # head
    hr = 23 * s
    hy = top - hr - 4 * s
    d.rounded_rectangle((cx - 10 * s + lean, top - 10 * s, cx + 10 * s + lean, top + 6 * s), 4, fill=skin)
    d.ellipse((cx - hr + lean, hy - hr, cx + hr + lean, hy + hr), fill=skin)
    if rng.random() < 0.8:
        d.chord((cx - hr + lean, hy - hr - 2, cx + hr + lean, hy + hr * 0.6), 180, 360, fill=hair)
    if rng.random() < 0.15:  # cap or scarf
        d.chord((cx - hr - 2 + lean, hy - hr - 4, cx + hr + 2 + lean, hy + hr * 0.3), 180, 360, fill=shirt)
    # legs/knees hint
    d.rectangle((cx - tw / 2 + 4 + lean, base - 42 * s, cx + tw / 2 - 4 + lean, base - 10 * s), fill=(45, 45, 55))


def make_crowd(out):
    W, Hc = 1024, 256
    img = Image.new("RGBA", (W, Hc * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for row in range(4):
        rng = np.random.default_rng(100 + row)
        base = (row + 1) * Hc - 4
        # seat backs strip (opaque) at the bottom so the row reads as seated
        d.rectangle((0, base - 52, W, base), fill=(60, 62, 70, 255))
        n = 12
        step = W / n
        xs = [step * (i + 0.5) + rng.normal(0, 8) for i in range(n)]
        for cx in xs:
            if rng.random() < 0.04:
                continue  # empty seat
            _person(d, cx, base, 1.0 + rng.normal(0, 0.05), rng, home_bias=row % 2 == 0)
    img.save(out / "T_FB_Crowd.png", optimize=True)


# ---------------------------------------------------------------- net
def make_net(out):
    N = 256
    img = np.zeros((N, N, 4), np.uint8)
    yy, xx = np.mgrid[0:N, 0:N]
    cells = 4  # 4 meshes per texture tile
    p = N / cells
    # diamond-free square mesh, soft strings
    dx = np.abs(((xx + 0.5) % p) - p / 2)
    dy = np.abs(((yy + 0.5) % p) - p / 2)
    dist = np.minimum(p / 2 - dx, p / 2 - dy)
    a = np.clip(2.2 - dist, 0, 1)
    img[..., 0:3] = 245
    img[..., 3] = (a * 255).astype(np.uint8)
    Image.fromarray(img, "RGBA").save(out / "T_FB_Net.png", optimize=True)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    make_pitch(out)
    make_atlas(out)
    make_crowd(out)
    make_net(out)
    print("textures written to", out)


if __name__ == "__main__":
    main()
