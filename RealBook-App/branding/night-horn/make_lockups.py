#!/usr/bin/env python3
"""Build the Night Horn lockups (horizontal + stacked) from the mark master.

The wordmark is outlined from SF Pro Rounded - the face the app's interface
already uses - by instancing the variable font and converting glyphs to paths,
so the lockups contain no live text and scale anywhere.

Two lockups, each with its own type size, because they are two different jobs:

  horizontal  mark, gap, wordmark at the full cap height, on one baseline.
              The wide one, for a header or a document footer.
  stacked     mark centred over a SHAFTED-DOWN wordmark. The wordmark cannot
              keep its full size here: at cap 78 it is 939 units wide, nearly
              four times the mark, so it would run far outside the mark's own
              width and read as a separate thing rather than one lockup. It is
              scaled so the wordmark sits just wider than the mark, which is
              what makes a stacked lockup read as a single unit.

Licensing: SF Pro is licensed for Apple-platform UI use, not for redistribution
as artwork. For print, trademark or third-party use, redraw the lettering or
license a logo face. This is stated in the usage guide.
"""
import os
import re
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/System/Library/Fonts/SFNSRounded.ttf"
MARK = os.path.join(HERE, "night-horn.svg")

MARK_H = 256.0          # the mark's own canvas
CAP = 78.0              # cap height of the outlined wordmark, horizontal lockup
GAP_H = 60.0            # mark to wordmark, horizontal lockup
GAP_V = 46.0            # mark to wordmark, stacked lockup
PAD_R = 18.0            # right-hand air, so the lockup never touches its box
PAD_X = 24.0            # side air on the stacked lockup
PAD_B = 30.0            # air below the wordmark's baseline, stacked lockup
STACK_W = 360.0         # how wide the wordmark sits under the mark, stacked


def _round(d):
    """Path data at 2 decimals: enough for print, and a far smaller file."""
    return re.sub(r"-?\d+\.\d{3,}", lambda m: f"{float(m.group(0)):.2f}", d)


def load(weight):
    f = TTFont(FONT)
    f = instantiateVariableFont(f, {"wght": weight}, inplace=True, updateFontNames=False)
    return f


def word_path(font, text, size):
    """Glyph outlines for `text`, scaled so the cap height is `size`."""
    upem = font["head"].unitsPerEm
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    os2 = font["OS/2"]
    cap = getattr(os2, "sCapHeight", None) or int(upem * 0.7)
    s = size / cap

    pen_x = 0
    ds = []
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            pen_x += int(upem * 0.4)
            continue
        spen = SVGPathPen(gs)
        tpen = TransformPen(spen, Transform(s, 0, 0, -s, pen_x * s, 0))
        gs[gname].draw(tpen)
        d = spen.getCommands()
        if d:
            ds.append(d)
        pen_x += hmtx[gname][0]
    return " ".join(_round(d) for d in ds), pen_x * s


def wordmark(reg, semi, size):
    """The two-word wordmark at one cap height: (RealBook, x, Navigator, x, width)."""
    d_rb, w_rb = word_path(semi, "RealBook", size)
    d_nav, w_nav = word_path(reg, "Navigator", size)
    space = word_path(reg, " ", size)[1]
    return d_rb, w_rb, d_nav, w_rb + space, w_rb + space + w_nav


def build():
    reg = load(400)
    semi = load(600)

    # ---- horizontal: mark, gap, wordmark at the full size, one baseline
    d_rb, _w_rb, d_nav, nav_x, word_w = wordmark(reg, semi, CAP)
    hw = MARK_H + GAP_H + word_w + PAD_R
    baseline = MARK_H / 2 + CAP / 2
    hor = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {hw:.0f} {MARK_H:.0f}" role="img" aria-labelledby="th">
  <title id="th">RealBook Navigator</title>
  @@MARK@@
  <g fill="#000" transform="translate({MARK_H + GAP_H:.1f} {baseline:.1f})">
    <path d="{d_rb}"/>
    <g transform="translate({nav_x:.1f} 0)"><path d="{d_nav}"/></g>
  </g>
</svg>
'''

    # ---- stacked: mark centred over a smaller wordmark, the pair centred
    cap_s = CAP * STACK_W / word_w
    sd_rb, _sw_rb, sd_nav, s_nav_x, sw = wordmark(reg, semi, cap_s)
    SW = max(MARK_H, sw) + 2 * PAD_X
    sh = MARK_H + GAP_V + cap_s + PAD_B
    mark_x = (SW - MARK_H) / 2
    word_x = (SW - sw) / 2
    st = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW:.0f} {sh:.0f}" role="img" aria-labelledby="ts">
  <title id="ts">RealBook Navigator</title>
  <g transform="translate({mark_x:.1f} 0)">@@MARK@@</g>
  <g fill="#000" transform="translate({word_x:.1f} {MARK_H + GAP_V + cap_s:.1f})">
    <path d="{sd_rb}"/>
    <g transform="translate({s_nav_x:.1f} 0)"><path d="{sd_nav}"/></g>
  </g>
</svg>
'''

    with open(MARK) as fh:
        mark = fh.read()
    # lift the master's <g> out and inline it, so no <use>/<symbol> is needed
    gstart = mark.index('<g fill="#000"')
    gend = mark.rindex("</g>") + 4
    MARK_G = mark[gstart:gend]

    out = (("night-horn-horizontal.svg", hor, hw, MARK_H),
           ("night-horn-stacked.svg", st, SW, sh))
    for name, svg, w, h in out:
        with open(os.path.join(HERE, name), "w") as fh:
            fh.write(svg.replace("@@MARK@@", MARK_G))
        print(f"wrote {name}  {w:.0f}x{h:.0f}")

    print(f"horizontal wordmark {word_w:.1f} wide at cap {CAP:.0f}")
    print(f"stacked wordmark {sw:.1f} wide at cap {cap_s:.1f}")


if __name__ == "__main__":
    build()
