"""SRS ACC-3: WCAG contrast of every piece of text on the captured screens (DEC-107 step 16).

    python e2e/contrast_check.py e2e/out/contrast            after node e2e/contrast.mjs [known]

For each text element saved by contrast.mjs, the background is read from the screenshot itself: the pixels in the
element's box that are far from the text's colour (the glyphs are the near ones), taken at their median. So a
gradient, a photo or a translucent card is measured as drawn, and a text colour with alpha, or inside a faded
element, is composited over that background first. Normal text needs 4.5:1, large text (24 px, or 18.66 px bold)
3:1 (WCAG 2.1 AA).

On the known-answer page (contrast_known.html) every verdict must match the page's own, or the run fails: CLAUDE.md
records an earlier auditor here that reported 51 failures that were all its own mistakes.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

from PIL import Image

KNOWN = Path(__file__).with_name("contrast_known.html")


def luminance(rgb) -> float:
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


assert round(ratio((0, 0, 0), (255, 255, 255)), 1) == 21.0
assert abs(ratio((0x76, 0x76, 0x76), (255, 255, 255)) - 4.54) < 0.01


def parse_colour(text: str):
    numbers = [float(x) for x in re.findall(r"[\d.]+", text)]
    if len(numbers) < 3:
        return None
    return numbers[0], numbers[1], numbers[2], (numbers[3] if len(numbers) > 3 else 1.0)


def measure(image: Image.Image, box: dict):
    """(ratio, text colour as drawn, background) for one element, or None when it cannot be read."""
    colour = parse_colour(box["color"])
    if colour is None:
        return None
    r, g, b, alpha = colour
    alpha *= box.get("opacity", 1)
    if alpha < 0.05:
        return None
    x0, y0 = int(box["x"]) + 1, int(box["y"]) + 1
    x1, y1 = int(box["x"] + box["w"]) - 1, int(box["y"] + box["h"]) - 1
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, image.width), min(y1, image.height)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return None
    crop = image.crop((x0, y0, x1, y1))
    pixels = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
    distance = [((p[0] - r) ** 2 + (p[1] - g) ** 2 + (p[2] - b) ** 2) ** 0.5 for p in pixels]
    far = max(distance)
    behind = [p for p, d in zip(pixels, distance) if d >= 0.5 * far] or pixels
    background = tuple(statistics.median(p[i] for p in behind) for i in range(3))
    drawn = tuple(c * alpha + bg * (1 - alpha) for c, bg in zip((r, g, b), background))
    return ratio(drawn, background), drawn, background


def needed(box: dict) -> float:
    large = box["size"] >= 24 or (box["size"] >= 18.66 and box["weight"] >= 700)
    return 3.0 if large else 4.5


def check_known(folder: Path) -> bool:
    page = KNOWN.read_text(encoding="utf-8")
    # Text in a paragraph or an SVG <text>, and (Phase 4f) a field's placeholder.
    expected = {m.group(3).strip(): (m.group(1), float(m.group(2))) for m in re.finditer(
        r'data-expect="(\w+)" data-ratio="([\d.]+)"[^>]*>([^<]+)</(?:p|text)>', page)}
    expected.update({m.group(3).strip(): (m.group(1), float(m.group(2))) for m in re.finditer(
        r'<input data-expect="(\w+)" data-ratio="([\d.]+)" placeholder="([^"]+)"', page)})
    data = json.loads(next(folder.glob("*_known.json")).read_text(encoding="utf-8"))
    image = Image.open(next(folder.glob("*_known.png"))).convert("RGB")
    ok = True
    for box in data["boxes"]:
        if box["text"] not in expected:
            continue
        verdict, stated = expected[box["text"]]
        got = measure(image, box)
        passed = got is not None and got[0] >= needed(box)
        right = passed == (verdict == "pass")
        ok &= right
        print(f"{'OK  ' if right else 'WRONG'} {box['text'][:44]:44s} measured {got[0] if got else float('nan'):5.2f}"
              f" stated {stated:5.2f} expected {verdict}")
    missing = set(expected) - {b["text"] for b in data["boxes"]}
    if missing:
        print("not read:", missing)
    return ok and not missing


def check_pages(folder: Path) -> int:
    failures = 0
    pages = sorted(p for p in folder.glob("*.json") if not p.name.endswith("_known.json"))
    for page in pages:
        data = json.loads(page.read_text(encoding="utf-8"))
        image = Image.open(page.with_suffix(".png")).convert("RGB")
        seen = set()
        for box in data["boxes"]:
            if box["x"] + box["w"] <= 0 or box["x"] >= data["width"]:
                continue  # off the page, such as a closed drawer
            got = measure(image, box)
            if got is None or got[0] >= needed(box):
                continue
            key = (box["text"], box["color"])
            if key in seen:
                continue
            seen.add(key)
            failures += 1
            drawn = "#%02x%02x%02x" % tuple(int(c) for c in got[1])
            behind = "#%02x%02x%02x" % tuple(int(c) for c in got[2])
            print(f"{page.stem}: {got[0]:.2f} < {needed(box)} \"{box['text'][:50]}\" {drawn} on {behind} "
                  f"({box['size']:.0f}px)")
    print(f"\n{len(pages)} page(s), {failures} text colour(s) below WCAG AA")
    return failures


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if any(folder.glob("*_known.json")):
        sys.exit(0 if check_known(folder) else 1)
    sys.exit(1 if check_pages(folder) else 0)
