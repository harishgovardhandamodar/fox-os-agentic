#!/usr/bin/env python3
"""Generate the evil-fox bootloader artwork (procedural, PIL).

Outputs (relative to repo root):
  assets/evil-fox.png                                        512x512 logo (preview/source)
  overlay/usr/share/grub/themes/fox/logo.png                 512x512 (transparent)
  overlay/usr/share/grub/themes/fox/background.png           1920x1080 GRUB background
  overlay/usr/share/grub/themes/fox/select_*.png             GRUB selection pixmaps
  overlay/boot/grub/themes/fox/{logo.png,background.png,select_*.png}   (installed-system copy)
  overlay/usr/share/pixmaps/ubuntu-logo-text-dark.png        187x72 Plymouth watermark target
  overlay/usr/share/pixmaps/ubuntu-logo-text.png             187x72 (same art)
Run: python3 assets/make-evil-fox.py
"""
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT_FOX = (196, 38, 14)      # blood orange rim
FACETS_L = (58, 22, 38)      # dark plum left
FACETS_R = (92, 30, 48)      # dark plum right (lighter side)
FACETS_D = (28, 10, 20)      # near-black plum
EAR_IN = (122, 16, 32)       # crimson inner ear
MUZZLE = (26, 12, 20)
MUZZLE_R = (44, 18, 32)
CREAM = (242, 237, 230)
EYE_GLOW = (255, 36, 24)

def evil_head(draw, cx, cy, s):
    def P(x, y): return (cx + (x - 500) * s / 1000, cy + (y - 500) * s / 1000)
    outline = [P(120, 30), P(300, 230), P(500, 150), P(700, 230), P(880, 30),
               P(800, 470), P(875, 575), P(660, 770), P(500, 950), P(340, 770),
               P(125, 575), P(200, 470)]
    # crimson rim/glow underlay
    rim = [(cx + (x - cx) * 1.045, cy + (y - cy) * 1.045) for x, y in outline]
    draw.polygon(rim, fill=OUT_FOX)
    draw.polygon(outline, fill=FACETS_L)
    # ears: dark with crimson inner
    draw.polygon([P(120, 30), P(300, 230), P(200, 290)], fill=FACETS_D)
    draw.polygon([P(880, 30), P(700, 230), P(800, 290)], fill=FACETS_R)
    draw.polygon([P(175, 120), P(275, 245), P(222, 262)], fill=EAR_IN)
    draw.polygon([P(825, 120), P(725, 245), P(778, 262)], fill=EAR_IN)
    # forehead facets + centre ridge
    draw.polygon([P(500, 150), P(700, 230), P(620, 520), P(500, 430)], fill=FACETS_R)
    draw.polygon([P(500, 150), P(300, 230), P(380, 520), P(500, 430)], fill=FACETS_L)
    draw.polygon([P(500, 150), P(545, 240), P(520, 430), P(500, 430)], fill=OUT_FOX)
    # cheek spikes/facets
    draw.polygon([P(200, 470), P(380, 520), P(340, 770), P(125, 575)], fill=FACETS_D)
    draw.polygon([P(800, 470), P(620, 520), P(660, 770), P(875, 575)], fill=FACETS_R)
    # muzzle
    draw.polygon([P(340, 770), P(440, 600), P(560, 600), P(660, 770), P(500, 950)], fill=MUZZLE)
    draw.polygon([P(500, 600), P(560, 600), P(660, 770), P(500, 950)], fill=MUZZLE_R)
    # fangs
    draw.polygon([P(408, 745), P(452, 758), P(430, 845)], fill=CREAM)
    draw.polygon([P(592, 745), P(548, 758), P(570, 845)], fill=CREAM)
    # nose
    draw.polygon([P(448, 782), P(552, 782), P(500, 848)], fill=(8, 2, 6))
    # angry brows (dark wedges slanting down toward centre)
    draw.polygon([P(265, 375), P(485, 448), P(468, 488), P(288, 428)], fill=(14, 4, 10))
    draw.polygon([P(735, 375), P(515, 448), P(532, 488), P(712, 428)], fill=(14, 4, 10))
    # glowing slanted eyes
    for sx in (-1, 1):
        ex = 500 + sx * 155
        draw.polygon([P(ex - sx * 92, 478), P(ex + sx * 84, 452), P(ex + sx * 10, 512), P(ex - sx * 60, 520)], fill=(5, 5, 8))
        exx, eyy = ex - sx * 6, 484
        r = 21
        draw.ellipse([P(exx - r, eyy - r)[0], P(exx, eyy - r)[1], P(exx + r, eyy + r)[0], P(exx, eyy + r)[1]], fill=EYE_GLOW)
        draw.ellipse([P(exx - 8, eyy - 10)[0], P(exx, eyy - 10)[1], P(exx + 8, eyy + 4)[0], P(exx, eyy + 4)[1]], fill=(255, 220, 200))

def logo(size=512):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    evil_head(gd, size // 2, size // 2, int(size * 0.78))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size // 28)))
    evil_head(ImageDraw.Draw(img), size // 2, size // 2, int(size * 0.78))
    return img

def background(w=1920, h=1080):
    img = Image.new("RGB", (w, h))
    px = img.load()
    top, bot = (8, 8, 16), (26, 8, 18)
    for y in range(h):
        t = y / (h - 1); c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(w): px[x, y] = c
    img = img.convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    rnd = random.Random(13)
    for _ in range(260):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.7); r = rnd.uniform(0.6, 2.2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 210, 170, rnd.randint(30, 140)))
    # crimson halo behind the head
    halo = Image.new("RGBA", (w, h), (0, 0, 0, 0)); hd = ImageDraw.Draw(halo)
    hd.ellipse([w//2-430, 70, w//2+430, 70+760], fill=(196, 38, 14, 52))
    img.alpha_composite(halo.filter(ImageFilter.GaussianBlur(110)))
    d = ImageDraw.Draw(img, "RGBA")
    evil_head(d, w // 2, 415, 640)
    for _ in range(70):  # embers
        x, y = rnd.uniform(0, w), rnd.uniform(h * 0.45, h); r = rnd.uniform(1, 3.2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 110, 50, rnd.randint(40, 150)))
    return img.convert("RGB")

def watermark(w=187, h=72):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    evil_head(ImageDraw.Draw(img), w // 2, h // 2 + 2, 66)
    return img

def select_pixmaps(outdir: Path):
    col = (232, 90, 23, 255)
    specs = {"select_c.png": (64, 36), "select_w.png": (12, 36), "select_e.png": (12, 36),
             "select_n.png": (64, 6), "select_s.png": (64, 6),
             "select_nw.png": (12, 6), "select_ne.png": (12, 6), "select_sw.png": (12, 6), "select_se.png": (12, 6)}
    for name, (w, h) in specs.items():
        Image.new("RGBA", (w, h), col).save(outdir / name)

def main():
    lg = logo()
    (ROOT / "assets").mkdir(exist_ok=True)
    lg.save(ROOT / "assets/evil-fox.png")
    bg = background()
    wm = watermark()
    for base in (ROOT / "overlay/usr/share/grub/themes/fox", ROOT / "overlay/boot/grub/themes/fox"):
        base.mkdir(parents=True, exist_ok=True)
        lg.save(base / "logo.png"); bg.save(base / "background.png"); select_pixmaps(base)
    pix = ROOT / "overlay/usr/share/pixmaps"; pix.mkdir(parents=True, exist_ok=True)
    wm.save(pix / "ubuntu-logo-text-dark.png"); wm.save(pix / "ubuntu-logo-text.png")
    print("evil-fox assets written")

if __name__ == "__main__":
    main()
