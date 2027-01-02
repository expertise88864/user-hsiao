#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Draw the site's logo in every size it is served (owner chose draft D, 2027-01-01, D-34).

The mark is H, M and C, each in its own square of a two by two grid, with an
almond-shaped eye in the fourth (a round one next to the C read as "HMCO"). It
shares its geometry with the ChenDermatologist mark. Small sizes use a heavier stroke, or the letters break
up, and drop the catchlight, which would be less than a pixel.

    python _gen_logo.py           # writes icon.svg, the PNGs and favicon.ico
    python _gen_logo.py --pages   # puts the mark without a ground into every page header

The header mark is inline, so its letters can follow the theme (app.css, .hs-logo).

Local authoring work, like the share cards: needs Pillow, never runs in CI.
Browsers keep /icon.svg for 30 days, so pages ask for /icon.svg?v=2: when the
drawing changes, raise that number everywhere (git grep "icon.svg?v=").
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAPER, INK, IRIS = "#fdfcfa", "#2f4a66", "#8fb3d4"
CELL, STEP = 92, 108          # a square, and the distance to the next one: the mark is 200 wide
PUPIL, GLINT, GLINT_AT = 20, 6, -7      # radii, and the catchlight's offset from the centre
EYE_HALF, EYE_CURVE = 48, 78            # half the eye's width; how far its two curves are pulled up and down


def m_arms(w: float) -> list[tuple[float, float]]:
    """The V of the M, cut level with the top of its legs."""
    half, drop = CELL / 2, 54.0
    side = w * (half ** 2 + drop ** 2) ** .5 / drop       # stroke width measured along the top
    return [(0, 0), (side, 0), (half, drop - side * drop / half), (CELL - side, 0), (CELL, 0), (half, drop)]


def svg_mark(w: float, letters: str = INK) -> str:
    r, m, far = CELL / 2, w / 2, CELL - w / 2
    a = r - m
    arms = "L".join(f"{x + STEP:.2f} {y:.2f}" for x, y in m_arms(w))
    line = (f"M{m:g} 0V{CELL}M{far:g} 0V{CELL}M{m:g} {r:g}H{far:g}"
            f"M{STEP + m:g} 0V{CELL}M{STEP + far:g} 0V{CELL}"
            f"M{CELL} {STEP + m:g}H{r:g}A{a:g} {a:g} 0 0 0 {r:g} {STEP + far:g}H{CELL}")
    centre = f"{STEP + r:g}"
    glint = f"{STEP + r + GLINT_AT:g}"
    return (f'<path d="{line}" fill="none" stroke="{letters}" stroke-width="{w}"/><path d="M{arms}Z" fill="{letters}"/>'
            f'<path d="M{STEP + r - EYE_HALF:g} {centre}Q{centre} {STEP + r - EYE_CURVE:g} {STEP + r + EYE_HALF:g} {centre}'
            f'Q{centre} {STEP + r + EYE_CURVE:g} {STEP + r - EYE_HALF:g} {centre}Z" fill="{IRIS}"/>'
            f'<circle cx="{centre}" cy="{centre}" r="{PUPIL}" fill="{INK}"/>'
            f'<circle cx="{glint}" cy="{glint}" r="{GLINT}" fill="{PAPER}"/>')


def header_mark() -> str:
    """The mark for the page header: no ground, and letters in the colour of the element."""
    return (f'<svg class="hs-logo w-9 h-9 flex-shrink-0" width="36" height="36" viewBox="-8 -8 216 216" '
            f'color="{INK}" aria-hidden="true">{svg_mark(14, "currentColor")}</svg>')


HEADER_MARK = re.compile(r'<svg\b[^>]*\bclass="hs-logo[^>]*>.*?</svg>|<img\b(?=[^>]*\bsrc="/icon\.svg\?v=\d+")(?=[^>]*\balt="HsiaoEye")[^>]*>', re.S)


def put_in_pages(root: Path = ROOT) -> int:
    """Chinese pages and the two page templates; the English mirror is generated from them."""
    import subprocess

    names = subprocess.run(["git", "ls-files", "-z", "*.html", "api/admin/_new.js", "new-article.py"], cwd=root,
                           capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    done = 0
    for name in filter(None, names):
        if name.startswith("en/"):       # written by _gen_en_pages.py, which has its own attribute order
            continue
        old = (root / name).read_bytes().decode("utf-8")
        new = HEADER_MARK.sub(lambda _: header_mark(), old)
        if new != old:
            (root / name).write_bytes(new.encode("utf-8"))
            done += 1
    return done


def draw_mark(im, x: float, y: float, size: float, w: float, glint: bool) -> None:
    """Paint the mark on a Pillow image, `size` pixels wide (draw large, then scale down)."""
    from PIL import ImageDraw

    d, k, r = ImageDraw.Draw(im), size / 200, CELL / 2

    def box(cx, cy, x0, y0, x1, y1):
        return [x + (cx * STEP + x0) * k, y + (cy * STEP + y0) * k, x + (cx * STEP + x1) * k, y + (cy * STEP + y1) * k]

    def disc(offset, radius, fill):
        c = r + offset
        d.ellipse(box(1, 1, c - radius, c - radius, c + radius, c + radius), fill=fill)
    for cx in (0, 1):                                             # the legs of H and M
        d.rectangle(box(cx, 0, 0, 0, w, CELL), fill=INK)
        d.rectangle(box(cx, 0, CELL - w, 0, CELL, CELL), fill=INK)
    d.rectangle(box(0, 0, 0, r - w / 2, CELL, r + w / 2), fill=INK)
    d.polygon([(x + (STEP + px) * k, y + py * k) for px, py in m_arms(w)], fill=INK)
    d.arc(box(0, 1, 0, 0, CELL, CELL), 90, 270, fill=INK, width=round(w * k))
    d.rectangle(box(0, 1, r, 0, CELL, w), fill=INK)
    d.rectangle(box(0, 1, r, CELL - w, CELL, CELL), fill=INK)
    lid = [(EYE_HALF * (2 * t - 1), 2 * t * (1 - t) * EYE_CURVE) for t in (i / 64 for i in range(65))]
    at = STEP + r
    d.polygon([(x + (at + px) * k, y + (at - py) * k) for px, py in lid]
              + [(x + (at + px) * k, y + (at + py) * k) for px, py in reversed(lid)], fill=IRIS)
    disc(0, PUPIL, INK)
    if glint:
        disc(GLINT_AT, GLINT, PAPER)


def tile(size: int, part: float, w: float, corner: float = 0):
    """A square icon: paper ground, the mark filling `part` of the width."""
    from PIL import Image, ImageDraw

    big = size * 8 if size > 64 else size * 32
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, big - 1, big - 1), radius=big * corner, fill=PAPER)
    draw_mark(im, big * (1 - part) / 2, big * (1 - part) / 2, big * part, w, glint=size > 32)
    return im.resize((size, size), Image.LANCZOS)


def main(out: Path = ROOT) -> None:
    pad = 24
    side = 200 + 2 * pad
    (out / "icon.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad} {-pad} {side} {side}">'
        f'<rect x="{-pad}" y="{-pad}" width="{side}" height="{side}" rx="44" fill="{PAPER}"/>'
        f'{svg_mark(14)}</svg>\n', encoding="utf-8", newline="\n")
    small = {16: tile(16, .88, 20, .18), 32: tile(32, .88, 17, .18)}
    for size, im in small.items():
        im.save(out / f"icon-{size}.png", optimize=True)
    tile(48, .81, 14, .18).save(out / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)],
                                append_images=[small[32], small[16]])
    # Phones cut these to their own shape (a circle, on Android), so the ground reaches the edge.
    for name, size in (("apple-touch-icon", 180), ("icon-192", 192), ("icon-512", 512)):
        tile(size, .55, 12).convert("RGB").save(out / f"{name}.png", optimize=True)


if __name__ == "__main__":
    if "--pages" in sys.argv[1:]:
        print(f"{put_in_pages()} pages changed")
    else:
        main()
