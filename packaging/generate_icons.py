#!/usr/bin/env python3
"""Generate all raster app icons from app/assets/logo-app-icon.svg.

Binary icons are not committed; CI runs this before building, and local
builds can run it once after cloning:

    pip install resvg-py pillow
    python packaging/generate_icons.py
"""
import io
import pathlib
import sys

try:
    from PIL import Image
    from resvg_py import svg_to_bytes
except ImportError:
    sys.exit("pip install resvg-py pillow")

ROOT = pathlib.Path(__file__).resolve().parent.parent
SVG = (ROOT / "app/assets/logo-app-icon.svg").read_text(encoding="utf-8")


def render(size, inset_ratio=0.0):
    png = bytes(svg_to_bytes(svg_string=SVG, width=size, height=size))
    img = Image.open(io.BytesIO(png)).convert("RGBA")
    if inset_ratio:
        inner = round(size * (1 - inset_ratio))
        img = img.resize((inner, inner), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        off = (size - inner) // 2
        canvas.paste(img, (off, off))
        img = canvas
    return img


def save(img, rel):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    print(rel)


# macOS asset catalog: 824/1024 grid (transparent margin).
for size in (16, 32, 64, 128, 256, 512, 1024):
    save(render(size, inset_ratio=1 - 824 / 1024),
         f"app/macos/Runner/Assets.xcassets/AppIcon.appiconset/app_icon_{size}.png")

# Windows .ico (full bleed).
ico = ROOT / "app/windows/runner/resources/app_icon.ico"
ico.parent.mkdir(parents=True, exist_ok=True)
render(256).save(ico, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print("app/windows/runner/resources/app_icon.ico")

# Web.
save(render(32), "app/web/favicon.png")
save(render(192), "app/web/icons/Icon-192.png")
save(render(512), "app/web/icons/Icon-512.png")
save(render(192, inset_ratio=0.2), "app/web/icons/Icon-maskable-192.png")
save(render(512, inset_ratio=0.2), "app/web/icons/Icon-maskable-512.png")

# Linux desktop .desktop icon.
save(render(256), "app/linux/app_icon.png")

# Standalone master.
save(render(1024), "app/assets/logo-1024.png")
