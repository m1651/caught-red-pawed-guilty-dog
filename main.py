#!/usr/bin/env python3
"""Caught Red-Pawed: a guilty dog beside the ruined Christmas dinner.

Pure standard library. Draws a cartoon scene with filled shapes on a
supersampled canvas, downsamples it, and writes a 1024x1024 PNG using a
small hand-written PNG encoder (zlib + struct).
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor for smooth edges
CW, CH = W * SS, H * SS

# ---------------------------------------------------------------- palette
INK      = (58, 32, 24)     # warm dark-brown outline
WALL_TOP = (16, 66, 66)
WALL_BOT = (34, 105, 96)
FLOOR    = (122, 76, 44)
FLOOR_D  = (96, 58, 33)
CREAM    = (255, 243, 214)
CLOTH    = (250, 246, 235)
CLOTH_SH = (232, 219, 196)
RED      = (196, 38, 44)
RED_D    = (150, 26, 34)
GREEN    = (34, 120, 62)
GREEN_D  = (22, 88, 46)
GREEN_L  = (66, 160, 84)
GOLD     = (244, 183, 64)
DOG      = (226, 158, 76)
DOG_L    = (242, 188, 110)
DOG_D    = (176, 108, 48)
EAR      = (140, 82, 38)
MUZZLE   = (255, 231, 190)
NOSE     = (46, 30, 32)
TURKEY   = (196, 116, 52)
TURKEY_D = (156, 84, 36)
GRAVY    = (122, 72, 30)
GRAVY_L  = (160, 102, 46)
SILVER   = (206, 214, 220)
SILVER_D = (160, 172, 182)
WOOD     = (94, 58, 34)
WHITE    = (255, 255, 255)
BLACK    = (24, 18, 18)
PINK     = (244, 150, 150)
SAUCE    = (178, 30, 44)    # cranberry sauce: the red on the paw
SPROUT   = (96, 168, 72)
SPROUT_D = (64, 128, 50)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 3)

    def hspan(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def rect(self, x, y, w, h, color):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.hspan(yy, x * SS, (x + w) * SS - 1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        """Filled ellipse, optionally rotated (rot in degrees)."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 2
        exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 2
        for yy in range(int(cy - exty), int(cy + exty) + 1):
            dy = yy - cy
            # Solve (u/rx)^2 + (v/ry)^2 <= 1 for dx, where
            # u = dx*ca + dy*sa, v = -dx*sa + dy*ca.
            A = (ca / rx) ** 2 + (sa / ry) ** 2
            B = 2 * dy * sa * ca * (1 / rx ** 2 - 1 / ry ** 2)
            C = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-B - root) / (2 * A)
            x1 = cx + (-B + root) / (2 * A)
            self.hspan(yy, x0, x1, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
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
                self.hspan(yy, nodes[i], nodes[i + 1], color)

    def line(self, x1, y1, x2, y2, width, color):
        """Thick line with round caps."""
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, width / 2, color)
        self.circle(x2, y2, width / 2, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def arc(self, cx, cy, rx, ry, start, end, width, color):
        pts = []
        steps = max(8, int(abs(end - start) / 6))
        for i in range(steps + 1):
            t = math.radians(start + (end - start) * i / steps)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.polyline(pts, width, color)

    # outlined variants: ink shape first, colour shape inset on top
    def oellipse(self, cx, cy, rx, ry, color, rot=0.0, ow=5):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, color, rot)

    def ocircle(self, cx, cy, r, color, ow=5):
        self.oellipse(cx, cy, r, r, color, 0.0, ow)

    def opolygon(self, pts, color, ow=5):
        self.polygon(pts, color)
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            self.line(x1, y1, x2, y2, ow, INK)

    def star(self, cx, cy, r_out, r_in, color, rot=-90):
        pts = []
        for i in range(10):
            r = r_out if i % 2 == 0 else r_in
            t = math.radians(rot + i * 36)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        self.polygon(pts, color)


# ------------------------------------------------------------------- font
# Tiny hand-drawn 5x7 bitmap font, only the glyphs the caption needs.
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_text(c, text, cx, cy, scale, color):
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    y = cy - 7 * scale / 2
    for ch in text:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "#":
                    c.rect(x + col * scale, y + row * scale, scale, scale,
                           color)
        x += 6 * scale


# ------------------------------------------------------------------ scene
def background(c):
    # wall with a soft vertical gradient
    for y in range(0, 700, 4):
        t = y / 700
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, W, 4, col)
    # wainscot line
    c.rect(0, 688, W, 10, (22, 74, 70))
    # floor
    c.rect(0, 698, W, H - 698, FLOOR)
    for i, fx in enumerate(range(-200, 1300, 150)):
        c.line(fx, 698, fx + (fx - 512) * 0.55, H, 4, FLOOR_D)
    c.line(0, 790, W, 790, 3, FLOOR_D)
    c.line(0, 900, W, 900, 3, FLOOR_D)
    # rug under the table and dog
    c.oellipse(520, 905, 430, 92, (146, 40, 48), ow=4)
    c.ellipse(520, 905, 392, 74, (170, 54, 56))
    c.ellipse(520, 905, 330, 54, (146, 40, 48))


def garland(c):
    # swags of greenery and coloured bulbs across the top
    for x0 in (-40, 300, 640):
        pts = []
        for i in range(21):
            t = i / 20
            pts.append((x0 + 380 * t, 26 + 86 * math.sin(math.pi * t)))
        c.polyline(pts, 26, GREEN_D)
        c.polyline([(x, y - 6) for x, y in pts], 14, GREEN)
        bulb_cols = [RED, GOLD, (96, 190, 255), PINK, (150, 230, 140)]
        for i in range(1, 20, 2):
            x, y = pts[i]
            c.circle(x, y + 16, 13, (255, 240, 190))
            c.circle(x, y + 16, 9, bulb_cols[(i // 2) % len(bulb_cols)])


def tree(c):
    cx = 148
    c.rect(cx - 20, 640, 40, 66, WOOD)
    layers = [(118, 150, 300), (196, 270, 450), (262, 400, 620),
              (318, 520, 720)]
    for half, top, bot in layers:
        c.opolygon([(cx, top), (cx + half * 0.62, bot),
                    (cx - half * 0.62, bot)], GREEN, ow=5)
        c.polygon([(cx, top + 16), (cx + half * 0.44, bot - 26),
                   (cx, bot - 26)], GREEN_L)
    # tinsel arcs
    for y, half in [(330, 96), (470, 140), (610, 182)]:
        c.arc(cx, y - 52, half, 62, 18, 162, 7, GOLD)
    # ornaments
    orn = [(cx - 52, 300, RED), (cx + 58, 352, GOLD), (cx - 88, 452, GOLD),
           (cx + 30, 478, (96, 190, 255)), (cx + 104, 540, RED),
           (cx - 128, 592, (96, 190, 255)), (cx - 20, 620, RED),
           (cx + 66, 648, PINK), (cx - 60, 540, PINK)]
    for x, y, col in orn:
        c.ocircle(x, y, 15, col, ow=3)
        c.circle(x - 5, y - 5, 4, WHITE)
    c.star(cx, 128, 40, 17, GOLD)
    c.star(cx, 128, 28, 12, (255, 214, 110))
    # presents at the base
    c.opolygon([(34, 716), (128, 716), (128, 790), (34, 790)], RED, ow=4)
    c.rect(74, 716, 14, 74, GOLD)
    c.rect(34, 746, 94, 12, GOLD)
    c.opolygon([(120, 742), (206, 742), (206, 806), (120, 806)],
               (52, 110, 170), ow=4)
    c.rect(156, 742, 14, 64, CREAM)


def sprout(c, x, y, r=15):
    c.ocircle(x, y, r, SPROUT, ow=3)
    c.arc(x, y, r * 0.62, r * 0.62, 200, 340, 3, SPROUT_D)
    c.arc(x, y, r * 0.34, r * 0.34, 20, 170, 3, SPROUT_D)


def paw_print(c, x, y, s, color, rot=0):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return x + dx * ca - dy * sa, y + dx * sa + dy * ca

    px, py = place(0, 8 * s)
    c.ellipse(px, py, 17 * s, 13 * s, color, rot)
    for dx, dy in [(-19, -8), (-7, -15), (7, -15), (19, -8)]:
        px, py = place(dx * s, dy * s)
        c.ellipse(px, py, 6.5 * s, 8.5 * s, color, rot)


def table(c):
    # legs behind the cloth
    c.rect(252, 740, 30, 118, WOOD)
    c.rect(672, 740, 30, 118, WOOD)
    # cloth front drape with scalloped red trim
    c.opolygon([(206, 596), (756, 596), (736, 772), (226, 772)], CLOTH, ow=5)
    for x in range(238, 740, 44):
        c.ellipse(x, 758, 24, 17, CLOTH_SH)
    c.rect(218, 596, 526, 16, RED)
    # tabletop
    c.opolygon([(226, 540), (722, 540), (762, 602), (192, 602)], CLOTH, ow=5)
    c.polygon([(226, 540), (722, 540), (740, 568), (208, 568)], WHITE)
    # gravy dripping down the cloth front: one long drip, splats around
    c.ellipse(448, 612, 38, 11, GRAVY)
    c.line(448, 616, 454, 736, 15, GRAVY)
    c.circle(455, 744, 11, GRAVY)
    c.line(414, 614, 410, 664, 9, GRAVY)
    c.circle(410, 670, 7, GRAVY)
    for x, y, r in [(402, 636, 8), (492, 640, 9), (478, 692, 7),
                    (424, 706, 6)]:
        c.circle(x, y, r, GRAVY)
    c.ellipse(442, 608, 24, 7, GRAVY_L)
    # a gravy paw print stamped on the cloth itself
    paw_print(c, 330, 690, 1.15, GRAVY, rot=-14)
    paw_print(c, 566, 716, 0.95, (150, 52, 36), rot=20)
    # cranberry splat on the cloth
    for dx, dy, r in [(0, 0, 26), (-34, 8, 13), (36, 6, 15), (12, -14, 10)]:
        c.circle(618 + dx, 652 + dy, r, SAUCE)
    # paw prints marching across the tabletop toward the turkey
    paw_print(c, 668, 578, 0.62, GRAVY, rot=-24)
    paw_print(c, 596, 562, 0.62, GRAVY, rot=-10)


def turkey(c):
    # platter, knocked askew
    c.oellipse(438, 548, 196, 44, SILVER, rot=-3, ow=5)
    c.ellipse(438, 544, 168, 34, SILVER_D, rot=-3)
    # gravy lake on the platter
    c.ellipse(500, 540, 108, 27, GRAVY, rot=-3)
    c.ellipse(486, 536, 70, 17, GRAVY_L, rot=-3)
    # the bird itself, half demolished
    c.oellipse(424, 482, 142, 84, TURKEY, rot=-6, ow=6)
    c.ellipse(396, 452, 96, 52, (214, 140, 70), rot=-10)
    c.arc(360, 470, 92, 58, 150, 300, 6, TURKEY_D)
    c.arc(404, 496, 104, 62, 30, 150, 6, TURKEY_D)
    # bite scallops carved out of the near side, pale meat showing
    for x, y, r in [(540, 500, 30), (518, 532, 24)]:
        c.circle(x, y, r, (246, 214, 168))
        c.arc(x, y, r, r, -80, 110, 5, TURKEY_D)
    c.circle(532, 514, 7, GRAVY_L)
    c.circle(508, 540, 6, GRAVY_L)
    # one drumstick left, bone poking up; the other is missing...
    c.line(330, 448, 282, 388, 34, TURKEY_D)
    c.line(282, 388, 258, 352, 15, CREAM)
    c.ocircle(250, 344, 17, CREAM, ow=4)
    c.ocircle(272, 338, 15, CREAM, ow=4)
    # stuffing spilling out
    for x, y, r in [(540, 532, 17), (570, 548, 13), (512, 556, 12)]:
        c.ocircle(x, y, r, (226, 178, 104), ow=3)
    # garnish scattered, not arranged
    sprout(c, 316, 544, 16)
    sprout(c, 596, 520, 15)
    c.circle(352, 560, 10, SAUCE)
    c.circle(612, 556, 9, SAUCE)


def table_chaos(c):
    # fallen candle, flame out, a curl of smoke
    c.line(242, 576, 326, 558, 30, INK)
    c.line(242, 576, 326, 558, 22, RED)
    c.ellipse(242, 576, 12, 12, CREAM)
    # roast potatoes rolled to the table edge
    for x, y in [(356, 578), (396, 586), (436, 580)]:
        c.oellipse(x, y, 24, 16, (214, 158, 84), rot=-8, ow=3)
    c.arc(334, 532, 13, 22, 270, 450, 4, (205, 213, 219))
    # tipped wine glass, red puddle escaping
    c.ellipse(664, 596, 52, 15, SAUCE)
    c.ellipse(650, 592, 34, 10, (206, 60, 72))
    c.opolygon([(688, 556), (728, 540), (742, 568), (700, 584)],
               (214, 232, 238), ow=4)
    c.line(742, 566, 776, 556, 7, SILVER_D)
    c.ellipse(784, 554, 16, 6, SILVER_D, rot=-14)
    # sprout bowl on its side, contents escaping
    c.opolygon([(596, 470), (676, 470), (652, 522), (620, 522)],
               (52, 110, 170), ow=5)
    c.ellipse(636, 470, 42, 13, (36, 84, 136))
    sprout(c, 612, 456, 17)
    sprout(c, 646, 450, 16)
    sprout(c, 700, 528, 15)
    # a plate sliding off the edge
    c.oellipse(262, 618, 62, 20, WHITE, rot=18, ow=4)
    c.ellipse(262, 616, 40, 12, SILVER, rot=18)
    # torn Christmas cracker, dropped on the floor by the chair
    c.line(238, 946, 300, 932, 22, RED)
    c.line(318, 928, 372, 918, 22, RED_D)
    c.star(308, 922, 14, 6, GOLD)


def floor_mess(c):
    # toppled chair
    c.opolygon([(96, 856), (268, 820), (292, 862), (120, 900)], WOOD, ow=5)
    for x in (128, 176, 224):
        c.line(x, 858 - (x - 128) // 6, x + 8, 892 - (x - 128) // 6, 10,
               (70, 42, 24))
    c.line(120, 900, 84, 946, 14, WOOD)
    c.line(292, 862, 330, 902, 14, WOOD)
    # smashed plate shards
    for pts in [[(392, 884), (452, 872), (446, 902), (398, 906)],
                [(462, 896), (512, 890), (500, 916), (466, 914)],
                [(420, 918), (466, 916), (452, 938), (424, 934)]]:
        c.opolygon(pts, WHITE, ow=3)
    # escaped sprouts and a gravy puddle
    sprout(c, 356, 846, 17)
    sprout(c, 548, 862, 16)
    sprout(c, 588, 902, 15)
    sprout(c, 316, 916, 15)
    c.ellipse(512, 838, 74, 20, GRAVY)
    c.ellipse(496, 834, 44, 12, GRAVY_L)
    # the evidence trail: gravy paw prints, table to dog, turning red
    paw_print(c, 430, 800, 1.1, (196, 132, 66), rot=18)
    paw_print(c, 524, 842, 1.15, (196, 110, 52), rot=30)
    paw_print(c, 606, 884, 1.2, (214, 84, 60), rot=42)


def dog(c):
    # tail thumping the floor, tinsel caught on it
    c.arc(648, 884, 74, 40, 150, 330, 34, DOG_D)
    c.arc(648, 884, 74, 40, 190, 300, 9, GOLD)
    # sitting body
    c.oellipse(806, 762, 178, 196, DOG, ow=6)
    c.ellipse(752, 700, 110, 140, DOG_L, rot=12)
    # haunch and back paw
    c.oellipse(912, 846, 92, 74, DOG_D, rot=-16, ow=5)
    c.oellipse(946, 908, 62, 30, DOG_L, ow=5)
    for dx in (-30, 0, 30):
        c.line(946 + dx, 892, 946 + dx, 912, 5, INK)
    # chest
    c.ellipse(788, 796, 104, 142, MUZZLE)
    c.ellipse(788, 760, 78, 104, (255, 240, 208))
    # front leg planted on the missing drumstick, hiding it (badly)
    c.line(688, 716, 680, 888, 68, INK)
    c.line(688, 716, 680, 888, 56, DOG_L)
    c.oellipse(676, 900, 58, 33, DOG_L, ow=5)
    for dx in (-28, 0, 28):
        c.line(676 + dx, 884, 676 + dx, 908, 5, INK)
    # drumstick bone poking out from under the paw
    c.line(628, 912, 576, 928, 17, CREAM)
    c.ocircle(566, 916, 16, CREAM, ow=4)
    c.ocircle(562, 942, 15, CREAM, ow=4)
    c.ellipse(646, 906, 30, 18, TURKEY_D, rot=16)
    # cranberry sauce on the planted paw: caught red-pawed
    c.ellipse(694, 888, 30, 17, SAUCE, rot=-12)
    c.circle(660, 876, 11, SAUCE)
    # gravy splat on the chest, for good measure
    c.ellipse(742, 822, 26, 18, GRAVY, rot=20)
    c.circle(716, 848, 10, GRAVY)

    # ---- head
    # ears first, drooping with guilt
    c.oellipse(618, 486, 60, 152, EAR, rot=14, ow=6)
    c.ellipse(626, 500, 34, 112, DOG_D, rot=14)
    c.oellipse(952, 486, 58, 146, EAR, rot=-14, ow=6)
    c.ellipse(944, 500, 32, 106, DOG_D, rot=-14)
    # skull
    c.oellipse(785, 436, 188, 172, DOG, ow=6)
    c.ellipse(740, 380, 128, 104, DOG_L, rot=-8)
    # a sprout stuck to one ear
    sprout(c, 606, 372, 18)

    # Santa hat, knocked askew: cone flopping left, brim slipped down
    c.opolygon([(648, 322), (712, 196), (782, 158), (878, 282),
                (800, 312)], RED, ow=5)
    c.polygon([(712, 196), (782, 158), (878, 282), (812, 300),
               (756, 224)], RED_D)
    c.line(700, 210, 612, 330, 44, RED)
    c.line(700, 210, 612, 330, 44, RED)
    c.line(626, 338, 892, 284, 44, WHITE)
    for x, y in [(662, 330), (734, 316), (806, 302), (868, 292)]:
        c.circle(x, y, 24, WHITE)
    c.ocircle(598, 368, 36, WHITE, ow=4)          # pompom by the ear

    # eyebrows: raised in the middle, pure puppy-dog guilt
    c.line(664, 356, 742, 332, 17, EAR)
    c.line(906, 356, 828, 332, 17, EAR)

    # huge eyes, pupils slid sideways toward the turkey
    for ex in (714, 856):
        c.oellipse(ex, 424, 54, 64, WHITE, ow=6)
        c.circle(ex - 26, 404, 23, BLACK)
        c.circle(ex - 34, 396, 8, WHITE)
        c.circle(ex - 18, 414, 4, WHITE)
        # heavy guilty eyelid
        c.arc(ex, 424, 54, 64, 195, 345, 15, DOG_D)

    # muzzle with gravy all over it
    c.oellipse(785, 524, 118, 80, MUZZLE, ow=5)
    c.ellipse(856, 500, 52, 34, GRAVY, rot=18)
    c.ellipse(838, 540, 40, 26, GRAVY_L, rot=24)
    c.line(866, 530, 872, 584, 15, GRAVY)
    c.circle(873, 592, 10, GRAVY)
    c.circle(716, 556, 13, GRAVY)
    c.circle(742, 578, 9, SAUCE)
    # nose, with a cranberry blob on it
    c.oellipse(785, 492, 44, 32, NOSE, ow=4)
    c.ellipse(768, 480, 16, 9, (120, 96, 100), rot=-18)
    c.circle(818, 478, 12, SAUCE)
    # forced innocent grin, one tooth, wobbly at the edges
    c.arc(785, 522, 62, 44, 24, 156, 8, INK)
    c.opolygon([(766, 560), (792, 562), (790, 588), (768, 586)], WHITE, ow=3)
    c.arc(716, 548, 20, 16, 300, 440, 6, INK)
    c.arc(854, 548, 20, 16, 100, 240, 6, INK)
    # rosy cheeks
    c.ellipse(664, 512, 30, 18, (240, 168, 140))
    c.ellipse(906, 512, 30, 18, (240, 168, 140))

    # collar and tag
    c.arc(785, 592, 128, 66, 18, 162, 30, RED)
    c.ocircle(785, 660, 24, GOLD, ow=4)
    c.star(785, 660, 13, 6, RED_D)

    # raised paw last, in front of the ear: "stop, I can explain"
    c.line(896, 742, 944, 626, 62, INK)
    c.line(896, 742, 944, 626, 50, DOG)
    c.oellipse(952, 574, 54, 66, DOG_L, rot=8, ow=6)
    c.ellipse(952, 598, 29, 25, PINK, rot=8)
    for dx, dy in [(-37, -32), (-13, -47), (14, -47), (37, -30)]:
        c.ellipse(952 + dx, 574 + dy, 13, 17, PINK, rot=dx // 3)
    c.ellipse(940, 610, 19, 12, SAUCE, rot=10)   # sauce on this paw too


def caption(c):
    # ribbon banner along the bottom
    c.opolygon([(96, 934), (928, 934), (948, 970), (928, 1006),
                (96, 1006), (76, 970)], RED_D, ow=5)
    c.polygon([(110, 946), (914, 946), (928, 970), (914, 994),
               (110, 994), (96, 970)], RED)
    draw_text(c, "I WAS GUARDING IT.", 512, 972, 6, CREAM)


def render():
    c = Canvas(CW, CH)
    background(c)
    tree(c)
    garland(c)
    table(c)
    turkey(c)
    table_chaos(c)
    floor_mess(c)
    dog(c)
    caption(c)
    return c


def downsample(c):
    """Box-downsample the supersampled canvas to 1024x1024 RGB bytes."""
    out = bytearray(W * H * 3)
    src, sw = c.buf, CW * 3
    for y in range(H):
        r0 = (2 * y) * sw
        r1 = r0 + sw
        o = y * W * 3
        for x in range(W):
            i = x * 6
            j = o + x * 3
            out[j] = (src[r0 + i] + src[r0 + i + 3] +
                      src[r1 + i] + src[r1 + i + 3]) >> 2
            out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                          src[r1 + i + 1] + src[r1 + i + 4]) >> 2
            out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                          src[r1 + i + 2] + src[r1 + i + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    rgb = downsample(render())
    write_png(os.path.join(out_dir, "entry.png"), rgb)


if __name__ == "__main__":
    main()
