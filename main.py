#!/usr/bin/env python3
"""Snowman on His First Beach Job: The Melting Ice Cream Seller.

A cheerful snowman works his very first shift as a beach ice-cream
vendor. He holds one perfect three-scoop cone high, gives the customers
a brave thumbs-up, and grins with all his teeth while the huge smiling
sun melts him into a puddle. A worried crab customer holds up a gold
coin, not entirely sure the seller will last until the sale is done.

Pure Python 3 standard library: no dependencies, no network, fully
deterministic. The scene is painted by hand on a 2x supersampled canvas
(scanline fills, stamped strokes) and box-downsampled to a smooth,
anti-aliased 1024x1024 PNG.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024          # final image edge, in pixels
SS = 2               # supersampling factor for anti-aliasing
W = SIZE * SS        # working canvas edge

# ---------------------------------------------------------------- palette
INK = (22, 50, 74)          # deep navy outline used everywhere
SKY_TOP = (62, 172, 238)
SKY_LOW = (190, 236, 255)
SEA_TOP = (18, 178, 190)
SEA_LOW = (10, 148, 168)
SAND_TOP = (252, 226, 168)
SAND_LOW = (244, 198, 128)
SNOW = (255, 255, 255)
SNOW_SHADE = (214, 238, 250)
MELT = (140, 214, 248)
MELT_DEEP = (84, 178, 232)
RED = (244, 84, 78)
RED_DARK = (205, 52, 52)
CREAM = (255, 243, 214)
PINK = (255, 150, 178)
MINT = (140, 232, 190)
CHERRY = (224, 36, 58)
CONE = (232, 168, 92)
CONE_DARK = (196, 128, 60)
CARROT = (250, 132, 40)
CARROT_DARK = (216, 96, 22)
SCARF = (52, 128, 224)
SCARF_DARK = (36, 98, 188)
WOOD = (128, 82, 46)
GLOVE = (150, 92, 52)
SUN = (255, 206, 64)
SUN_DEEP = (255, 170, 40)
HEAT = (250, 140, 44)
CRAB = (250, 116, 64)
CRAB_DARK = (224, 84, 40)
GOLD = (255, 210, 64)
GOLD_DARK = (232, 168, 28)
CHEEK = (255, 172, 190)
MOUTH = (128, 36, 52)
TONGUE = (255, 140, 160)


def lerp(a, b, t):
    """Blend two RGB colours; t=0 gives a, t=1 gives b."""
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


class Canvas:
    """A tiny RGB raster with scanline fills, in supersampled pixels.

    All public drawing methods take coordinates in final-image pixels
    (0..1024) and scale internally, so the scene code below reads like
    a sketch on graph paper.
    """

    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(W)]

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, colour):
        """Paint one horizontal run of solid colour (canvas pixels)."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        row[x0 * 3:(x1 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def blend_span(self, y, x0, x1, colour, alpha):
        """Paint a translucent run (used for soft shadows)."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        row = self.rows[y]
        keep = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = x * 3
            row[i] = int(row[i] * keep + colour[0] * alpha)
            row[i + 1] = int(row[i + 1] * keep + colour[1] * alpha)
            row[i + 2] = int(row[i + 2] * keep + colour[2] * alpha)

    # -- filled shapes -------------------------------------------------
    def rect(self, x, y, w, h, colour):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS) - 1, colour)

    def gradient_band(self, y0, y1, top, bottom):
        """Vertical colour gradient between two heights."""
        steps = max(1, int((y1 - y0) * SS))
        for i in range(steps):
            colour = lerp(top, bottom, i / steps)
            self.span(int(y0 * SS) + i, 0, W - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour, alpha=None):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            if alpha is None:
                self.span(yy, int(cx - half), int(cx + half), colour)
            else:
                self.blend_span(yy, int(cx - half), int(cx + half),
                                colour, alpha)

    def circle(self, cx, cy, r, colour, alpha=None):
        self.ellipse(cx, cy, r, r, colour, alpha)

    def polygon(self, points, colour):
        """Even-odd scanline polygon fill."""
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, int(nodes[i]), int(nodes[i + 1]), colour)

    def rrect(self, x, y, w, h, r, colour):
        """Rounded rectangle, filled scanline by scanline."""
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            inset = 0.0
            if fy < y + r:
                d = (y + r) - fy
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            elif fy > y + h - r:
                d = fy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            self.span(yy, int((x + inset) * SS),
                      int((x + w - inset) * SS) - 1, colour)

    # -- strokes -------------------------------------------------------
    def stamp(self, cx, cy, r, colour):
        self.circle(cx, cy, r, colour)

    def line(self, x1, y1, x2, y2, width, colour):
        """Thick round-capped line, stamped along its length."""
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                       width / 2.0, colour)

    def polyline(self, points, width, colour):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1], width, colour)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, colour):
        """Elliptical arc stroke; angles in degrees, 0 = east, CW."""
        sweep = end_deg - start_deg
        steps = max(8, int(abs(sweep) / 1.2))
        for i in range(steps + 1):
            a = math.radians(start_deg + sweep * i / steps)
            self.stamp(cx + rx * math.cos(a), cy + ry * math.sin(a),
                       width / 2.0, colour)

    def ellipse_outline(self, cx, cy, rx, ry, width, colour):
        self.arc(cx, cy, rx, ry, 0, 360, width, colour)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, width=5):
        self.ellipse(cx, cy, rx + width / 2, ry + width / 2, INK)
        self.ellipse(cx, cy, rx, ry, fill)

    def outlined_polygon(self, points, fill, width=5):
        self.polygon(points, fill)
        ring = points + [points[0]]
        self.polyline(ring, width, INK)

    def outlined_rrect(self, x, y, w, h, r, fill, width=5):
        self.rrect(x - width / 2, y - width / 2,
                   w + width, h + width, r + width / 2, INK)
        self.rrect(x, y, w, h, r, fill)


# ---------------------------------------------------------------- motifs
def droplet(cv, cx, cy, size, colour=MELT):
    """A flying melt droplet: round bottom, pointed top, tiny shine."""
    cv.polygon([(cx, cy - size * 1.7),
                (cx - size * 0.85, cy + size * 0.25),
                (cx + size * 0.85, cy + size * 0.25)], INK)
    cv.circle(cx, cy + size * 0.3, size + 2.5, INK)
    cv.polygon([(cx, cy - size * 1.45),
                (cx - size * 0.62, cy + size * 0.25),
                (cx + size * 0.62, cy + size * 0.25)], colour)
    cv.circle(cx, cy + size * 0.3, size, colour)
    cv.circle(cx - size * 0.32, cy + size * 0.05, size * 0.28, SNOW)


def sparkle(cv, cx, cy, size, colour=GOLD):
    """Four-pointed glint, the classic 'fresh and perfect' mark."""
    pts = [(cx, cy - size), (cx + size * 0.28, cy - size * 0.28),
           (cx + size, cy), (cx + size * 0.28, cy + size * 0.28),
           (cx, cy + size), (cx - size * 0.28, cy + size * 0.28),
           (cx - size, cy), (cx - size * 0.28, cy - size * 0.28)]
    cv.polygon(pts, colour)


def heat_wave(cv, cx, cy, height=110, colour=HEAT, width=9):
    """One wavy orange line of rising heat shimmer."""
    pts = []
    steps = 26
    for i in range(steps + 1):
        t = i / steps
        pts.append((cx + 15 * math.sin(t * math.pi * 2.6),
                    cy + height / 2 - t * height))
    cv.polyline(pts, width, colour)


def cloud(cv, cx, cy, scale=1.0):
    for dx, dy, r in ((-58, 10, 40), (-18, -16, 52), (34, -8, 46),
                      (72, 12, 34), (4, 16, 44)):
        cv.circle(cx + dx * scale, cy + dy * scale, r * scale, SNOW)


def bird(cv, cx, cy, size=34):
    """A distant gull: two shallow arcs meeting in the middle."""
    cv.arc(cx - size / 2, cy, size / 2, size * 0.42, 195, 345, 5, INK)
    cv.arc(cx + size / 2, cy, size / 2, size * 0.42, 195, 345, 5, INK)


def scoop(cv, cx, cy, r, colour):
    """One ice-cream scoop with a wavy melting skirt at its base."""
    cv.outlined_ellipse(cx, cy, r, r * 0.94, colour)
    # scalloped skirt: three bumps along the bottom edge
    for dx in (-0.55, 0.0, 0.55):
        bx = cx + dx * r
        by = cy + r * 0.80
        cv.ellipse(bx, by, r * 0.27, r * 0.20, colour)
        cv.arc(bx, by, r * 0.27, r * 0.20, 10, 170, 4.5, INK)
    # drips escaping down both sides, the left one shorter
    cv.line(cx + r * 0.62, cy + r * 0.55, cx + r * 0.62, cy + r * 1.08,
            11, INK)
    cv.line(cx + r * 0.62, cy + r * 0.55, cx + r * 0.62, cy + r * 1.05,
            6, colour)
    cv.line(cx - r * 0.58, cy + r * 0.58, cx - r * 0.58, cy + r * 0.98,
            10, INK)
    cv.line(cx - r * 0.58, cy + r * 0.58, cx - r * 0.58, cy + r * 0.95,
            5.5, colour)
    cv.circle(cx - r * 0.58, cy + r * 1.02, r * 0.09, colour)
    # glossy highlight
    cv.ellipse(cx - r * 0.36, cy - r * 0.38, r * 0.20, r * 0.13, SNOW)


def waffle_cone(cv, cx, top_y, half_w, height):
    """The cone itself, with cross-hatched waffle lines clipped by eye."""
    tip = (cx, top_y + height)
    cv.outlined_polygon([(cx - half_w, top_y), (cx + half_w, top_y), tip],
                        CONE)
    cv.rrect(cx - half_w - 4, top_y - 9, half_w * 2 + 8, 15, 7, INK)
    cv.rrect(cx - half_w - 1, top_y - 6, half_w * 2 + 2, 10, 5, CONE_DARK)
    # diagonal hatch, shortened as the cone narrows toward the tip
    for t in (0.22, 0.45, 0.68):
        y = top_y + height * t
        w = half_w * (1 - t)
        cv.line(cx - w * 0.92, y - 16, cx + w * 0.55, y + 22, 4, CONE_DARK)
        cv.line(cx + w * 0.92, y - 16, cx - w * 0.55, y + 22, 4, CONE_DARK)


def mini_cone_icon(cv, cx, cy, scale=1.0):
    """Tiny cone emblem used on the hat and the apron pocket."""
    cv.polygon([(cx - 15 * scale, cy + 2 * scale),
                (cx + 15 * scale, cy + 2 * scale),
                (cx, cy + 34 * scale)], CONE)
    cv.circle(cx, cy - 8 * scale, 15 * scale, PINK)


def starfish(cv, cx, cy, r, angle=-90):
    pts = []
    for i in range(10):
        a = math.radians(angle + i * 36)
        rad = r if i % 2 == 0 else r * 0.48
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    cv.outlined_polygon(pts, (255, 150, 92), width=4)
    for dx, dy in ((0, 0), (-14, 8), (14, 8), (0, -18), (-8, 20), (8, 20)):
        cv.circle(cx + dx, cy + dy, 4, RED_DARK)


def shell(cv, cx, cy):
    cv.outlined_ellipse(cx, cy, 42, 28, (255, 214, 228))
    for dx in (-26, -13, 0, 13, 26):
        cv.polyline([(cx + dx * 0.25, cy + 24),
                     (cx + dx * 0.8, cy + 2),
                     (cx + dx, cy - 20)], 4, (238, 140, 180))


# ------------------------------------------------------------ background
def draw_background(cv):
    cv.gradient_band(0, 412, SKY_TOP, SKY_LOW)
    cv.gradient_band(412, 652, SEA_TOP, SEA_LOW)
    cv.gradient_band(652, SIZE, SAND_TOP, SAND_LOW)

    # sun: triangular rays, then a big contented face
    sx, sy = 862, 152
    for i in range(12):
        a = math.radians(i * 30 + 8)
        spread = math.radians(7)
        base_r, tip_r = 92, 150 if i % 2 == 0 else 132
        cv.polygon([
            (sx + base_r * math.cos(a - spread),
             sy + base_r * math.sin(a - spread)),
            (sx + tip_r * math.cos(a), sy + tip_r * math.sin(a)),
            (sx + base_r * math.cos(a + spread),
             sy + base_r * math.sin(a + spread))], SUN_DEEP)
    cv.outlined_ellipse(sx, sy, 94, 94, SUN)
    cv.ellipse(sx - 30, sy - 34, 34, 22, (255, 228, 130))
    cv.arc(sx - 36, sy - 6, 17, 13, 200, 340, 6, INK)   # closed happy eye
    cv.arc(sx + 36, sy - 6, 17, 13, 200, 340, 6, INK)
    cv.arc(sx, sy + 16, 34, 26, 25, 155, 6, INK)        # smile
    cv.ellipse(sx - 58, sy + 24, 15, 9, (255, 180, 110))
    cv.ellipse(sx + 58, sy + 24, 15, 9, (255, 180, 110))

    cloud(cv, 150, 118, 1.0)
    cloud(cv, 478, 84, 0.72)
    bird(cv, 118, 252, 40)
    bird(cv, 586, 118, 34)

    # sea foam: short dashes and a bright shoreline
    foam = [(40, 452, 52), (150, 512, 66), (60, 566, 44), (560, 470, 58),
            (700, 438, 46), (250, 452, 40), (520, 560, 62), (96, 612, 58),
            (640, 520, 44), (330, 596, 50)]
    for x, y, w in foam:
        cv.line(x, y, x + w, y, 6, (220, 250, 252))
    cv.rect(0, 408, SIZE, 7, (190, 244, 250))
    wave = [(x, 648 + 10 * math.sin(x / 90.0)) for x in range(-10, 1034, 24)]
    cv.polyline(wave, 13, (255, 252, 240))

    # sand speckles from a tiny deterministic generator
    seed = 1234567
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1000 + 12
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 690 + seed % 310
        cv.ellipse(x, y, 7, 3, (232, 182, 112))


def draw_cart(cv):
    """The ice-cream cart on the right: canopy, tubs, wheel, one leg."""
    # soft ground shadow
    cv.ellipse(812, 848, 205, 30, (196, 150, 84), alpha=0.45)

    # posts behind the counter
    cv.line(668, 560, 668, 668, 11, WOOD)
    cv.line(956, 560, 956, 668, 11, WOOD)

    # striped canopy with a scalloped hem
    top_y, hem_y = 472, 562
    stripes = 7
    x0, x1 = 636, 988
    sw = (x1 - x0) / stripes
    for i in range(stripes):
        colour = RED if i % 2 == 0 else SNOW
        xa, xb = x0 + i * sw, x0 + (i + 1) * sw
        cv.polygon([(xa, top_y), (xb, top_y), (xb - 6, hem_y),
                    (xa + 6, hem_y)], colour)
        cv.circle((xa + xb) / 2, hem_y, sw / 2 - 4, colour)
    cv.line(x0 - 4, top_y, x1 + 4, top_y, 8, INK)
    for i in range(stripes + 1):            # seams + hem outline
        xa = x0 + i * sw
        cv.line(xa, top_y + 4, xa + (6 if i == 0 else -6 if i == stripes
                                     else 0), hem_y, 4, INK)
    for i in range(stripes):
        cx = x0 + (i + 0.5) * sw
        cv.arc(cx, hem_y, sw / 2 - 4, sw / 2 - 4, 8, 172, 5, INK)
    droplet(cv, 650, 596, 9)

    # three tubs of ice cream melting gently in the case
    for cx, colour in ((716, PINK), (816, MINT), (916, CREAM)):
        scoop(cv, cx, 622, 47, colour)
    cv.rrect(644, 656, 336, 26, 12, (196, 238, 250))     # icy counter
    cv.arc(812, 669, 168, 13, 0, 180, 4, MELT_DEEP)
    # melt pooling on the counter under each tub
    for cx, colour in ((716, PINK), (816, MINT), (916, CREAM)):
        cv.ellipse(cx - 6, 668, 42, 8, colour)
        cv.ellipse(cx + 30, 672, 20, 6, colour)
    droplet(cv, 628, 706, 9)                             # falling off the side
    droplet(cv, 978, 628, 8)

    # body: white upper panel, red lower panel, push handle
    cv.outlined_rrect(652, 678, 320, 128, 22, SNOW)
    cv.rrect(658, 736, 308, 64, 18, RED)
    cv.line(658, 736, 966, 736, 5, INK)
    cv.arc(648, 726, 30, 34, 90, 290, 11, WOOD)
    mini_cone_icon(cv, 726, 700, 0.9)
    for dx in (790, 838, 886):
        cv.circle(dx, 706, 9, PINK if dx != 838 else MINT)
    # ice cream escaping over the counter edge, down the cart front
    for dx, colour, y1 in ((762, PINK, 732), (910, MINT, 724)):
        cv.line(dx, 680, dx, y1, 11, INK)
        cv.line(dx, 680, dx, y1 - 3, 6, colour)
        cv.circle(dx, y1 + 4, 6, colour)

    # one straight support leg with a flat foot (no odd angles)
    cv.line(706, 800, 706, 848, 13, WOOD)
    cv.line(682, 852, 730, 852, 12, WOOD)

    # big spoked wheel
    wx, wy, wr = 902, 800, 58
    cv.outlined_ellipse(wx, wy, wr, wr, RED)
    cv.ellipse(wx, wy, wr - 16, wr - 16, (255, 226, 220))
    for i in range(6):
        a = math.radians(i * 60 + 15)
        cv.line(wx, wy, wx + (wr - 18) * math.cos(a),
                wy + (wr - 18) * math.sin(a), 7, INK)
    cv.circle(wx, wy, 13, INK)
    cv.circle(wx, wy, 7, GOLD)


# --------------------------------------------------------------- snowman
def draw_snowman(cv):
    # the puddle he is slowly becoming, with ripple rings
    cv.outlined_ellipse(368, 946, 312, 54, MELT)
    cv.arc(368, 946, 248, 38, 15, 165, 5, MELT_DEEP)
    cv.arc(368, 950, 168, 26, 15, 165, 5, (220, 246, 255))
    # extra ripples where the melt keeps landing
    cv.arc(196, 938, 56, 13, 15, 165, 4.5, MELT_DEEP)
    cv.arc(548, 940, 62, 14, 15, 165, 4.5, MELT_DEEP)
    cv.arc(368, 966, 96, 15, 15, 165, 4.5, MELT_DEEP)
    cv.arc(120, 956, 34, 9, 15, 165, 4, (220, 246, 255))

    # stick arms first, so the shoulders hide behind the snowballs
    cv.line(215, 648, 128, 566, 24, INK)
    cv.line(215, 648, 128, 566, 15, WOOD)
    cv.line(515, 612, 624, 458, 24, INK)
    cv.line(515, 612, 624, 458, 15, WOOD)

    # three snowballs, biggest at the bottom
    cv.outlined_ellipse(365, 792, 240, 170, SNOW)
    cv.outlined_ellipse(368, 616, 190, 160, SNOW)
    cv.outlined_ellipse(372, 406, 170, 158, SNOW)
    # gentle blue shading low on each ball, kept inside the outline
    cv.ellipse(452, 884, 118, 52, SNOW_SHADE, alpha=0.38)
    cv.ellipse(458, 700, 84, 44, SNOW_SHADE, alpha=0.55)
    cv.ellipse(462, 492, 62, 40, SNOW_SHADE, alpha=0.5)

    # scarf tail hanging on his left, clear of the apron
    tail = [(252, 548), (306, 560), (292, 712), (238, 700)]
    cv.outlined_polygon(tail, SCARF)
    cv.line(248, 606, 300, 616, 13, SCARF_DARK)
    cv.line(244, 652, 296, 662, 13, SCARF_DARK)
    for fx in (248, 266, 284):                       # fringe
        cv.line(fx, 704, fx - 3, 730, 6, SCARF_DARK)

    # the too-big red apron, straps over the shoulders
    cv.line(300, 592, 322, 540, 17, INK)
    cv.line(300, 592, 322, 540, 10, RED_DARK)
    cv.line(440, 592, 420, 540, 17, INK)
    cv.line(440, 592, 420, 540, 10, RED_DARK)
    apron = [(296, 588), (446, 588), (478, 812), (442, 852),
             (300, 852), (264, 812)]
    cv.outlined_polygon(apron, RED)
    cv.line(296, 640, 452, 640, 6, RED_DARK)         # waist seam
    cv.circle(322, 616, 9, GOLD)                     # brass studs
    cv.circle(420, 616, 9, GOLD)
    cv.circle(322, 616, 4, GOLD_DARK)
    cv.circle(420, 616, 4, GOLD_DARK)
    cv.outlined_rrect(312, 716, 120, 96, 16, SNOW)  # pocket
    mini_cone_icon(cv, 372, 748, 1.15)
    droplet(cv, 452, 700, 10)                        # melt on the apron
    # rivulets streaking the apron, clear of the pocket
    cv.line(318, 602, 314, 686, 10, MELT)
    cv.circle(314, 692, 7, MELT)
    cv.line(462, 648, 468, 752, 10, MELT)
    cv.circle(468, 758, 7, MELT)

    # scarf wrapped snugly round the neck, over the apron straps
    cv.arc(372, 478, 148, 88, 22, 158, 44, INK)
    cv.arc(372, 478, 148, 88, 22, 158, 34, SCARF)
    cv.outlined_ellipse(258, 552, 27, 24, SCARF)    # the knot
    cv.arc(258, 552, 15, 13, 300, 140, 5, SCARF_DARK)
    for a_deg in (45, 75, 105, 135):                 # ribbed knit marks
        a = math.radians(a_deg)
        x = 372 + 148 * math.cos(a)
        y = 478 + 88 * math.sin(a)
        cv.line(x, y - 12, x, y + 12, 6, SCARF_DARK)

    # ---- face: maximum first-day enthusiasm
    cv.ellipse(258, 464, 27, 15, CHEEK)
    cv.ellipse(488, 464, 27, 15, CHEEK)
    # wide open grin, centred under the nose and clear of the scarf:
    # a shallow D, flat-ish top edge, round smiling bottom
    grin_cx, grin_top, grin_rx, grin_ry = 365, 470, 80, 60
    grin = []
    for i in range(25):                      # bottom arc, left to right
        a = math.radians(180 - i * 180 / 24)
        grin.append((grin_cx + grin_rx * math.cos(a),
                     grin_top + grin_ry * math.sin(a)))
    for i in range(1, 12):                   # top edge, right to left,
        t = i / 12                           # dipping a touch in the middle
        grin.append((grin_cx + grin_rx - 2 * grin_rx * t,
                     grin_top + 7 * math.sin(t * math.pi)))
    cv.polygon(grin, MOUTH)
    # tongue low in the mouth, kept inside the grin outline
    cv.ellipse(grin_cx, grin_top + 42, 36, 14, TONGUE)
    # one neat row of upper teeth hugging the top edge
    teeth = []
    for i in range(13):
        t = i / 12
        teeth.append((grin_cx - 66 + 132 * t,
                      grin_top + 3 + 6 * math.sin(t * math.pi)))
    for i in range(12, -1, -1):
        t = i / 12
        teeth.append((grin_cx - 66 + 132 * t,
                      grin_top + 20 + 5 * math.sin(t * math.pi)))
    cv.polygon(teeth, SNOW)
    for tx in (grin_cx - 33, grin_cx, grin_cx + 33):
        cv.line(tx, grin_top + 9, tx, grin_top + 23, 4, (190, 210, 222))
    cv.polyline(grin + [grin[0]], 6, INK)    # crisp grin outline
    # little smile creases lifting the corners
    cv.arc(grin_cx - grin_rx - 2, grin_top - 4, 11, 9, 140, 220, 5, INK)
    cv.arc(grin_cx + grin_rx + 2, grin_top - 4, 11, 9, -40, 40, 5, INK)
    # big bright eyes looking up toward the cone
    for ex in (300, 440):
        cv.ellipse(ex, 394, 19, 26, INK)
        cv.circle(ex + 6, 384, 7, SNOW)
        cv.circle(ex - 5, 402, 3.5, SNOW)
    cv.arc(300, 352, 30, 16, 205, 335, 8, INK)       # raised brows
    cv.arc(440, 352, 30, 16, 205, 335, 8, INK)

    # carrot nose: one straight, confident taper pointing at the cone,
    # base planted between the eyes, tip well clear of the grin
    nose = [(374, 406), (536, 450), (378, 460)]
    cv.outlined_polygon(nose, CARROT)
    for t in (0.3, 0.55, 0.78):                      # carrot ridges
        x = 376 + (536 - 376) * t
        y_top = 406 + (450 - 406) * t
        y_bot = 460 + (450 - 460) * t
        cv.line(x, y_top + 5, x - 4, y_bot - 5, 5, CARROT_DARK)
    cv.line(392, 418, 500, 444, 7, (255, 178, 110))  # sunny highlight

    # tilted paper vendor hat with a red band and cone emblem
    hat = [(264, 252), (452, 210), (484, 314), (294, 356)]
    cv.outlined_polygon(hat, SNOW)
    band = [(286, 320), (474, 282), (484, 314), (294, 356)]
    cv.polygon(band, RED)
    cv.line(286, 320, 474, 282, 5, INK)
    cv.line(330, 238, 350, 322, 5, (190, 210, 222))  # paper fold
    mini_cone_icon(cv, 408, 256, 1.05)

    # ---- left glove: an enormous, reassuring thumbs-up.
    # Short, thick thumb with a nail, rising from a blocky fist whose
    # curled fingers stack in horizontal rows -- unmistakably a thumb,
    # not a pointing finger.
    cv.line(100, 538, 97, 480, 54, INK)              # thumb outline
    cv.line(100, 538, 97, 480, 44, GLOVE)            # thumb
    cv.outlined_rrect(74, 514, 96, 84, 28, GLOVE)    # the fist
    cv.outlined_ellipse(97, 486, 8, 10, (226, 178, 132), width=3.5)
    for kx in (124, 146):                            # knuckle ticks
        cv.line(kx, 518, kx, 536, 5, INK)
    for fy, fx in ((542, 162), (563, 162), (583, 154)):
        cv.polyline([(104, fy), (134, fy - 4), (fx, fy)], 5.5, INK)
    cv.line(138, 596, 168, 618, 26, INK)             # red cuff
    cv.line(138, 596, 168, 618, 17, RED)

    # ---- right hand holds the perfect cone high
    waffle_cone(cv, 632, 336, 47, 122)
    scoop(cv, 632, 302, 54, PINK)
    scoop(cv, 632, 238, 51, MINT)
    scoop(cv, 632, 176, 48, CREAM)
    cv.line(632, 128, 646, 104, 6, WOOD)             # cherry stem
    cv.outlined_ellipse(632, 124, 17, 16, CHERRY)
    cv.circle(626, 118, 5, SNOW)
    cv.outlined_ellipse(632, 452, 30, 27, GLOVE)     # gripping mitten
    cv.arc(632, 444, 20, 15, 320, 140, 5, INK)
    sparkle(cv, 556, 196, 17)
    sparkle(cv, 712, 268, 14)
    sparkle(cv, 700, 140, 11)

    # ---- melting, everywhere, all at once
    heat_wave(cv, 166, 392, 150, width=10)
    heat_wave(cv, 584, 404, 132, width=10)
    heat_wave(cv, 112, 690, 118, width=9)            # low, off his left side
    heat_wave(cv, 596, 636, 104, width=9)            # low, off his right side
    droplet(cv, 196, 288, 13)
    droplet(cv, 548, 316, 11)
    droplet(cv, 150, 500, 12)
    droplet(cv, 590, 540, 10)
    droplet(cv, 168, 712, 11)
    droplet(cv, 578, 736, 12)
    droplet(cv, 300, 922, 9)
    droplet(cv, 176, 420, 10)
    # a second shower: head, cone and feet, sizes mixed on purpose
    droplet(cv, 232, 222, 9)
    droplet(cv, 520, 238, 10)
    droplet(cv, 204, 352, 8)
    droplet(cv, 574, 486, 9)
    droplet(cv, 572, 152, 8)
    droplet(cv, 698, 204, 9)
    droplet(cv, 578, 296, 8)
    droplet(cv, 692, 366, 8)
    droplet(cv, 150, 884, 7)                         # splash off the puddle
    droplet(cv, 602, 884, 8)
    droplet(cv, 248, 902, 6)
    droplet(cv, 486, 906, 6)
    droplet(cv, 258, 596, 8)                         # dripping off the scarf knot
    # rivulets running down the snow
    for x, y0, y1 in ((196, 700, 856), (540, 690, 830), (250, 560, 640),
                      (502, 572, 672), (228, 338, 418)):
        cv.line(x, y0, x, y1, 13, MELT)
        cv.circle(x, y1 + 6, 9, MELT)
    cv.line(492, 340, 492, 392, 11, MELT)            # forehead drip
    cv.circle(492, 400, 8, MELT)


# ------------------------------------------------------------------ crab
def draw_crab(cv):
    """The first customer: worried, but the gold coin is ready."""
    cx, cy = 698, 932
    cv.ellipse(cx, cy + 44, 118, 20, (196, 150, 84), alpha=0.45)
    # little legs
    for side in (-1, 1):
        for i, dy in enumerate((18, 34)):
            cv.line(cx + side * 62, cy + dy,
                    cx + side * (112 + i * 10), cy + dy + 30, 13, INK)
            cv.line(cx + side * 62, cy + dy,
                    cx + side * (112 + i * 10), cy + dy + 30, 8, CRAB_DARK)
    # arms raised: one waving for attention, one holding the coin
    cv.line(cx - 58, cy - 6, cx - 118, cy - 84, 20, INK)
    cv.line(cx - 58, cy - 6, cx - 118, cy - 84, 13, CRAB)
    cv.line(cx + 58, cy - 6, cx + 112, cy - 78, 20, INK)
    cv.line(cx + 58, cy - 6, cx + 112, cy - 78, 13, CRAB)
    # waving claw (two pincers)
    cv.outlined_ellipse(cx - 128, cy - 104, 30, 34, CRAB)
    cv.outlined_ellipse(cx - 146, cy - 140, 17, 24, CRAB)
    cv.outlined_ellipse(cx - 112, cy - 142, 16, 23, CRAB)
    cv.arc(cx - 128, cy - 108, 17, 19, 300, 120, 5, CRAB_DARK)
    # coin claw
    cv.outlined_ellipse(cx + 120, cy - 96, 29, 32, CRAB)
    cv.arc(cx + 120, cy - 100, 16, 18, 60, 240, 5, CRAB_DARK)
    # the gold coin, held up high
    cv.outlined_ellipse(cx + 122, cy - 146, 27, 27, GOLD)
    cv.ellipse_outline(cx + 122, cy - 146, 17, 17, 4, GOLD_DARK)
    cv.circle(cx + 114, cy - 154, 5, (255, 240, 170))
    sparkle(cv, cx + 164, cy - 176, 13)
    # shell body
    cv.outlined_ellipse(cx, cy, 82, 52, CRAB)
    cv.arc(cx, cy - 6, 62, 36, 15, 165, 5, CRAB_DARK)
    cv.ellipse(cx - 34, cy + 16, 15, 8, (255, 170, 140))
    cv.ellipse(cx + 34, cy + 16, 15, 8, (255, 170, 140))
    # eye stalks, eyes rolled up at the melting seller
    for ex in (cx - 24, cx + 24):
        cv.line(ex, cy - 44, ex, cy - 78, 11, INK)
        cv.line(ex, cy - 44, ex, cy - 78, 7, CRAB)
        cv.outlined_ellipse(ex, cy - 92, 19, 21, SNOW)
        cv.circle(ex - 4, cy - 102, 8, INK)          # pupils up-left
        cv.circle(ex - 7, cy - 105, 3, SNOW)
    cv.arc(cx - 24, cy - 122, 16, 9, 210, 330, 6, INK)   # worried brows
    cv.arc(cx + 24, cy - 122, 16, 9, 210, 330, 6, INK)
    cv.arc(cx, cy + 30, 17, 12, 205, 335, 6, INK)        # small frown
    droplet(cv, cx - 66, cy - 88, 11)                    # nervous sweat
    droplet(cv, cx - 54, cy - 132, 8)
    droplet(cv, cx + 60, cy - 120, 7)


def draw_foreground(cv):
    starfish(cv, 118, 952, 44)
    shell(cv, 946, 956)
    droplet(cv, 884, 640, 9)
    sparkle(cv, 96, 150, 12, colour=(255, 240, 170))


# ---------------------------------------------------------------- output
def downsample(cv):
    """Box-downsample the supersampled canvas to SIZE x SIZE rows."""
    out = []
    for y in range(SIZE):
        top = cv.rows[2 * y]
        bot = cv.rows[2 * y + 1]
        row = bytearray(SIZE * 3)
        for x in range(SIZE):
            i = x * 6
            j = x * 3
            row[j] = (top[i] + top[i + 3] + bot[i] + bot[i + 3] + 2) >> 2
            row[j + 1] = (top[i + 1] + top[i + 4] +
                          bot[i + 1] + bot[i + 4] + 2) >> 2
            row[j + 2] = (top[i + 2] + top[i + 5] +
                          bot[i + 2] + bot[i + 5] + 2) >> 2
        out.append(bytes(row))
    return out


def write_png(path, rows):
    """Encode RGB rows as a deterministic PNG (filter 0, zlib level 9)."""
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def render(path):
    cv = Canvas()
    draw_background(cv)
    draw_cart(cv)
    draw_snowman(cv)
    draw_crab(cv)
    draw_foreground(cv)
    write_png(path, downsample(cv))


def main(argv):
    if len(argv) > 1:
        out = argv[1]
    else:
        folder = (os.environ.get("MAKEFUN_OUTPUT_DIR") or
                  os.environ.get("OUTPUT_DIR") or "/output")
        out = os.path.join(folder, "entry.png")
    render(out)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
