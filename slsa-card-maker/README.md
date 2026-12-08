# SLSA Committee Card Maker

Makes the emerald-and-gold committee introduction cards (2160 × 2700, Instagram 4:5).

## Use it

Open **`slsa-card-maker.html`** in any browser (double-click it). It works offline: the background, logo and fonts are built into the file.

1. **Choose photo**, then frame it with the **Zoom**, **Left / Right** and **Up / Down** sliders, or drag it in the preview and scroll to zoom.
2. Type the name, position and the four items (Studying, Favourite food, Favourite song, Can't live without).
   Ordinals such as `3rd` are shown as superscripts automatically. Long text wraps or shrinks to fit.
3. Optionally adjust **Sizes**: logo, name, position, category heading and category text (60–140%). These are remembered for the next card, so a whole committee's cards stay consistent.
4. **Download PNG** (best quality) or **Download JPG** (smaller file, looks the same on Instagram).

## Files

| Path | What it is |
| --- | --- |
| `slsa-card-maker.html` | The finished tool (built file, open this) |
| `template.html` | Source of the tool: layout, drawing code, form |
| `build.py` | Inlines `assets/generated/*` into `template.html` and writes `slsa-card-maker.html` (standard library only) |
| `prepare_assets.py` | Regenerates `assets/generated/` from the source assets |
| `assets/source/` | Original background and full logo |
| `assets/fonts-src/` | Cinzel and Montserrat (SIL Open Font License, see `OFL-*.txt`) |
| `assets/generated/` | Upscaled background, peacock-only logo, subset web fonts |

## Changing things

- **Layout, colours or labels:** edit `template.html` (the `L`, `CATEGORIES` and `GOLD_STOPS` constants near the top of the script), then run `python3 build.py`.
- **New background or logo:** replace the file in `assets/source/`, then run:

  ```bash
  pip install pillow numpy scipy fonttools brotli
  python3 prepare_assets.py
  python3 build.py
  ```

  `prepare_assets.py` removes the logo's surrounding arc and the "Otago University …" wording automatically, leaving the peacock and "SLSA".
