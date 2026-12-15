#!/usr/bin/env python3
"""Builds the profile banner (assets/poster.svg), the link chips and README.md.

    pip install fonttools
    python scripts/build.py

Edit the CONTENT block, run it, commit assets/ and README.md.
Text is turned into outlines (Geist / Geist Mono, SIL OFL) so it renders the
same for everyone. The orb is dithered live by an SVG filter (4x4 Bayer), so
its light can move while it stays 1-bit white on blue.
"""
from __future__ import annotations

import base64
import hashlib
import math
import random
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ROOT / "fonts"

# ── CONTENT ──────────────────────────────────────────────────────────────────
NAME = "zack."
HANDLE = "Zac1kio"
ROLE = "PROGRAMMER + UI/UX"
INFO = "FOUNDER @ AKIO.GG · CO-FOUNDER @ SØRA INTERACTIVE"
LINKS = [  # (file id, label, url)
    ("site", "zck.gg", "https://zck.gg"),
    ("akio", "akio.gg", "https://akio.gg"),
    ("x", "@Zac1kio", "https://x.com/Zac1kio"),
]

BLUE = "#2a2af2"
WHITE = "#ffffff"
SOFT = "#c9c9ff"  # secondary text on blue


# ── text as outlines ─────────────────────────────────────────────────────────
def n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Font:
    def __init__(self, file: str, key: str):
        self.tt = TTFont(FONTS / file)
        self.key = key
        self.cmap = self.tt.getBestCmap()
        self.gs = self.tt.getGlyphSet()
        self.upm = self.tt["head"].unitsPerEm
        self.hmtx = self.tt["hmtx"]
        self._paths: dict[str, str] = {}
        self._pairs = self._pair_subtables()

    def _pair_subtables(self):
        out = []
        if "GPOS" not in self.tt:
            return out
        t = self.tt["GPOS"].table
        idx = sorted({i for fr in t.FeatureList.FeatureRecord if fr.FeatureTag == "kern"
                      for i in fr.Feature.LookupListIndex})
        for i in idx:
            lk = t.LookupList.Lookup[i]
            for st in lk.SubTable:
                if lk.LookupType == 9:
                    st = st.ExtSubTable
                if type(st).__name__ == "PairPos":
                    out.append((st, {g: k for k, g in enumerate(st.Coverage.glyphs)}))
        return out

    def kern(self, a: str, b: str) -> int:
        for st, cov in self._pairs:
            if a not in cov:
                continue
            if st.Format == 1:
                for r in st.PairSet[cov[a]].PairValueRecord:
                    if r.SecondGlyph == b:
                        return getattr(r.Value1, "XAdvance", 0) or 0
            elif st.Format == 2:
                c1 = st.ClassDef1.classDefs.get(a, 0)
                c2 = st.ClassDef2.classDefs.get(b, 0)
                v = st.Class1Record[c1].Class2Record[c2].Value1
                x = (getattr(v, "XAdvance", 0) or 0) if v is not None else 0
                if x:
                    return x
        return 0

    def glyph(self, ch: str) -> str:
        return self.cmap.get(ord(ch)) or self.cmap[ord("?")]

    def path(self, g: str) -> str:
        if g not in self._paths:
            pen = SVGPathPen(self.gs, ntos=lambda v: str(round(v)))
            self.gs[g].draw(pen)
            self._paths[g] = pen.getCommands()
        return self._paths[g]

    def layout(self, s: str, track: float = 0.0):
        out, x, prev = [], 0.0, None
        for ch in s:
            g = self.glyph(ch)
            if prev:
                x += self.kern(prev, g)
            out.append((g, x))
            x += self.hmtx[g][0] + track
            prev = g
        return out, (x - track if s else 0.0)


MONO = Font("GeistMono-Regular.ttf", "m")
MONO_M = Font("GeistMono-Medium.ttf", "n")
BOLD = Font("Geist-Bold.ttf", "b")


class Doc:
    def __init__(self, w: float, h: float, label: str):
        self.w, self.h, self.label = w, h, label
        self.defs: list[str] = []
        self.css: list[str] = []
        self.glyphs: dict[str, str] = {}
        self.parts: list[str] = []

    def add(self, *s: str):
        self.parts.extend(s)

    def _gid(self, font: Font, g: str) -> str:
        i = f"{font.key}{font.tt.getGlyphID(g)}"
        if i not in self.glyphs:
            self.glyphs[i] = font.path(g)
        return i

    def measure(self, s: str, font: Font, size: float, track: float = 0.0) -> float:
        k = size / font.upm
        return font.layout(s, track / k)[1] * k

    def text(self, x, y, s, font, size, fill=WHITE, anchor="start", track=0.0, knock=0.0, extra="") -> str:
        """knock: px of BLUE outline behind the glyphs, to lift text off the dither."""
        k = size / font.upm
        glyphs, wu = font.layout(s, track / k)
        w = wu * k
        if anchor == "end":
            x -= w
        elif anchor == "middle":
            x -= w / 2
        uses = "".join(f'<use href="#{self._gid(font, g)}" x="{round(gx)}"/>'
                       for g, gx in glyphs if font.path(g))
        tf = f'transform="translate({n(x)} {n(y)}) scale({k:.5f} {-k:.5f})"'
        out = f'<g fill="{fill}" {tf}{extra}>{uses}</g>'
        if knock:  # all outlines first, so no glyph's outline covers its neighbour
            out = (f'<g fill="{BLUE}" stroke="{BLUE}" stroke-width="{round(2 * knock / k)}" '
                   f'stroke-linejoin="round" {tf}>{uses}</g>') + out
        return out

    def render(self) -> str:
        glyphs = "".join(f'<path id="{i}" d="{d}"/>' for i, d in self.glyphs.items())
        css = f"<style>{''.join(self.css)}</style>" if self.css else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f'viewBox="0 0 {n(self.w)} {n(self.h)}" width="{n(self.w)}" height="{n(self.h)}" '
                f'role="img" aria-label="{esc(self.label)}"><title>{esc(self.label)}</title>{css}'
                f"<defs>{''.join(self.defs)}{glyphs}</defs>{''.join(self.parts)}</svg>\n")


# ── banner ───────────────────────────────────────────────────────────────────
W, H = 1000, 300
CELL = 5                    # one dither pixel
OX, OY, R = 775, 150, 105   # the orb
RING = (175, 32, -16)       # rx, ry, tilt (deg)

CSS = (
    "@keyframes swing{from{transform:rotate(-75deg)}to{transform:rotate(35deg)}}"
    f".light{{transform-origin:{OX}px {OY}px;animation:swing 9s ease-in-out infinite alternate}}"
    "@keyframes tw{0%,100%{opacity:.15}50%{opacity:1}}"
    ".tw0{animation:tw 3.1s ease-in-out infinite}.tw1{animation:tw 4.3s ease-in-out -1.4s infinite}"
    ".tw2{animation:tw 2.6s ease-in-out -.7s infinite}.tw3{animation:tw 5.2s ease-in-out -2.6s infinite}"
    "@keyframes blink{50%{opacity:0}}.cur{animation:blink 1.1s steps(1) infinite}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def dither_filter() -> str:
    bayer = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
    cells = "".join(f'<rect x="{x * CELL}" y="{y * CELL}" width="{CELL}" height="{CELL}" fill="rgb({v},{v},{v})"/>'
                    for y, row in enumerate(bayer) for x, b in enumerate(row)
                    for v in [round((b + .5) / 16 * 255)])
    t = 4 * CELL
    tile = f'<svg xmlns="http://www.w3.org/2000/svg" width="{t}" height="{t}" shape-rendering="crispEdges">{cells}</svg>'
    uri = "data:image/svg+xml;base64," + base64.b64encode(tile.encode()).decode()
    r, g, b = (int(BLUE[i:i + 2], 16) / 255 for i in (1, 3, 5))
    # 1-bit: white where glow + threshold >= 1, else blue
    return (f'<filter id="dither" filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" x="0" y="0" '
            f'width="{W}" height="{H}" color-interpolation-filters="sRGB">'
            f'<feImage href="{uri}" xlink:href="{uri}" x="0" y="0" width="{t}" height="{t}" result="cell"/>'
            f'<feTile in="cell" result="thr"/>'
            f'<feComposite in="SourceGraphic" in2="thr" operator="arithmetic" k1="0" k2=".5" k3=".5" k4="0"/>'
            f'<feComponentTransfer><feFuncR type="discrete" tableValues="{n(r)} 1"/>'
            f'<feFuncG type="discrete" tableValues="{n(g)} 1"/><feFuncB type="discrete" tableValues="{n(b)} 1"/>'
            f'</feComponentTransfer></filter>')


def poster() -> str:
    rng = random.Random(11)
    label = f"Zack ({HANDLE}): programmer + UI/UX. Founder of Akio.gg, co-founder of SØRA Interactive."
    d = Doc(W, H, label)
    d.css.append(CSS)
    rx, ry, tilt = RING
    d.defs.append(dither_filter())
    d.defs.append(
        f'<radialGradient id="halo"><stop offset=".7" stop-color="#262626"/><stop offset=".8" stop-color="#0e0e0e"/>'
        f'<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="lit"><stop offset="0" stop-color="#fff"/><stop offset=".3" stop-color="#e6e6e6"/>'
        f'<stop offset=".62" stop-color="#6a6a6a"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="orb"><circle cx="{OX}" cy="{OY}" r="{R}"/></clipPath>'
        f'<clipPath id="front"><rect x="{OX - rx - 40}" y="{OY}" width="{2 * rx + 80}" height="{ry + 40}"/></clipPath>'
        f'<filter id="grain" filterUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
        f'<feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="5"/>'
        f'<feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 1.4 -.62"/></filter>'
    )

    def ring(clip=""):
        c = f' clip-path="url(#{clip})"' if clip else ""
        return (f'<g transform="rotate({tilt} {OX} {OY})"><g{c} fill="none">'
                f'<ellipse cx="{OX}" cy="{OY}" rx="{rx}" ry="{ry}" stroke="#d0d0d0" stroke-width="6"/>'
                f'<ellipse cx="{OX}" cy="{OY}" rx="{rx + 16}" ry="{ry + 5}" stroke="#808080" stroke-width="3"/>'
                f'</g></g>')

    stars = []
    while len(stars) < 26:
        sx, sy = rng.randrange(0, W // CELL) * CELL, rng.randrange(0, H // CELL) * CELL
        if math.hypot(sx - OX, sy - OY) < R + 60 or (sx < 470 and 30 < sy < 275):
            continue  # keep clear of the orb and the text
        g = rng.choice(["#fff", "#fff", "#bbb"])
        stars.append(f'<rect class="tw{len(stars) % 4}" x="{sx}" y="{sy}" width="{CELL}" height="{CELL}" fill="{g}"/>')

    lx, ly, lr = OX + .58 * R, OY - .52 * R, 1.45 * R
    scene = (
        f'<rect width="{W}" height="{H}" fill="#000"/>'
        f'<circle cx="{OX}" cy="{OY}" r="{round(1.45 * R)}" fill="url(#halo)"/>'
        f'{"".join(stars)}'
        f'{ring()}'
        f'<g clip-path="url(#orb)"><rect x="{OX - R}" y="{OY - R}" width="{2 * R}" height="{2 * R}" fill="#000"/>'
        f'<circle cx="{OX}" cy="{OY}" r="{R - 3}" fill="none" stroke="#585858" stroke-width="7"/>'
        f'<g class="light"><circle cx="{n(lx)}" cy="{n(ly)}" r="{n(lr)}" fill="url(#lit)"/></g></g>'
        f'{ring("front")}'
    )
    d.add(f'<rect width="{W}" height="{H}" fill="{BLUE}"/>')
    d.add(f'<g filter="url(#dither)">{scene}</g>')
    d.add(f'<rect width="{W}" height="{H}" filter="url(#grain)" opacity=".22"/>')

    # name + two lines of info, nothing else
    d.add(d.text(38, 168, NAME, BOLD, 150, WHITE, track=-8, knock=5))
    d.add(d.text(46, 214, ROLE, MONO_M, 18, WHITE, knock=3))
    cx = 46 + d.measure(ROLE, MONO_M, 18) + 6
    d.add(f'<rect class="cur" x="{n(cx)}" y="200" width="9" height="16" fill="{WHITE}"/>')
    d.add(d.text(46, 240, INFO, MONO, 12, SOFT, knock=2))
    return d.render()


# ── link chips ───────────────────────────────────────────────────────────────
def chip(i: int, label: str) -> str:
    Wc, Hc, top = W / 3, 56, 10
    x0 = 0 if i == 0 else 4.5
    x1 = Wc - 4.5 if i < 2 else Wc
    d = Doc(Wc, Hc, label)
    d.add(f'<rect x="{n(x0)}" y="{top}" width="{n(x1 - x0)}" height="{Hc - top}" fill="{BLUE}"/>')
    cy = top + (Hc - top) / 2 + 5
    d.add(d.text(x0 + 18, cy, f"0{i + 1}", MONO, 12, SOFT))
    d.add(d.text(x0 + 52, cy, label, MONO_M, 15, WHITE))
    d.add(d.text(x1 - 18, cy, "↗", MONO, 15, WHITE, anchor="end"))
    return d.render()


# ── build ────────────────────────────────────────────────────────────────────
def main():
    ASSETS.mkdir(exist_ok=True)
    files = {"poster": poster()}
    for i, (key, label, _url) in enumerate(LINKS):
        files[f"link-{key}"] = chip(i, label)
    ver = {}
    for name, svg in files.items():
        (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
        ver[name] = hashlib.sha1(svg.encode()).hexdigest()[:10]

    def img(name, width, alt):
        return f'<img src="./assets/{name}.svg?v={ver[name]}" width="{width}" alt="{esc(alt)}">'

    links = "".join(f'<a href="{url}">{img(f"link-{key}", "33.33%", label)}</a>' for key, label, url in LINKS)
    readme = (f'<p align="center">{img("poster", "100%", "zack. programmer + UI/UX")}'
              f'{links}</p>\n')
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    for name in files:
        print(f"{name:12s} {len(files[name]) / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
