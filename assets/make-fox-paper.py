#!/usr/bin/env python3
"""Generate Fox paper-layer wallpapers (dark/light + lock) with PIL.

Layered inclined waves in terracotta shades + a subtle fox-head mark.
Outputs:
  overlay/usr/share/backgrounds/fox-paper-dark.jpg
  overlay/usr/share/backgrounds/fox-paper-light.jpg
  overlay/usr/share/backgrounds/fox-lock.jpg
Run: python3 assets/make-fox-paper.py
"""
import importlib.util
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("make_evil_fox", ROOT / "assets/make-evil-fox.py")
_mod = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod)
evil_head, make_logo = _mod.evil_head, _mod.logo

def hexrgb(h): return tuple(int(h[i:i+2], 16) for i in (1, 3, 5))

def paper(w, h, palette, head=True):
    img = Image.new("RGB", (w, h), hexrgb(palette[0]))
    d = ImageDraw.Draw(img)
    cx, cy = w * 1.08, h * 1.18
    r = max(w, h) * 1.55
    step = r / max(len(palette) - 1, 1)
    for i, col in enumerate(palette):
        rad = r - i * step
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=hexrgb(col))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    if head:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        evil_head(ImageDraw.Draw(ov), w * 0.80, h * 0.58, 330)
        img.paste(ov, (0, 0), ov)
    return img

def main():
    out = ROOT / "overlay/usr/share/backgrounds"; out.mkdir(parents=True, exist_ok=True)
    dark_palette = ["#17100c", "#2a1a12", "#4a2a1a", "#7a3b26", "#b55c3e", "#d97757", "#e9a88b"]
    light_palette = ["#e7dcc8", "#f3ede2", "#efd9bd", "#e9a88b", "#d97757", "#c96a4a"]
    paper(2560, 1440, dark_palette, head=True).save(out / "fox-paper-dark.jpg", quality=88)
    paper(2560, 1440, light_palette, head=True).save(out / "fox-paper-light.jpg", quality=88)
    # lock screen: dark waves + large evil-fox mark composited right-of-centre
    lock = paper(1920, 1080, dark_palette, head=False).convert("RGBA")
    try:
        lg = make_logo(900)
        halo = Image.new("RGBA", lock.size, (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo)
        hd.ellipse([1920*0.62-380, 540-380, 1920*0.62+380, 540+380], fill=(181, 92, 62, 70))
        lock.alpha_composite(halo.filter(ImageFilter.GaussianBlur(90)))
        lock.alpha_composite(lg, (int(1920*0.62)-450, 540-450))
    except Exception as e:
        print("lock head skipped:", e)
    lock.convert("RGB").save(out / "fox-lock.jpg", quality=88)
    print("fox paper wallpapers written to", out)

if __name__ == "__main__":
    main()
