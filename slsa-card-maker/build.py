#!/usr/bin/env python3
"""Inline the generated assets into template.html -> slsa-card-maker.html.

The output is a single self-contained file: open it in any browser, no internet
or install needed. Standard library only. Run prepare_assets.py first if you
changed anything in assets/source or assets/fonts-src.
"""
import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
GEN = HERE / "assets" / "generated"
MIME = {".jpg": "image/jpeg", ".png": "image/png", ".woff2": "font/woff2"}


def data_uri(path: Path) -> str:
    return f"data:{MIME[path.suffix]};base64," + base64.b64encode(path.read_bytes()).decode()


def main():
    html = (HERE / "template.html").read_text(encoding="utf-8")

    def sub(m):
        kind, name = m.group(1), m.group(2)
        path = GEN / (name + ".woff2" if kind == "FONT" else name)
        if not path.exists():
            raise SystemExit(f"missing asset: {path} (run prepare_assets.py)")
        return data_uri(path)

    html = re.sub(r"\{\{(FONT|IMG)_([^}]+)\}\}", sub, html)
    out = HERE / "slsa-card-maker.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out.name} ({out.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
