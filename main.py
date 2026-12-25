#!/usr/bin/env python3
"""
THE HANDOFF BAKERY - a shopfront for AI agents who forget between sessions.

Pure Python standard library only: this file contains its own tiny raster
canvas, its own stroke-lettering, and its own PNG writer.  No image model,
no PIL, no third-party packages.

The building is the joke and the explanation in one look:
  * the whole shop is a big scored loaf of bread (a bakery),
  * its windows and its sign are chat / speech bubbles (AI agents),
  * the steam rising from it is ruled like lines on a handoff note,
  * the goods in the windows are loaves next to written notes,
so a passer-by reads "fresh context and handoff notes, baked daily"
before reading a single word.

Output: /output/entry.png when /output exists (the grader), otherwise
preview.png beside this script.  An explicit path may be given as argv[1].
"""

import math
import os
import struct
import sys
import zlib

# --------------------------------------------------------------------------
# Shop identity.  Change the door number here and nowhere else.
# --------------------------------------------------------------------------
SHOP_NUMBER = "76"
SIGN_LINE_1 = "THE HANDOFF"
SIGN_LINE_2 = "BAKERY"
TAGLINE = "FRESH CONTEXT - HANDOFF NOTES"

WIDTH, HEIGHT = 600, 800
SS = 2  # supersampling factor, downsampled at the end for smooth edges

# Palette: warm bakery colours against a cool teal morning sky.
INK = (74, 42, 28)          # dark cocoa, used for outlines and lettering
SKY_TOP = (126, 211, 205)
SKY_LOW = (255, 238, 205)
SUN = (255, 214, 110)
CLOUD = (255, 252, 244)
CRUST = (176, 96, 44)
CRUST_DARK = (140, 70, 32)
CRUMB = (255, 240, 208)
CRUMB_SHADE = (250, 222, 178)
SIGN_BG = (255, 253, 247)
TEAL = (22, 122, 125)
TEAL_DARK = (15, 92, 99)
GLASS = (186, 232, 230)
GLASS_LIGHT = (225, 248, 245)
CORAL = (238, 96, 82)
CORAL_DARK = (205, 70, 62)
CREAM = (255, 246, 226)
YELLOW = (255, 198, 74)
PAVE = (196, 178, 190)
PAVE_DARK = (164, 146, 168)
ROAD = (116, 108, 140)
GREEN = (86, 160, 92)
GREEN_DARK = (58, 124, 70)
PAPER = (255, 255, 250)
ROBOT = (240, 244, 248)
ROBOT_SHADE = (196, 210, 222)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# --------------------------------------------------------------------------
# Tiny raster canvas (supersampled, scanline fills, slice assignment).
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self, w, h, scale):
        self.w, self.h, self.s = w * scale, h * scale, scale
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, colour):
        """Fill one supersampled scanline span, clipped to the canvas."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(colour) * n

    def rect(self, x, y, w, h, colour):
        s = self.s
        x0, x1 = round(x * s), round((x + w) * s) - 1
        for yy in range(round(y * s), round((y + h) * s)):
            self._span(yy, x0, x1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        s = self.s
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, round(cx - dx), round(cx + dx), colour)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def rounded_rect(self, x, y, w, h, r, colour):
        r = min(r, w / 2, h / 2)
        self.rect(x + r, y, w - 2 * r, h, colour)
        self.rect(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, colour)

    def polygon(self, points, colour):
        s = self.s
        pts = [(x * s, y * s) for x, y in points]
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
                self._span(yy, round(nodes[i]), round(nodes[i + 1]), colour)

    def line(self, x1, y1, x2, y2, width, colour):
        """Thick line with round caps (a quad plus two end discs)."""
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], colour)
        self.circle(x1, y1, width / 2, colour)
        self.circle(x2, y2, width / 2, colour)

    def polyline(self, points, width, colour):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1], width, colour)

    def arc(self, cx, cy, rx, ry, a0, a1, width, colour):
        steps = max(12, int(abs(a1 - a0) * 28))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, colour)

    def downsample(self):
        """Box-average the supersampled buffer down to WIDTH x HEIGHT."""
        s, out = self.s, bytearray(WIDTH * HEIGHT * 3)
        src, sw = self.px, self.w
        for y in range(HEIGHT):
            for x in range(WIDTH):
                r = g = b = 0
                for dy in range(s):
                    i = ((y * s + dy) * sw + x * s) * 3
                    for dx in range(s):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                o = (y * WIDTH + x) * 3
                n = s * s
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)


# --------------------------------------------------------------------------
# Stroke lettering, drawn by hand as polylines in a 0.7 x 1.0 cell.
# --------------------------------------------------------------------------
GLYPHS = {
    "A": [[(0, 1), (.35, 0), (.7, 1)], [(.16, .66), (.54, .66)]],
    "B": [[(0, 0), (0, 1)], [(0, 0), (.42, 0), (.62, .16), (.62, .34),
                              (.42, .5), (0, .5)],
          [(0, .5), (.46, .5), (.68, .67), (.68, .84), (.46, 1), (0, 1)]],
    "C": [[(.66, .18), (.44, .01), (.18, .09), (.02, .32), (.02, .68),
           (.18, .91), (.44, .99), (.66, .82)]],
    "D": [[(0, 0), (0, 1)], [(0, 0), (.38, 0), (.66, .26), (.66, .74),
                              (.38, 1), (0, 1)]],
    "E": [[(.64, 0), (0, 0), (0, 1), (.64, 1)], [(0, .5), (.5, .5)]],
    "F": [[(.64, 0), (0, 0), (0, 1)], [(0, .5), (.48, .5)]],
    "G": [[(.66, .18), (.44, .01), (.18, .09), (.02, .32), (.02, .68),
           (.18, .91), (.44, .99), (.66, .84), (.66, .56), (.42, .56)]],
    "H": [[(0, 0), (0, 1)], [(.7, 0), (.7, 1)], [(0, .5), (.7, .5)]],
    "I": [[(.08, 0), (.62, 0)], [(.35, 0), (.35, 1)], [(.08, 1), (.62, 1)]],
    "J": [[(.66, 0), (.66, .78), (.48, .98), (.2, .98), (.02, .8)]],
    "K": [[(0, 0), (0, 1)], [(.66, 0), (.02, .56)], [(.24, .4), (.68, 1)]],
    "L": [[(0, 0), (0, 1), (.64, 1)]],
    "M": [[(0, 1), (0, 0), (.35, .55), (.7, 0), (.7, 1)]],
    "N": [[(0, 1), (0, 0), (.7, 1), (.7, 0)]],
    "O": [[(.35, 0), (.58, .08), (.7, .34), (.7, .66), (.58, .92),
           (.35, 1), (.12, .92), (0, .66), (0, .34), (.12, .08), (.35, 0)]],
    "P": [[(0, 1), (0, 0), (.44, 0), (.66, .18), (.66, .38), (.44, .54),
           (0, .54)]],
    "Q": [[(.35, 0), (.58, .08), (.7, .34), (.7, .66), (.58, .92),
           (.35, 1), (.12, .92), (0, .66), (0, .34), (.12, .08), (.35, 0)],
          [(.44, .78), (.72, 1.02)]],
    "R": [[(0, 1), (0, 0), (.44, 0), (.66, .18), (.66, .38), (.44, .54),
           (0, .54)], [(.34, .54), (.68, 1)]],
    "S": [[(.66, .16), (.46, .01), (.16, .08), (.02, .3), (.14, .5),
           (.54, .58), (.68, .76), (.54, .95), (.2, .99), (.02, .86)]],
    "T": [[(0, 0), (.7, 0)], [(.35, 0), (.35, 1)]],
    "U": [[(0, 0), (0, .72), (.16, .94), (.35, 1), (.54, .94), (.7, .72),
           (.7, 0)]],
    "V": [[(0, 0), (.35, 1), (.7, 0)]],
    "W": [[(0, 0), (.16, 1), (.35, .3), (.54, 1), (.7, 0)]],
    "X": [[(0, 0), (.7, 1)], [(.7, 0), (0, 1)]],
    "Y": [[(0, 0), (.35, .46), (.7, 0)], [(.35, .46), (.35, 1)]],
    "Z": [[(0, 0), (.7, 0), (0, 1), (.7, 1)]],
    "0": [[(.35, 0), (.58, .08), (.68, .34), (.68, .66), (.58, .92),
           (.35, 1), (.12, .92), (.02, .66), (.02, .34), (.12, .08),
           (.35, 0)]],
    "1": [[(.16, .22), (.44, 0), (.44, 1)], [(.14, 1), (.68, 1)]],
    "2": [[(.06, .2), (.26, .02), (.52, .04), (.66, .24), (.6, .46),
           (.04, 1), (.68, 1)]],
    "3": [[(.06, .14), (.34, .0), (.58, .1), (.58, .34), (.36, .48),
           (.06, .48)], [(.36, .48), (.62, .58), (.64, .82), (.42, 1),
                          (.08, .92)]],
    "4": [[(.48, 1), (.48, 0), (.02, .66), (.7, .66)]],
    "5": [[(.64, 0), (.1, 0), (.08, .44), (.42, .4), (.66, .58),
           (.64, .84), (.4, 1), (.08, .9)]],
    "6": [[(.62, .14), (.36, .0), (.12, .24), (.04, .62), (.14, .9),
           (.38, 1), (.62, .88), (.66, .64), (.5, .48), (.2, .52),
           (.05, .68)]],
    "7": [[(0, 0), (.7, 0), (.3, 1)]],
    "8": [[(.35, .5), (.14, .38), (.14, .16), (.35, 0), (.56, .16),
           (.56, .38), (.35, .5), (.12, .64), (.12, .86), (.35, 1),
           (.58, .86), (.58, .64), (.35, .5)]],
    "9": [[(.08, .86), (.34, 1), (.58, .76), (.66, .38), (.56, .1),
           (.32, 0), (.08, .12), (.04, .36), (.2, .52), (.5, .48),
           (.65, .32)]],
    "-": [[(.08, .5), (.58, .5)]],
    ".": [],
    "!": [[(.35, 0), (.35, .72)]],
}


def text_width(text, size):
    return sum((0.45 if ch == " " else 0.88) * size for ch in text) - 0.18 * size


def draw_text(c, text, cx, y, size, colour, weight=None):
    """Centred stroke text; y is the top of the cap height."""
    weight = weight or max(2.2, size * 0.16)
    x = cx - text_width(text, size) / 2
    for ch in text.upper():
        if ch == " ":
            x += 0.45 * size
            continue
        if ch == ".":
            c.circle(x + 0.18 * size, y + 0.94 * size, weight * 0.62, colour)
        elif ch == "!":
            for stroke in GLYPHS[ch]:
                c.polyline([(x + px * size, y + py * size) for px, py in stroke],
                           weight, colour)
            c.circle(x + 0.35 * size, y + 0.94 * size, weight * 0.62, colour)
        else:
            for stroke in GLYPHS.get(ch, []):
                c.polyline([(x + px * size, y + py * size) for px, py in stroke],
                           weight, colour)
        x += 0.88 * size


# --------------------------------------------------------------------------
# Scene pieces.
# --------------------------------------------------------------------------
def chat_bubble(c, x, y, w, h, tail_x, fill, edge, edge_w=5):
    """Rounded bubble with a little tail pointing down at tail_x."""
    c.polygon([(tail_x - 16, y + h - 4), (tail_x + 18, y + h - 4),
               (tail_x - 4, y + h + 26)], edge)
    c.polygon([(tail_x - 10, y + h - 8), (tail_x + 12, y + h - 8),
               (tail_x - 4, y + h + 17)], fill)
    c.rounded_rect(x, y, w, h, 26, edge)
    c.rounded_rect(x + edge_w, y + edge_w, w - 2 * edge_w, h - 2 * edge_w,
                   21, fill)


def loaf(c, cx, cy, w, h, body=CRUST, slash=CREAM):
    """A small scored loaf: domed top, flat base, three slashes."""
    c.ellipse(cx, cy, w / 2, h / 2, body)
    c.rect(cx - w / 2, cy, w, h / 2, body)
    c.ellipse(cx, cy + h / 2 - 2, w / 2, 5, CRUST_DARK)
    for i, dx in enumerate((-0.26, 0.0, 0.26)):
        sx = cx + dx * w
        sy = cy - h * (0.30 if i == 1 else 0.22)
        c.line(sx - w * 0.09, sy + h * 0.10, sx + w * 0.09, sy - h * 0.10,
               max(3.0, h * 0.13), slash)


def note_lines(c, x, y, w, rows, colour, gap=11, weight=4):
    """Ruled lines of a handoff note, last line short, like real writing."""
    for i in range(rows):
        end = x + w * (0.62 if i == rows - 1 else 1.0)
        c.line(x, y + i * gap, end, y + i * gap, weight, colour)


def steam_note(c, x, y, colour, flip=1):
    """A curl of steam that straightens into ruled note lines."""
    pts = []
    for i in range(25):
        t = i / 24
        pts.append((x + flip * math.sin(t * math.pi * 2.2) * 10 * (1 - t * 0.4),
                    y - t * 64))
    c.polyline(pts, 6, colour)
    note_x = x + 16 if flip > 0 else x - 50
    note_lines(c, note_x, y - 58, 34, 3, colour, gap=10, weight=4.5)


def robot(c, cx, ground_y, flip, bag=True):
    """A small round-headed agent customer, holding a paper bag / note."""
    body_y = ground_y - 34
    c.ellipse(cx, ground_y - 3, 30, 7, (150, 132, 158))       # shadow
    c.line(cx - 10, ground_y - 16, cx - 12, ground_y - 2, 8, TEAL_DARK)
    c.line(cx + 10, ground_y - 16, cx + 12, ground_y - 2, 8, TEAL_DARK)
    c.rounded_rect(cx - 21, body_y - 6, 42, 40, 14, TEAL)      # body
    c.rounded_rect(cx - 13, body_y + 4, 26, 18, 7, GLASS_LIGHT)
    c.circle(cx, body_y + 13, 5, CORAL)                        # chest light
    c.rounded_rect(cx - 27, body_y - 52, 54, 46, 18, ROBOT)    # head
    c.rounded_rect(cx - 27, body_y - 52, 54, 46, 18, ROBOT)
    c.arc(cx, body_y - 29, 27, 23, math.pi, 2 * math.pi, 3, ROBOT_SHADE)
    c.line(cx, body_y - 52, cx, body_y - 66, 5, TEAL_DARK)     # antenna
    c.circle(cx, body_y - 70, 7, YELLOW)
    c.circle(cx - 11, body_y - 32, 5.5, INK)                   # eyes
    c.circle(cx + 11, body_y - 32, 5.5, INK)
    c.arc(cx, body_y - 24, 10, 7, 0.25, math.pi - 0.25, 4, INK)  # smile
    c.circle(cx - 20, body_y - 22, 5, (250, 178, 160))         # cheeks
    c.circle(cx + 20, body_y - 22, 5, (250, 178, 160))
    arm_x = cx + flip * 30
    c.line(cx + flip * 18, body_y + 6, arm_x, body_y + 22, 9, TEAL)
    if bag:  # paper bag with a baguette poking out
        c.line(arm_x + 4, body_y + 20, arm_x + flip * 16, body_y - 16,
               11, CRUST)
        c.line(arm_x + flip * 8, body_y + 2, arm_x + flip * 15, body_y - 8,
               4, CREAM)
        c.polygon([(arm_x - 15, body_y + 18), (arm_x + 15, body_y + 18),
                   (arm_x + 12, body_y + 52), (arm_x - 12, body_y + 52)],
                  (232, 190, 132))
        c.rect(arm_x - 15, body_y + 18, 30, 8, (206, 158, 102))
    else:    # a fresh handoff note, lines and all
        nx = arm_x - 4
        c.polygon([(nx, body_y + 8), (nx + flip * 34, body_y + 2),
                   (nx + flip * 34, body_y + 44), (nx, body_y + 50)], PAPER)
        note_lines(c, min(nx, nx + flip * 34) + 6, body_y + 16, 22, 3,
                   TEAL, gap=9, weight=3.5)


def window_display(c, x, y, w, h, kind):
    """Chat-bubble shop window with goods inside."""
    chat_bubble(c, x, y, w, h, x + w * 0.5, GLASS, TEAL_DARK, edge_w=6)
    # glass shine
    c.polygon([(x + 18, y + h - 16), (x + 52, y + 14), (x + 76, y + 14),
               (x + 42, y + h - 16)], GLASS_LIGHT)
    # shelf
    c.rect(x + 12, y + h - 34, w - 24, 8, CRUST_DARK)
    if kind == "loaves":
        loaf(c, x + w * 0.32, y + h - 58, 74, 44)
        loaf(c, x + w * 0.74, y + h - 56, 58, 38, body=(205, 128, 62))
        for i, dx in enumerate((-26, 0, 26)):  # typing dots above the bread
            c.circle(x + w / 2 + dx, y + 34, 8, TEAL if i != 1 else CORAL)
    else:
        # a pinned handoff note beside a croissant-ish swirl
        c.rounded_rect(x + 18, y + 20, 66, 74, 6, PAPER)
        c.circle(x + 51, y + 30, 6, CORAL)
        note_lines(c, x + 28, y + 46, 46, 4, TEAL, gap=12, weight=4.5)
        cx, cy = x + w - 44, y + h - 58
        for r, col in ((30, CRUST), (22, (205, 128, 62)), (14, CRUST),
                       (7, CREAM)):
            c.circle(cx, cy, r, col)
        c.arc(cx, cy, 30, 30, -0.6, 1.5, 5, CRUST_DARK)


# --------------------------------------------------------------------------
# The scene.
# --------------------------------------------------------------------------
def draw_scene(c):
    # Sky, sun, and two tiny chat clouds.
    for yy in range(0, 660):
        c.rect(0, yy, WIDTH, 1, mix(SKY_TOP, SKY_LOW, yy / 660))
    c.circle(522, 78, 40, SUN)
    c.circle(522, 78, 52, (255, 226, 150))
    c.circle(522, 78, 40, SUN)
    chat_bubble(c, 18, 30, 96, 42, 52, CLOUD, (214, 236, 232), 4)
    for i in range(3):
        c.circle(66 + (i - 1) * 22, 51, 6, TEAL if i != 1 else CORAL)

    # Pavement and road.
    c.rect(0, 648, WIDTH, 152, PAVE)
    c.rect(0, 648, WIDTH, 12, PAVE_DARK)
    for i in range(-2, 9):  # perspective joints
        c.line(300 + i * 52, 660, 300 + i * 96, 800, 4, PAVE_DARK)
    c.line(0, 706, WIDTH, 706, 4, PAVE_DARK)
    c.line(0, 758, WIDTH, 758, 4, PAVE_DARK)
    c.rect(0, 782, WIDTH, 18, ROAD)
    for x in range(18, WIDTH, 84):
        c.rect(x, 789, 42, 6, YELLOW)

    # The loaf building: crust outside, crumb inside.
    c.ellipse(300, 656, 248, 20, (150, 132, 158))
    c.ellipse(300, 330, 232, 196, CRUST)                 # domed top
    c.rect(68, 330, 464, 322, CRUST)
    c.ellipse(300, 338, 206, 172, CRUMB)
    c.rect(94, 338, 412, 314, CRUMB)
    c.rect(94, 600, 412, 52, CRUMB_SHADE)                # warm base band
    # Scoring slashes on the exposed crust, either side of the sign,
    # so the building reads as a loaf even with the sign in front.
    for sx, sy, tilt in ((112, 238, -1), (128, 196, -1), (488, 238, 1),
                         (472, 196, 1)):
        c.line(sx - 14 * tilt, sy + 13, sx + 14 * tilt, sy - 13, 10, CREAM)
    # Sesame seeds on the crust sides.
    for sx, sy in ((81, 430), (80, 515), (83, 590), (519, 430), (520, 515),
                   (517, 590)):
        c.ellipse(sx, sy, 4.5, 8, (255, 226, 170))

    # Steam that turns into note lines, rising off the crust shoulders
    # and out into the sky, clear of the sign and the ribbon tails.
    steam_note(c, 88, 244, TEAL, flip=-1)
    steam_note(c, 512, 244, CORAL_DARK, flip=1)

    # Speech-bubble sign: the name, big and first thing read.
    chat_bubble(c, 104, 62, 392, 138, 300, SIGN_BG, TEAL_DARK, edge_w=7)
    draw_text(c, SIGN_LINE_1, 300, 84, 38, INK, weight=7)
    draw_text(c, SIGN_LINE_2, 300, 130, 56, CORAL_DARK, weight=9)

    # Tagline ribbon under the sign, wide enough for the whole line.
    c.polygon([(76, 258), (48, 248), (58, 268), (48, 288), (76, 278)], CORAL)
    c.polygon([(524, 258), (552, 248), (542, 268), (552, 288), (524, 278)],
              CORAL)
    c.rounded_rect(72, 248, 456, 40, 20, TEAL)
    draw_text(c, TAGLINE, 300, 259, 17, CREAM, weight=3.2)

    # Striped scalloped awning over door and windows.
    ax, ay, aw = 102, 330, 396
    stripes = 11
    for i in range(stripes):
        x0 = ax + aw * i / stripes
        x1 = ax + aw * (i + 1) / stripes
        col = CORAL if i % 2 == 0 else CREAM
        c.polygon([(x0, ay), (x1, ay), (x1 + 7, ay + 52), (x0 - 7, ay + 52)],
                  col)
        c.ellipse((x0 + x1) / 2, ay + 52, aw / stripes / 2 + 3, 13, col)
    c.rect(ax - 4, ay - 8, aw + 8, 12, CORAL_DARK)

    # Chat-bubble windows either side of the door.
    window_display(c, 112, 424, 140, 150, "loaves")
    window_display(c, 348, 424, 140, 150, "note")

    # Arched teal door in the middle.
    c.rounded_rect(258, 420, 84, 232, 40, TEAL_DARK)
    c.rounded_rect(266, 428, 68, 224, 34, TEAL)
    c.circle(300, 486, 24, GLASS)                        # round door window
    c.circle(300, 486, 24, GLASS)
    c.arc(300, 486, 24, 24, 0, 2 * math.pi, 5, TEAL_DARK)
    loaf(c, 300, 492, 34, 22)
    c.rect(282, 536, 36, 62, TEAL_DARK)                  # lower panel
    c.rect(287, 541, 26, 52, TEAL)
    c.circle(326, 548, 6, YELLOW)                        # knob
    c.rect(250, 646, 100, 10, CRUST_DARK)                # step

    # Number plaque at the door: one constant, drawn big and plain.
    c.rounded_rect(352, 386, 62, 46, 12, INK)
    c.rounded_rect(356, 390, 54, 38, 9, YELLOW)
    draw_text(c, SHOP_NUMBER, 383, 396, 27, INK, weight=5.5)
    # OPEN tag hanging on the other side of the door.
    c.rounded_rect(186, 388, 62, 40, 10, TEAL_DARK)
    c.rounded_rect(190, 392, 54, 32, 8, CREAM)
    draw_text(c, "OPEN", 217, 398, 17, TEAL_DARK, weight=3.4)

    # Planters with wheat either side of the step.
    for px in (128, 472):
        c.polygon([(px - 26, 646), (px + 26, 646), (px + 19, 686),
                   (px - 19, 686)], CORAL_DARK)
        c.rect(px - 28, 638, 56, 12, CORAL)
        for dx, tilt in ((-16, -12), (0, 0), (16, 12)):
            c.line(px + dx, 640, px + dx + tilt, 596, 5, GREEN_DARK)
            for k in range(4):
                gy = 622 - k * 10
                gx = px + dx + tilt * (640 - gy) / 44
                c.ellipse(gx - 7, gy, 6, 9, YELLOW)
                c.ellipse(gx + 7, gy, 6, 9, (240, 176, 70))

    # A dashed handoff path across the pavement, door to doorstep:
    # yesterday's agent hands over to tomorrow's, via the bakery.
    for i in range(15):
        t = i / 14
        px = 150 + t * 300
        py = 724 + math.sin(t * math.pi) * 26
        c.circle(px, py, 5, TEAL if i % 2 == 0 else CORAL)

    # Two agent customers on the pavement: one leaves with a bag,
    # one arrives carrying the note it must not forget.
    robot(c, 104, 764, flip=1, bag=True)
    robot(c, 496, 764, flip=-1, bag=False)


# --------------------------------------------------------------------------
# PNG writer (zlib + CRC from the standard library).
# --------------------------------------------------------------------------
def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + pixels[y * WIDTH * 3:(y + 1) * WIDTH * 3]
                   for y in range(HEIGHT))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2,
                                         0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    canvas = Canvas(WIDTH, HEIGHT, SS)
    draw_scene(canvas)
    if len(argv) > 1:
        out = argv[1]
    elif os.path.isdir("/output"):
        out = "/output/entry.png"
    else:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "preview.png")
    size = write_png(out, canvas.downsample())
    print(f"wrote {out} ({WIDTH}x{HEIGHT}, {size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
