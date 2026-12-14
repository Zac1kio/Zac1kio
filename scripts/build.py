#!/usr/bin/env python3
"""Builds the profile poster (assets/poster.svg), the link chips and README.md.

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
TITLE = "# ZACK // GAME + PRODUCT DESIGN"
SUBTITLE = "EXPERIENCE > APPEARANCE [VOL.1] |"
TAG = "GAME FEEL"
CONFIG = [
    "[ZAC1KIO] /* KUWAIT · UTC+3 */ = {",
    "FOUNDER: 'AKIO.GG'",
    "CO-FOUNDER: 'SØRA INTERACTIVE'",
    "ALSO: 'BLOB. TOOLS'",
]
WORDS = ("roblox.", "ui/ux.")
VERTICAL = "experience before appearance ∞"
PARAMS = [
    ("STATUS", "shipping roblox games", "NOW"),
    ("CRAFT", "game feel + ui/ux", "FOCUS"),
    ("STACK", "luau · rojo · ts · figma", "TOOLS"),
]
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
SANS = Font("Geist-Regular.ttf", "s")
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


# ── poster ───────────────────────────────────────────────────────────────────
W, H = 1000, 720
CELL = 5                    # one dither pixel
OX, OY, R = 640, 330, 165   # the orb
RING = (272, 50, -16)       # rx, ry, tilt (deg)

CSS = (
    "@keyframes swing{from{transform:rotate(-75deg)}to{transform:rotate(35deg)}}"
    f".light{{transform-origin:{OX}px {OY}px;animation:swing 9s ease-in-out infinite alternate}}"
    "@keyframes tw{0%,100%{opacity:.15}50%{opacity:1}}"
    ".tw0{animation:tw 3.1s ease-in-out infinite}.tw1{animation:tw 4.3s ease-in-out -1.4s infinite}"
    ".tw2{animation:tw 2.6s ease-in-out -.7s infinite}.tw3{animation:tw 5.2s ease-in-out -2.6s infinite}"
    "@keyframes blink{50%{opacity:0}}.cur{animation:blink 1.1s steps(1) infinite}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def ring_point(theta_deg: float, scale: float = 1.0):
    rx, ry, tilt = RING
    t, a = math.radians(theta_deg), math.radians(tilt)
    x, y = rx * scale * math.cos(t), ry * scale * math.sin(t)
    return OX + x * math.cos(a) - y * math.sin(a), OY + x * math.sin(a) + y * math.cos(a)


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


FRAME = (515, 345, 150, 55)  # DT33: the bit of the poster shown again as ASCII


def ascii_frame(cols=58, rows=12):
    """Re-render the DT33 frame (orb, ring, halo) as ASCII, light from the upper right."""
    ramp = " .:-=+*#%@"
    fx, fy, fw, fh = FRAME
    rx, ry, tilt = RING
    a = math.radians(-tilt)
    lx, ly, lz = 0.55, -0.6, 0.58
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln

    def ring_dist(qx, qy, ex, ey):
        e = math.hypot(qx / ex, qy / ey) or 1e-6
        g = math.hypot(qx / (ex * ex * e), qy / (ey * ey * e)) or 1e-6
        return abs(e - 1) / g

    out = []
    for j in range(rows):
        line = []
        for i in range(cols):
            dx = fx + (i + .5) * fw / cols - OX
            dy = fy + (j + .5) * fh / rows - OY
            d = math.hypot(dx, dy)
            qx = dx * math.cos(a) - dy * math.sin(a)
            qy = dx * math.sin(a) + dy * math.cos(a)
            if d < R:
                nx, ny = dx / R, dy / R
                nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
                b = max(0.0, nx * lx + ny * ly + nz * lz)
                if d > R - 9:
                    b = max(b, .35)
            else:
                b = .2 * max(0.0, 1 - (d - R) / 80)
            if d >= R or qy > 0:  # ring is hidden behind the orb on its back half
                if ring_dist(qx, qy, rx, ry) < 4.5:
                    b = max(b, .85)
                elif ring_dist(qx, qy, rx + 22, ry + 6) < 2.5:
                    b = max(b, .5)
            line.append(ramp[min(len(ramp) - 1, int(b * len(ramp)))])
        out.append("".join(line).rstrip())
    return out


def poster() -> str:
    rng = random.Random(11)
    label = (f"Zack ({HANDLE}): game and product designer in Kuwait, mostly on Roblox. "
             "Founder of Akio.gg, co-founder of SØRA Interactive, also Blob. Tools.")
    d = Doc(W, H, label)
    d.css.append(CSS)
    rx, ry, tilt = RING
    d.defs.append(dither_filter())
    d.defs.append(
        f'<radialGradient id="halo"><stop offset=".55" stop-color="#2c2c2c"/><stop offset=".64" stop-color="#121212"/>'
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
                f'<ellipse cx="{OX}" cy="{OY}" rx="{rx}" ry="{ry}" stroke="#d0d0d0" stroke-width="8"/>'
                f'<ellipse cx="{OX}" cy="{OY}" rx="{rx + 22}" ry="{ry + 6}" stroke="#808080" stroke-width="4"/>'
                f'</g></g>')

    stars, star_pts = [], []
    while len(stars) < 46:
        sx, sy = rng.randrange(0, W // CELL) * CELL, rng.randrange(0, 110) * CELL
        if math.hypot(sx - OX, sy - OY) < R + 70 or sy > 560 or (sx < 520 and 300 < sy < 560):
            continue
        g = rng.choice(["#fff", "#fff", "#bbb"])
        stars.append(f'<rect class="tw{len(stars) % 4}" x="{sx}" y="{sy}" width="{CELL}" height="{CELL}" fill="{g}"/>')
        star_pts.append((sx, sy))

    scene = (
        f'<rect width="{W}" height="{H}" fill="#000"/>'
        f'<circle cx="{OX}" cy="{OY}" r="{R + 150}" fill="url(#halo)"/>'
        f'{"".join(stars)}'
        f'{ring()}'
        f'<g clip-path="url(#orb)"><rect x="{OX - R}" y="{OY - R}" width="{2 * R}" height="{2 * R}" fill="#000"/>'
        f'<circle cx="{OX}" cy="{OY}" r="{R - 4}" fill="none" stroke="#585858" stroke-width="10"/>'
        f'<g class="light"><circle cx="{OX + 95}" cy="{OY - 85}" r="{R + 75}" fill="url(#lit)"/></g></g>'
        f'{ring("front")}'
    )
    d.add(f'<rect width="{W}" height="{H}" fill="{BLUE}"/>')
    d.add(f'<g filter="url(#dither)">{scene}</g>')
    d.add(f'<rect width="{W}" height="{H}" filter="url(#grain)" opacity=".22"/>')

    # ── annotations (boxes + lines to one anchor) ──
    ax, ay = 915, 178
    marks = []
    rp = ring_point(28)
    marks.append(("RG03", rp[0], rp[1], 16))
    sp = min(star_pts, key=lambda p: math.hypot(p[0] - 300, p[1] - 140))
    marks.append(("PX04", sp[0] + CELL / 2, sp[1] + CELL / 2, 12))
    marks.append(("LT01", OX + 70, OY - 95, 14))
    marks.append(("0X33", 140, 300, 12))
    lines, boxes = [], []
    for lab, mx, my, s in marks:
        lines.append(f"M{n(mx)} {n(my)}L{ax} {ay}")
        boxes.append(f'<rect x="{n(mx - s / 2)}" y="{n(my - s / 2)}" width="{s}" height="{s}" fill="none" stroke="{WHITE}"/>')
        boxes.append(d.text(mx + s / 2 + 4, my + s / 2 + 11, lab, MONO, 10, WHITE, knock=2))
    # framed detail on the limb
    fx, fy, fw, fh = FRAME
    boxes.append(f'<rect x="{fx + .5}" y="{fy + .5}" width="{fw}" height="{fh}" fill="none" stroke="{WHITE}"/>')
    boxes.append(d.text(fx + 6, fy + 15, "DT33", MONO, 10, WHITE, knock=2))
    d.add(f'<path d="{"".join(lines)}" stroke="{WHITE}" stroke-opacity=".85" fill="none"/>')
    d.add(*boxes)

    # ── top left ──
    d.add(d.text(40, 66, TITLE, MONO_M, 24, WHITE, knock=3))
    d.add(d.text(40, 100, SUBTITLE, MONO, 15, WHITE, knock=3))
    tx = 40 + d.measure(SUBTITLE, MONO, 15) + 12
    tw = d.measure(TAG, MONO, 15) + 12
    d.add(f'<rect x="{n(tx)}" y="83.5" width="{n(tw)}" height="23" fill="{BLUE}" stroke="{WHITE}"/>')
    d.add(d.text(tx + 6, 100, TAG, MONO, 15, WHITE))
    d.add(d.text(tx + 6, 124, "GF07", MONO, 10, SOFT, knock=2))
    d.add(f'<path d="M{n(tx + tw)} 95.5H{ax - 40}L{ax} {ay}" stroke="{WHITE}" stroke-opacity=".85" fill="none"/>')

    # ── top right ──
    for i, line in enumerate(CONFIG):
        d.add(d.text(W - 40, 44 + i * 16, line, MONO, 11.5, WHITE, anchor="end", knock=2))
    d.add(d.text(W - 40, 150, "PROGRAM }", MONO, 11.5, WHITE, anchor="end", knock=2))
    d.add(d.text(W - 40, 166, "NO.∞", MONO, 11.5, WHITE, anchor="end", knock=2))

    # ── words ──
    d.add(f'<path d="M0 251.5H74" stroke="{WHITE}" stroke-width="1.5"/>')
    d.add(d.text(84, 262, WORDS[0], BOLD, 34, WHITE, track=-1.2, knock=4))
    d.add(d.text(W - 70, 470, WORDS[1], BOLD, 34, WHITE, anchor="end", track=-1.2, knock=4))
    d.add(d.text(36, 535, NAME, BOLD, 200, WHITE, track=-11, knock=6))

    # vertical line of copy on the right edge
    d.add(f'<g transform="translate({W - 22} 640) rotate(-90)">'
          f'{d.text(0, 0, VERTICAL, SANS, 21, WHITE, knock=3)}</g>')

    # ── params block ──
    y0 = 590
    d.add(d.text(40, y0, "{", MONO, 13, WHITE))
    d.add(d.text(56, y0 + 20, "[CORE PARAMS]", MONO, 12, SOFT))
    for i, (k, v, c) in enumerate(PARAMS):
        yy = y0 + 42 + i * 20
        d.add(d.text(56, yy, f"{k:<7}= ", MONO, 13, SOFT))
        d.add(d.text(56 + d.measure(f"{k:<7}= ", MONO, 13), yy, v, MONO_M, 13, WHITE))
        d.add(d.text(430, yy, f"// {c}", MONO, 11.5, SOFT))
    d.add(d.text(40, y0 + 42 + len(PARAMS) * 20, "}", MONO, 13, WHITE))
    cx = 40 + d.measure("}", MONO, 13) + 6
    d.add(f'<rect class="cur" x="{n(cx)}" y="{y0 + 42 + len(PARAMS) * 20 - 11}" width="7" height="13" fill="{WHITE}"/>')

    # ── ASCII zoom of the DT33 frame ──
    rows = ascii_frame()
    bx, by, bw, bh = 560, 575, 320, 125
    d.add(f'<rect x="{bx + .5}" y="{by + .5}" width="{bw}" height="{bh}" fill="{BLUE}" stroke="{WHITE}"/>')
    d.add(f'<path d="M{fx + fw} {fy + fh / 2 + .5}H{bx + 200.5}V{by}" stroke="{WHITE}" stroke-dasharray="2 3" fill="none"/>')
    d.add(d.text(bx + 8, by + 15, "DT33 → ASCII ×2", MONO, 9.5, SOFT))
    for j, row in enumerate(rows):
        d.add(d.text(bx + 10, by + 30 + j * 8, row, MONO, 8.6, WHITE))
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
    readme = (f'<p align="center">{img("poster", "100%", "zack. game + product designer, mostly on Roblox")}'
              f'{links}</p>\n')
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    for name in files:
        print(f"{name:12s} {len(files[name]) / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
