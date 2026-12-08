#!/usr/bin/env python3
"""Turn the raw source assets into the optimised files the card maker embeds.

Only needed if you change a source asset (background, logo or fonts).
Requires: pip install pillow numpy scipy fonttools brotli

  assets/source/background.webp  -> assets/generated/background.jpg   (2160x2700)
  assets/source/logo-full.webp   -> assets/generated/logo-peacock.png (arc + university text removed)
  assets/fonts-src/*.ttf         -> assets/generated/*.woff2          (static weights, Latin subset)
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HERE = Path(__file__).resolve().parent
SRC = HERE / "assets" / "source"
FONTS = HERE / "assets" / "fonts-src"
OUT = HERE / "assets" / "generated"

W, H = 2160, 2700


def make_background():
    im = Image.open(SRC / "background.webp").convert("RGB")
    # cover-fit to 4:5 then upscale with Lanczos and a gentle sharpen
    sw, sh = im.size
    target = W / H
    if sw / sh > target:
        nw = round(sh * target)
        im = im.crop(((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh))
    else:
        nh = round(sw / target)
        im = im.crop((0, (sh - nh) // 2, sw, (sh - nh) // 2 + nh))
    im = im.resize((W, H), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=40, threshold=2))
    im.save(OUT / "background.jpg", quality=90, optimize=True, progressive=True)


def make_logo():
    """Keep the peacock + 'SLSA'; drop the surrounding arc and the wording beneath."""
    arr = np.array(Image.open(SRC / "logo-full.webp").convert("RGBA"))
    mask = arr[:, :, 3] > 0
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    arc = int(np.argmax(sizes)) + 1  # the arc is the single largest shape
    keep = mask & (lab != arc)

    # 'SLSA' letters: tall shapes in the lower half. The first empty row below
    # their top edge is the gap before 'Otago University ...' - cut there.
    h = mask.shape[0]
    letters_top = min(sl[0].start for i, sl in enumerate(ndimage.find_objects(lab))
                      if i + 1 != arc and sl[0].start > h * 0.55
                      and sl[0].stop - sl[0].start > h * 0.12)
    empty = np.where(~keep[letters_top:].any(axis=1))[0]
    if len(empty):
        keep[letters_top + empty[0]:] = False

    arr[~keep, 3] = 0
    # soften the hard 1-bit alpha edge slightly
    alpha = Image.fromarray(arr[:, :, 3]).filter(ImageFilter.GaussianBlur(0.6))
    arr[:, :, 3] = np.array(alpha)
    ys, xs = np.where(arr[:, :, 3] > 8)
    pad = 6
    logo = Image.fromarray(arr).crop((xs.min() - pad, ys.min() - pad,
                                      xs.max() + 1 + pad, ys.max() + 1 + pad))
    logo.save(OUT / "logo-peacock.png", optimize=True)


def make_fonts():
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    from fontTools import subset

    unicodes = list(range(0x20, 0x7F)) + list(range(0xA0, 0x180)) + [
        0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x00B7]
    jobs = [("Cinzel[wght].ttf", "Cinzel", [500, 600, 700]),
            ("Montserrat[wght].ttf", "Montserrat", [500, 600, 700])]
    for fname, family, weights in jobs:
        for w in weights:
            f = TTFont(FONTS / fname)
            f = instancer.instantiateVariableFont(f, {"wght": w})
            opts = subset.Options()
            opts.flavor = "woff2"
            opts.layout_features = ["kern", "liga", "calt", "lnum", "pnum"]
            s = subset.Subsetter(opts)
            s.populate(unicodes=unicodes)
            s.subset(f)
            f.flavor = "woff2"
            f.save(OUT / f"{family}-{w}.woff2")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    make_background()
    make_logo()
    make_fonts()
    for p in sorted(OUT.iterdir()):
        print(f"{p.name:28s} {p.stat().st_size / 1024:8.1f} KB")
