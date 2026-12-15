"""Procedural textures for the web stadium (numpy + Pillow, no bpy).

Writes into OUT_DIR (JPEG where opaque, PNG only where alpha is needed):
  T_Pitch.jpg     2048x1024  36 x 23 m turf: mowing stripes, wear, all markings
  T_Ads.jpg       2048x128   LED ad strip, 4 ads of 3.6 x 0.9 m (wraps in U for scrolling)
  T_Concrete.jpg  512x512    tiling concrete (1 tile = 2 m)
  T_Crowd.png     1024x1024  4 crowd row variants of 1024x256 (alpha = people), 4.8 x 1.2 m each
  T_Net.png       256x256    goal net strings (alpha), 4 meshes per tile

Pitch markings are ported from football-stadium/src/stadium_textures.py so the
lines match the UE stadium (pitch 32 x 20 m, boxes, arcs).

Usage: python web_stadium_textures.py OUT_DIR
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# pitch layout (metres) - must match football-web/src/consts.js
PITCH_LEN, PITCH_WID = 32.0, 20.0
TURF_LEN, TURF_WID = 36.0, 23.0  # boards at x = +/-18, z = +/-11.5
LINE_W = 0.10
CENTRE_R = 3.0
PEN_DEPTH, PEN_HALF_W = 5.0, 6.0
GA_DEPTH, GA_HALF_W = 1.8, 3.2
PEN_SPOT, PEN_ARC_R = 3.6, 3.0
CORNER_R = 0.6
STRIPE_W = PITCH_LEN / 14

CROWD_TILE_M = (4.8, 1.2)  # one crowd cell in metres (u, v)
ADS_PER_STRIP = 4
AD_CELL_M = 3.6
NET_TILE_M = 0.48  # 4 meshes of 12 cm
CONCRETE_TILE_M = 2.0

JPEG_Q = 86
FONT_DIRS = ["/usr/share/fonts/truetype/crosextra/Carlito-BoldItalic.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def _font(size):
    for f in FONT_DIRS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _smooth_noise(h, w, cells, rng):
    """Bilinear value noise in [0, 1]."""
    g = rng.random((cells[0] + 2, cells[1] + 2))
    ys = np.linspace(0, cells[0], h)
    xs = np.linspace(0, cells[1], w)
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    a, b = g[y0][:, x0], g[y0][:, x0 + 1]
    c, d = g[y0 + 1][:, x0], g[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


# ---------------------------------------------------------------- pitch
def _seg(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def _line_mask(px, py, aa):
    """Coverage (0..1) of all pitch markings at world coords px, py (metres)."""
    hw = LINE_W / 2
    hx, hy = PITCH_LEN / 2, PITCH_WID / 2
    ring = lambda cx, cy, r: np.abs(np.hypot(px - cx, py - cy) - r)  # noqa: E731
    disc = lambda cx, cy, r: np.maximum(np.hypot(px - cx, py - cy) - r + hw, 0)  # noqa: E731
    d = np.full(px.shape, 1e9)
    for s in [(-hx, -hy, hx, -hy), (-hx, hy, hx, hy), (-hx, -hy, -hx, hy), (hx, -hy, hx, hy), (0, -hy, 0, hy)]:
        d = np.minimum(d, _seg(px, py, *s))
    d = np.minimum(d, ring(0, 0, CENTRE_R))
    d = np.minimum(d, disc(0, 0, 0.15))
    for sx in (-1, 1):
        gx = sx * hx
        bx = gx - sx * PEN_DEPTH
        ax = gx - sx * GA_DEPTH
        for s in [(gx, -PEN_HALF_W, bx, -PEN_HALF_W), (gx, PEN_HALF_W, bx, PEN_HALF_W), (bx, -PEN_HALF_W, bx, PEN_HALF_W),
                  (gx, -GA_HALF_W, ax, -GA_HALF_W), (gx, GA_HALF_W, ax, GA_HALF_W), (ax, -GA_HALF_W, ax, GA_HALF_W)]:
            d = np.minimum(d, _seg(px, py, *s))
        spx = gx - sx * PEN_SPOT
        d = np.minimum(d, disc(spx, 0, 0.12))
        d = np.minimum(d, np.where(sx * (px - bx) < 0, ring(spx, 0, PEN_ARC_R), 1e9))
        for sy in (-1, 1):
            cy = sy * hy
            inside = (sx * (gx - px) >= 0) & (sy * (cy - py) >= 0)
            d = np.minimum(d, np.where(inside, ring(gx, cy, CORNER_R), 1e9))
    return np.clip((hw - d) / aa + 0.5, 0, 1)


def make_pitch(out, rng):
    w, h = 2048, 1024
    u = (np.arange(w) + 0.5) / w
    v = (np.arange(h) + 0.5) / h
    px, py = np.meshgrid((u - 0.5) * TURF_LEN, (0.5 - v) * TURF_WID)  # image top = +Y (Blender)
    base = np.array([50, 118, 42], float) / 255
    stripe = (np.floor((px + PITCH_LEN / 2) / STRIPE_W).astype(int) % 2) * 2 - 1
    n1 = _smooth_noise(h, w, (10, 20), rng)
    n2 = _smooth_noise(h, w, (60, 120), rng)
    shade = (1 + 0.075 * stripe) * (0.92 + 0.10 * n1 + 0.06 * n2) + 0.012 * rng.normal(0, 1, (h, w))
    outside = (np.abs(px) > PITCH_LEN / 2 + 0.1) | (np.abs(py) > PITCH_WID / 2 + 0.1)
    shade = np.where(outside, shade * 0.88, shade)
    wear = np.exp(-((np.abs(px) - PITCH_LEN / 2 + 1.5) ** 2 / 4 + py ** 2 / 3)) + 0.6 * np.exp(-(px ** 2 + py ** 2) / 6)
    col = base[None, None, :] * shade[..., None]
    dirt = np.array([110, 96, 60], float) / 255
    wt = np.clip(wear * 0.3 * (0.6 + 0.8 * n2), 0, 0.45)[..., None]
    col = col * (1 - wt) + dirt * wt
    m = _line_mask(px, py, max(TURF_LEN / w, TURF_WID / h))[..., None]
    col = col * (1 - m) + np.array([236, 238, 232], float) / 255 * m
    Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB").save(out / "T_Pitch.jpg", quality=JPEG_Q)


# ---------------------------------------------------------------- LED ads
ADS = [
    ("MATCH DAY", (13, 31, 102), (255, 216, 74)),
    ("STRIKER ENERGY", (14, 14, 16), (124, 255, 90)),
    ("TOP BIN", (210, 31, 42), (255, 255, 255)),
    ("FOOTBALL WEB", (28, 86, 216), (255, 255, 255)),
]


def make_ads(out):
    cw, ch = 512, 128
    img = Image.new("RGB", (cw * ADS_PER_STRIP, ch))
    d = ImageDraw.Draw(img)
    for i, (text, bg, fg) in enumerate(ADS):
        x0 = i * cw
        d.rectangle((x0, 0, x0 + cw - 1, ch - 1), fill=bg)
        size = 84
        f = _font(size)
        while d.textlength(text, font=f) > cw * 0.86 and size > 20:
            size -= 4
            f = _font(size)
        tw = d.textlength(text, font=f)
        asc, desc = f.getmetrics()
        d.text((x0 + (cw - tw) / 2, (ch - asc - desc) / 2 + 2), text, font=f, fill=fg)
    arr = np.asarray(img).astype(float)
    # LED pixel grid
    arr[:, ::4] *= 0.72
    arr[::4, :] *= 0.72
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(out / "T_Ads.jpg", quality=92)


# ---------------------------------------------------------------- concrete
def make_concrete(out, rng):
    n = 512
    tile = lambda c: np.tile(_smooth_noise(n // 2, n // 2, (c, c), rng), (2, 2))  # noqa: E731 (cheap seamless-ish)
    v = 0.58 + 0.08 * tile(8) + 0.05 * tile(32) + 0.03 * rng.normal(0, 1, (n, n))
    # expansion joints every half tile
    v[:, :: n // 2] *= 0.8
    v[:: n // 2, :] *= 0.85
    col = np.stack([v * 0.98, v * 0.97, v * 0.94], -1)
    Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8)).save(out / "T_Concrete.jpg", quality=80)


# ---------------------------------------------------------------- crowd
SHIRTS = [(30, 80, 200), (200, 35, 35), (238, 238, 238), (250, 200, 30), (25, 25, 30),
          (30, 140, 60), (40, 110, 220), (220, 60, 50), (120, 40, 140), (255, 130, 30)]
SKIN = [(241, 194, 160), (224, 172, 128), (198, 134, 90), (141, 85, 54), (95, 60, 40)]
HAIR = [(30, 20, 15), (70, 45, 25), (15, 15, 15), (160, 120, 70), (190, 190, 190)]
SCARF = [(30, 80, 200), (200, 35, 35), (255, 255, 255)]


def _person(d, cx, base, s, rng, home):
    shirt = SHIRTS[int(rng.integers(len(SHIRTS)))]
    if rng.random() < 0.5:
        shirt = SHIRTS[0] if home else SHIRTS[1]
    skin = SKIN[int(rng.integers(len(SKIN)))]
    hair = HAIR[int(rng.integers(len(HAIR)))]
    lean = rng.normal(0, 3)
    tw, th = 64 * s, 92 * s
    top = base - 52 * s - th
    # legs / lap
    d.rectangle((cx - tw / 2 + 4 + lean, base - 40 * s, cx + tw / 2 - 4 + lean, base - 6 * s), fill=(40, 42, 52, 255))
    d.rounded_rectangle((cx - tw / 2 + lean, top, cx + tw / 2 + lean, base - 36 * s), 20 * s, fill=shirt + (255,))
    # shading on torso side
    d.rounded_rectangle((cx + tw / 6 + lean, top + 6, cx + tw / 2 + lean, base - 36 * s), 18 * s,
                        fill=tuple(int(c * 0.78) for c in shirt) + (255,))
    r = rng.random()
    if r < 0.25:  # arms up
        for sgn in (-1, 1):
            ax = cx + sgn * tw * 0.4 + lean
            hx = ax + sgn * rng.uniform(8, 22) * s
            d.line((ax, top + 10 * s, hx, top - 66 * s), fill=shirt + (255,), width=max(2, int(17 * s)))
            d.ellipse((hx - 9 * s, top - 78 * s, hx + 9 * s, top - 60 * s), fill=skin + (255,))
    elif r < 0.37:  # scarf held up
        sc = SCARF[int(rng.integers(len(SCARF)))]
        d.rectangle((cx - tw * 0.9 + lean, top - 44 * s, cx + tw * 0.9 + lean, top - 30 * s), fill=sc + (255,))
        d.rectangle((cx - tw * 0.6 + lean, top - 44 * s, cx - tw * 0.3 + lean, top - 30 * s), fill=(250, 250, 250, 255))
    hr = 20 * s
    hy = top - hr - 2 * s
    d.rectangle((cx - 8 * s + lean, top - 10 * s, cx + 8 * s + lean, top + 6 * s), fill=skin + (255,))
    d.ellipse((cx - hr + lean, hy - hr, cx + hr + lean, hy + hr), fill=skin + (255,))
    if rng.random() < 0.8:
        d.chord((cx - hr + lean, hy - hr - 2, cx + hr + lean, hy + hr * 0.5), 180, 360, fill=hair + (255,))
    if rng.random() < 0.12:
        d.chord((cx - hr - 2 + lean, hy - hr - 4, cx + hr + 2 + lean, hy + hr * 0.2), 180, 360, fill=shirt + (255,))


def make_crowd(out):
    w, hc = 1024, 256
    img = Image.new("RGBA", (w, hc * 4), (0, 0, 0, 0))
    for row in range(4):
        cell = Image.new("RGBA", (w, hc), (0, 0, 0, 0))  # own image: raised arms never bleed into the next row
        d = ImageDraw.Draw(cell)
        rng = np.random.default_rng(100 + row)
        base = hc - 4
        n = 10  # one per 0.48 m seat
        step = w / n
        # two staggered sub-rows: people behind are smaller/darker, gives depth
        for k, (scale, dy, jitter) in enumerate(((0.86, -34, step / 2), (1.0, 0, 0))):
            for i in range(n):
                if rng.random() < (0.1 if k == 1 else 0.35):
                    continue  # empty seat
                cx = (step * (i + 0.5) + jitter + rng.normal(0, 6)) % w
                sc = scale + rng.normal(0, 0.05)
                state = rng.bit_generator.state
                # draw again one tile left/right with the same random draws so U wraps seamlessly
                for shift in (0, -w, w):
                    rng.bit_generator.state = state
                    _person(d, cx + shift, base + dy, sc, rng, home=row % 2 == 0)
        img.paste(cell, (0, row * hc))
    img.save(out / "T_Crowd.png", optimize=True)


# ---------------------------------------------------------------- net
def make_net(out):
    n = 256
    yy, xx = np.mgrid[0:n, 0:n]
    p = n / 4
    # diamond mesh (rotated 45 degrees) like a real knotted net
    a = ((xx + yy) % p) - p / 2
    b = ((xx - yy) % p) - p / 2
    dist = np.minimum(p / 2 - np.abs(a), p / 2 - np.abs(b)) / np.sqrt(2)
    alpha = np.clip(2.4 - dist, 0, 1)
    img = np.zeros((n, n, 4), np.uint8)
    img[..., :3] = 245
    img[..., 3] = (alpha * 255).astype(np.uint8)
    Image.fromarray(img, "RGBA").save(out / "T_Net.png", optimize=True)


def make_all(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    make_pitch(out, rng)
    make_ads(out)
    make_concrete(out, rng)
    make_crowd(out)
    make_net(out)
    return out


if __name__ == "__main__":
    print("textures written to", make_all(sys.argv[1] if len(sys.argv) > 1 else "textures"))
