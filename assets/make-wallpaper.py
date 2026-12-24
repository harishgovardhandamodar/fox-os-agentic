#!/usr/bin/env python3
"""Generate Fox-Agentic-OS wallpaper + icon procedurally (no external assets).

Geometric low-poly fox head over layered mountain ridges at dusk.
Outputs (relative to repo root):
  overlay/usr/share/backgrounds/fox-os-default.jpg  (2560x1440)
  overlay/usr/share/pixmaps/fox-os.png              (512x512)
  overlay/usr/share/icons/hicolor/512x512/apps/fox-os.png
Run: python3 assets/make-wallpaper.py
"""
from pathlib import Path
import math, random
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent

def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def vgrad(w, h, top, mid, bot):
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        c = lerp(top, mid, t * 2) if t < 0.5 else lerp(mid, bot, (t - 0.5) * 2)
        for x in range(w):
            px[x, y] = c
    return img

def fox_head(draw, cx, cy, s, flip_shade=True):
    """Front-facing geometric fox head centred (cx,cy), size s (width)."""
    def P(x, y): return (cx + (x - 500) * s / 1000, cy + (y - 500) * s / 1000)
    ORANGE, ORANGE_L, ORANGE_D = (232, 116, 18), (246, 170, 60), (196, 82, 10)
    CREAM, DARK = (247, 232, 205), (24, 18, 14)
    outline = [P(140, 80), P(300, 250), P(500, 180), P(700, 250), P(860, 80),
               P(820, 480), P(640, 760), P(500, 920), P(360, 760), P(180, 480)]
    draw.polygon(outline, fill=ORANGE)
    # ears
    draw.polygon([P(140, 80), P(300, 250), P(210, 300)], fill=ORANGE_D)
    draw.polygon([P(860, 80), P(700, 250), P(790, 300)], fill=ORANGE_L)
    draw.polygon([P(185, 140), P(275, 255), P(225, 275)], fill=DARK)
    draw.polygon([P(815, 140), P(725, 255), P(775, 275)], fill=DARK)
    # forehead + cheek facets
    draw.polygon([P(500, 180), P(700, 250), P(620, 520), P(500, 430)], fill=ORANGE_L)
    draw.polygon([P(500, 180), P(300, 250), P(380, 520), P(500, 430)], fill=ORANGE)
    draw.polygon([P(180, 480), P(380, 520), P(360, 760)], fill=ORANGE_D)
    draw.polygon([P(820, 480), P(620, 520), P(640, 760)], fill=ORANGE_L)
    # muzzle
    draw.polygon([P(360, 760), P(440, 600), P(560, 600), P(640, 760), P(500, 920)], fill=CREAM)
    draw.polygon([P(500, 600), P(560, 600), P(640, 760), P(500, 920)], fill=(238, 214, 172))
    # nose + eyes
    draw.polygon([P(452, 792), P(548, 792), P(500, 852)], fill=DARK)
    for sx in (-1, 1):
        ex, ey = 500 + sx * 150, 470
        draw.polygon([P(ex - sx * 78, ey - 26), P(ex + sx * 78, ey - 4), P(ex, ey + 34)], fill=DARK)
        draw.ellipse([P(ex - 20, ey - 8)[0], P(ex, ey - 8)[1], P(ex + 20, ey + 10)[0], P(ex, ey + 10)[1]], fill=(255, 190, 60))

def wallpaper():
    W, H = 2560, 1440
    img = vgrad(W, H, (10, 12, 26), (58, 32, 54), (24, 16, 22))
    d = ImageDraw.Draw(img, "RGBA")
    rnd = random.Random(42)
    for _ in range(420):  # stars
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.55)
        r = rnd.uniform(0.6, 2.4); a = rnd.randint(60, 220)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 240, 210, a))
    # moon glow disc behind the fox (right third)
    mx, my, mr = int(W * 0.74), int(H * 0.36), 300
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(255, 176, 84, 46))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)).convert("RGBA")) if img.mode == "RGBA" else None
    img = img.convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([mx - 185, my - 185, mx + 185, my + 185], fill=(247, 196, 110, 235))
    # mountain ridges
    for base, col, seed, amp in [(0.62, (38, 28, 52, 255), 7, 150), (0.74, (26, 20, 38, 255), 11, 120), (0.86, (13, 11, 20, 255), 23, 90)]:
        r2 = random.Random(seed); pts = [(0, H)]
        x = 0
        while x < W:
            pts.append((x, H * base + r2.uniform(-amp, amp) * 0.4)); x += r2.randint(160, 340)
        pts += [(W, H)]
        d.polygon(pts, fill=col)
    # fox head, right side, sitting on the front ridge
    fox_head(d, W * 0.74, H * 0.47, 760)
    # ember particles
    for _ in range(90):
        x, y = rnd.uniform(0, W), rnd.uniform(H * 0.4, H)
        r = rnd.uniform(1, 3.4)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 160, 70, rnd.randint(40, 150)))
    # vignette
    vig = Image.new("L", (W, H), 0); vd = ImageDraw.Draw(vig)
    vd.ellipse([-W * 0.25, -H * 0.25, W * 1.25, H * 1.25], fill=255)
    black = Image.new("RGBA", (W, H), (0, 0, 0, 255)); black.putalpha(vig.filter(ImageFilter.GaussianBlur(180)).point(lambda v: 120 - v // 2))
    img.alpha_composite(black)
    return img.convert("RGB")

def icon():
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, S - 8, S - 8], radius=220, fill=(18, 20, 28, 255))
    d.rounded_rectangle([8, 8, S - 8, S - 8], radius=220, outline=(232, 116, 18, 255), width=10)
    fox_head(d, S // 2, S // 2 + 24, 700)
    return img.resize((512, 512), Image.LANCZOS)

def main():
    bg = ROOT / "overlay/usr/share/backgrounds"; bg.mkdir(parents=True, exist_ok=True)
    pix = ROOT / "overlay/usr/share/pixmaps"; pix.mkdir(parents=True, exist_ok=True)
    hic = ROOT / "overlay/usr/share/icons/hicolor/512x512/apps"; hic.mkdir(parents=True, exist_ok=True)
    wallpaper().save(bg / "fox-os-default.jpg", quality=88)
    ic = icon(); ic.save(pix / "fox-os.png"); ic.save(hic / "fox-os.png")
    print("wrote", bg / "fox-os-default.jpg", pix / "fox-os.png")

if __name__ == "__main__":
    main()
