#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A deterministic, stdlib-only procedural illustration.  Everything is drawn
with a tiny supersampled rasteriser (ellipses, polygons, capsules and
bezier strokes) and encoded with a hand-written PNG writer, so the same
bytes come out on every run.  No network, no randomness, no assets.

Composition notes (the joke has to land in one glance):
  * the cat sits bolt upright, paws together, tail curled neatly, wearing
    a halo and a wide-eyed stare straight at the viewer;
  * to its right the mug lies on its side in a glossy coffee spill;
  * a trail of little coffee paw-prints leads from the spill to the cat.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2                      # supersample factor, box-downsampled at the end
CW, CH = W * SS, H * SS


def hexcol(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def blend(self, x, y, col, a):
        if a <= 0:
            return
        i = (y * CW + x) * 3
        if a >= 1:
            self.px[i], self.px[i + 1], self.px[i + 2] = col
        else:
            b = 1.0 - a
            self.px[i] = int(col[0] * a + self.px[i] * b)
            self.px[i + 1] = int(col[1] * a + self.px[i + 1] * b)
            self.px[i + 2] = int(col[2] * a + self.px[i + 2] * b)

    def vgrad(self, y0, y1, top, bot):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            row = bytes(col) * CW
            self.px[y * CW * 3:(y + 1) * CW * 3] = row

    def span(self, x0, x1, y, col, a):
        x0, x1 = max(0, x0), min(CW, x1)
        if x1 <= x0 or y < 0 or y >= CH:
            return
        i = (y * CW + x0) * 3
        if a >= 1:
            self.px[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)
        else:
            b = 1.0 - a
            for j in range(i, i + (x1 - x0) * 3, 3):
                self.px[j] = int(col[0] * a + self.px[j] * b)
                self.px[j + 1] = int(col[1] * a + self.px[j + 1] * b)
                self.px[j + 2] = int(col[2] * a + self.px[j + 2] * b)

    def ellipse(self, cx, cy, rx, ry, col, a=1.0, rot=0.0):
        if rot == 0.0:
            cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
            for y in range(max(0, int(cy - ry)), min(CH, int(cy + ry) + 1)):
                v = (y - cy) / ry
                if abs(v) >= 1:
                    continue
                dx = rx * math.sqrt(1 - v * v)
                self.span(int(cx - dx), int(cx + dx) + 1, y, col, a)
            return
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        r = max(rx, ry) + 2
        ca, sa = math.cos(rot), math.sin(rot)
        for y in range(max(0, int(cy - r)), min(CH, int(cy + r) + 1)):
            dy = y - cy
            for x in range(max(0, int(cx - r)), min(CW, int(cx + r) + 1)):
                dx = x - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1.0:
                    self.blend(x, y, col, a)

    def ring(self, cx, cy, rx, ry, thick, col, a=1.0, rot=0.0):
        cx, cy, rx, ry, thick = cx * SS, cy * SS, rx * SS, ry * SS, thick * SS
        r = max(rx, ry) + thick + 2
        ca, sa = math.cos(rot), math.sin(rot)
        for y in range(max(0, int(cy - r)), min(CH, int(cy + r) + 1)):
            dy = y - cy
            for x in range(max(0, int(cx - r)), min(CW, int(cx + r) + 1)):
                dx = x - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                d = abs(math.sqrt(u * u + v * v) - 1.0) * min(rx, ry)
                if d <= thick / 2:
                    self.blend(x, y, col, a)

    def poly(self, pts, col, a=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(CH, int(max(ys)) + 1)):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(int(nodes[i]), int(nodes[i + 1]) + 1, y, col, a)

    def capsule(self, x1, y1, x2, y2, r, col, a=1.0):
        x1, y1, x2, y2, r = x1 * SS, y1 * SS, x2 * SS, y2 * SS, r * SS
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        for y in range(max(0, int(min(y1, y2) - r - 1)), min(CH, int(max(y1, y2) + r + 2))):
            for x in range(max(0, int(min(x1, x2) - r - 1)), min(CW, int(max(x1, x2) + r + 2))):
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
                ex, ey = x1 + t * dx - x, y1 + t * dy - y
                if ex * ex + ey * ey <= r * r:
                    self.blend(x, y, col, a)

    def bezier(self, p0, p1, p2, p3, r, col, a=1.0, steps=56):
        prev = None
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            if prev:
                if r >= 7:
                    self.ellipse(x, y, r, r, col, a)
                else:
                    self.capsule(prev[0], prev[1], x, y, r, col, a)
            prev = (x, y)

    def rrect(self, x, y, w, h, r, col, a=1.0):
        self.poly([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                   (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)], col, a)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, col, a)

    def downsample(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                i = (y * W + x) * 3
                for k in range(3):
                    s = 0
                    for dy in range(SS):
                        base = ((y * SS + dy) * CW + x * SS) * 3 + k
                        for dx in range(SS):
                            s += self.px[base + dx * 3]
                    out[i + k] = s // (SS * SS)
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# palette ---------------------------------------------------------------
WALL_T, WALL_B = hexcol("#f7e3c2"), hexcol("#eecfa3")
TABLE_T, TABLE_B = hexcol("#b07a4a"), hexcol("#8a5a33")
WOOD_LINE = hexcol("#7c4f2a")
FUR = hexcol("#f2a24b")
FUR_D = hexcol("#d97f2e")
FUR_DD = hexcol("#b85f1d")
CREAM = hexcol("#fff3df")
PINK = hexcol("#f49bb4")
INK = hexcol("#3a2a20")
COFFEE = hexcol("#4a2a16")
COFFEE_L = hexcol("#6f4423")
MUG = hexcol("#1f8a8c")
MUG_D = hexcol("#14686b")
MUG_L = hexcol("#35a8ab")
GOLD = hexcol("#f7c948")
GREEN = hexcol("#3f9e4d")
WHITE = (255, 255, 255)


def shadow(c, cx, cy, rx, ry, strength=0.28):
    for i in range(6, 0, -1):
        c.ellipse(cx, cy, rx * (0.8 + 0.07 * i), ry * (0.8 + 0.07 * i),
                  hexcol("#5a3a20"), strength / 6)


def paw_print(c, cx, cy, s, rot, a=0.85):
    ca, sa = math.cos(rot), math.sin(rot)

    def place(dx, dy, rx, ry):
        c.ellipse(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca,
                  rx, ry, COFFEE, a, rot)
    place(0, 6 * s, 13 * s, 10 * s)
    for dx, dy in ((-15, -6), (-5, -12), (5, -12), (15, -6)):
        place(dx * s, dy * s, 5.5 * s, 7.5 * s)


def draw():
    c = Canvas()
    # room: warm wall over a wooden table
    c.vgrad(0, 700, WALL_T, WALL_B)
    c.vgrad(700, 1024, TABLE_T, TABLE_B)
    c.poly([(0, 700), (1024, 700), (1024, 716), (0, 716)], hexcol("#96653c"))
    for i, y in enumerate((782, 862, 948)):
        c.capsule(0, y, 1024, y - 6, 2.5, WOOD_LINE, 0.45)
    for x, y, ln in ((120, 820, 180), (640, 905, 220), (240, 985, 260), (800, 800, 150)):
        c.capsule(x, y, x + ln, y - 4, 2, WOOD_LINE, 0.3)
    # window light, upper left
    c.rrect(56, 64, 250, 330, 18, hexcol("#fff6e0"))
    c.rrect(56, 64, 250, 330, 18, hexcol("#e8c890"), 0.0)
    c.rrect(74, 82, 214, 294, 12, hexcol("#bfe3ea"))
    c.ellipse(140, 160, 46, 46, hexcol("#ffe9a3"))
    c.ellipse(228, 322, 52, 30, hexcol("#a8d3b8"))
    c.ellipse(152, 346, 54, 26, hexcol("#93c7a5"))
    c.capsule(181, 82, 181, 376, 6, hexcol("#fff6e0"))
    c.capsule(74, 229, 288, 229, 6, hexcol("#fff6e0"))
    c.poly([(306, 394), (640, 700), (300, 700), (90, 420)], hexcol("#fff2cf"), 0.20)
    # crooked picture frame, upper right: a fish, naturally
    c.poly([(742, 92), (952, 70), (968, 262), (758, 286)], hexcol("#8a5a33"))
    c.poly([(762, 112), (934, 94), (946, 242), (776, 262)], hexcol("#fdf3dd"))
    c.ellipse(858, 178, 62, 30, hexcol("#7fb6c9"), 1.0, -0.08)
    c.poly([(912, 178), (946, 150), (946, 206)], hexcol("#5d99ad"))
    c.ellipse(824, 170, 6, 6, INK)
    # hanging plant, top centre-right
    c.capsule(640, 0, 640, 74, 3, hexcol("#a67c52"))
    c.poly([(596, 74), (684, 74), (668, 138), (612, 138)], hexcol("#c96f4a"))
    for dx, dy, r in ((-34, -6, 30), (0, -22, 36), (34, -6, 30), (-18, 16, 24), (20, 16, 24)):
        c.ellipse(640 + dx, 74 + dy, r, r * 0.8, hexcol("#5da463"))
    for dx, ln in ((-40, 58), (-14, 88), (16, 74), (42, 52)):
        c.bezier((640 + dx, 96), (632 + dx, 140), (652 + dx, 170),
                 (640 + dx, 96 + ln), 4, hexcol("#4c8a52"), 0.9, 40)
        c.ellipse(640 + dx, 100 + ln, 11, 15, hexcol("#5da463"))

    # ---- coffee spill (under everything on the table) ----
    shadow(c, 800, 872, 215, 52, 0.30)
    spill = [(618, 838), (700, 806), (812, 800), (916, 826), (956, 866),
             (918, 908), (800, 930), (684, 920), (612, 888)]
    c.poly(spill, COFFEE)
    for cx, cy, rx, ry in ((700, 840, 95, 34), (850, 852, 105, 38), (775, 895, 120, 34)):
        c.ellipse(cx, cy, rx, ry, COFFEE)
    c.ellipse(742, 848, 88, 22, COFFEE_L, 0.75)
    c.ellipse(872, 878, 62, 16, COFFEE_L, 0.6)
    c.ellipse(712, 838, 44, 9, hexcol("#a9743f"), 0.8, -0.08)   # glossy streak
    c.ellipse(858, 862, 30, 7, hexcol("#a9743f"), 0.7, -0.06)
    for cx, cy, r in ((596, 862, 13), (578, 896, 9), (968, 842, 11),
                      (946, 924, 8), (660, 948, 10), (905, 952, 7)):
        c.ellipse(cx, cy, r, r * 0.62, COFFEE, 0.92)
    c.ellipse(632, 868, 52, 30, COFFEE)
    c.ellipse(596, 884, 30, 18, COFFEE)
    # scattered coffee beans for craft
    for bx, by, rot in ((652, 812, 0.6), (946, 812, -0.4), (884, 940, 0.3)):
        c.ellipse(bx, by, 15, 10, hexcol("#5d3a1e"), 1.0, rot)
        c.capsule(bx - 10 * math.cos(rot), by - 10 * math.sin(rot),
                  bx + 10 * math.cos(rot), by + 10 * math.sin(rot), 2.2, COFFEE, 0.9)
    # the evidence: paw-prints from the spill to the cat
    paw_print(c, 606, 952, 1.15, -0.45, 0.95)
    paw_print(c, 524, 978, 1.2, -0.2, 0.9)
    paw_print(c, 452, 952, 1.1, -0.5, 0.75)

    # ---- knocked-over mug: short and fat, mouth toward viewer-left ----
    shadow(c, 806, 852, 158, 36, 0.35)
    # handle arching up behind the body, unmistakably a mug handle
    c.ring(934, 748, 44, 62, 24, MUG_D, 1.0, 0.22)
    c.ring(934, 748, 44, 62, 13, MUG, 1.0, 0.22)
    # body: a lying cylinder, tilted nose-down into the spill
    c.poly([(694, 726), (888, 678), (914, 806), (712, 858)], MUG)
    c.ellipse(900, 742, 38, 66, MUG_D, 1.0, 0.20)          # base
    c.ellipse(894, 736, 26, 52, MUG, 1.0, 0.20)
    c.poly([(706, 764), (900, 714), (906, 752), (710, 806)], MUG_L, 0.9)   # sheen
    c.poly([(694, 726), (888, 678), (894, 702), (700, 752)], hexcol("#5fc2c4"), 0.85)
    c.poly([(712, 830), (910, 782), (914, 806), (712, 858)], MUG_D, 0.55)  # underside shade
    # open mouth with coffee still in it
    c.ellipse(700, 792, 46, 68, hexcol("#eaf6f6"), 1.0, 0.14)
    c.ellipse(698, 794, 36, 56, COFFEE, 1.0, 0.14)
    c.ellipse(688, 776, 19, 28, COFFEE_L, 0.9, 0.14)
    c.ellipse(682, 762, 8, 12, hexcol("#c98d4e"), 0.9, 0.14)
    # coffee dribbling out of the mouth into the spill
    c.bezier((680, 842), (654, 862), (642, 868), (628, 882), 10, COFFEE, 0.95, 40)
    c.bezier((696, 852), (678, 872), (670, 880), (662, 894), 6, COFFEE, 0.9, 40)
    # a white paw motif printed on the mug
    c.ellipse(800, 768, 20, 15, WHITE, 0.94, -0.18)
    for dx, dy in ((-24, -19), (-8, -26), (8, -26), (24, -19)):
        c.ellipse(800 + dx, 768 + dy, 8, 10, WHITE, 0.94, -0.18)
    # steam curls still rising, because it was fresh
    for x0 in (748, 826):
        c.bezier((x0, 684), (x0 - 28, 632), (x0 + 28, 598), (x0 - 6, 540),
                 7, WHITE, 0.55, 56)
        c.bezier((x0, 684), (x0 - 28, 632), (x0 + 28, 598), (x0 - 6, 540),
                 3, WHITE, 0.6, 56)

    # ---- the cat: sitting upright, paws together, butter wouldn't melt ----
    shadow(c, 392, 922, 238, 46, 0.34)
    # haunches and body
    c.ellipse(268, 800, 96, 128, FUR, 1.0, 0.25)
    c.ellipse(516, 800, 96, 128, FUR, 1.0, -0.25)
    c.ellipse(392, 726, 178, 238, FUR)
    c.ellipse(392, 700, 158, 220, hexcol("#f7b264"), 0.55)
    # cream chest
    c.ellipse(392, 748, 96, 168, CREAM)
    c.ellipse(392, 700, 78, 120, hexcol("#fff9ec"))
    # body stripes on the flanks
    for sx, sy, ln, ang in ((238, 660, 62, 0.5), (232, 730, 70, 0.35), (246, 800, 60, 0.2),
                            (546, 660, 62, -0.5), (552, 730, 70, -0.35), (538, 800, 60, -0.2)):
        c.capsule(sx, sy, sx + ln * math.cos(ang) * (1 if sx < 392 else -1),
                  sy + ln * math.sin(ang) * 0.6, 9, FUR_DD, 0.55)
    # front legs, perfectly parallel, paws together
    for lx in (344, 440):
        c.rrect(lx - 34, 742, 68, 178, 32, FUR)
        c.rrect(lx - 34, 742, 30, 178, 15, hexcol("#f7b264"), 0.6)
        c.ellipse(lx, 918, 42, 26, CREAM)                   # paw
        for tx in (-14, 14):
            c.capsule(lx + tx, 902, lx + tx, 926, 3, FUR_DD, 0.7)
        c.capsule(lx - 30, 800, lx + 30, 800, 7, FUR_DD, 0.5)   # leg stripe
    c.ellipse(452, 922, 20, 12, COFFEE, 0.8, -0.2)
    c.ellipse(468, 912, 9, 7, COFFEE, 0.75)
    # tail curled across the front, striped, cream tip: very composed
    c.bezier((262, 906), (250, 962), (380, 982), (548, 954), 27, FUR_D)
    c.bezier((262, 906), (250, 962), (380, 982), (548, 954), 20, FUR)
    for tx, ty in ((300, 940), (380, 958), (458, 960), (518, 952)):
        c.capsule(tx, ty - 17, tx + 11, ty + 16, 7, FUR_DD, 0.7)
    c.ellipse(566, 948, 30, 22, CREAM, 1.0, -0.35)
    # ears
    for sgn in (-1, 1):
        bx = 392 + sgn * 128
        c.poly([(bx - sgn * 78, 392), (bx + sgn * 6, 196), (bx + sgn * 92, 356)], FUR_D)
        c.poly([(bx - sgn * 52, 368), (bx + sgn * 2, 244), (bx + sgn * 62, 344)], FUR)
        c.poly([(bx - sgn * 30, 350), (bx + sgn * 0, 272), (bx + sgn * 38, 336)], PINK)
    # head
    c.ellipse(392, 428, 196, 172, FUR)
    c.ellipse(392, 408, 178, 152, hexcol("#f7b264"), 0.5)
    c.ellipse(292, 500, 74, 62, FUR, 1.0, 0.3)              # cheeks
    c.ellipse(492, 500, 74, 62, FUR, 1.0, -0.3)
    # forehead stripes
    for dx, ln in ((-72, 52), (-26, 66), (26, 66), (72, 52)):
        c.capsule(392 + dx, 268, 392 + dx * 0.82, 268 + ln, 9, FUR_DD, 0.65)
    # cream muzzle
    c.ellipse(392, 528, 104, 72, CREAM)
    c.ellipse(340, 512, 52, 42, CREAM)
    c.ellipse(444, 512, 52, 42, CREAM)
    # blush
    c.ellipse(262, 512, 34, 18, PINK, 0.55, 0.15)
    c.ellipse(522, 512, 34, 18, PINK, 0.55, -0.15)
    # wide innocent eyes, staring straight at the viewer, brows up
    for ex in (308, 476):
        c.ellipse(ex, 438, 47, 54, WHITE)
        c.ellipse(ex, 442, 36, 44, GREEN)
        c.ellipse(ex, 442, 36, 44, hexcol("#57bd68"), 0.45)
        c.ellipse(ex - 7, 438, 19, 30, INK)                 # pupil glances away from the mug
        c.ellipse(ex - 18, 420, 11, 11, WHITE)              # catchlights
        c.ellipse(ex + 4, 458, 6, 6, WHITE, 0.9)
        c.ring(ex, 438, 47, 54, 5, INK, 0.85)
        c.bezier((ex - 44, 366), (ex - 14, 344), (ex + 22, 344), (ex + 46, 364),
                 6, FUR_DD, 0.8, 40)                        # raised brow
    # nose and tiny 'w' mouth
    c.poly([(374, 508), (410, 508), (392, 530)], hexcol("#e86a8a"))
    c.ellipse(392, 512, 19, 11, hexcol("#f2829e"))
    c.bezier((392, 532), (380, 550), (362, 552), (350, 540), 4.5, INK, 0.9, 40)
    c.bezier((392, 532), (404, 550), (422, 552), (434, 540), 4.5, INK, 0.9, 40)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -26), (2, -4), (20, 20)):
            c.bezier((392 + sgn * 66, 516 + dy), (392 + sgn * 140, 510 + dy + tilt * 0.4),
                     (392 + sgn * 196, 508 + dy + tilt), (392 + sgn * 238, 504 + dy + tilt * 1.25),
                     3, WHITE, 0.95, 40)
    # the halo: Exhibit A for the defence
    c.ring(392, 168, 104, 30, 17, hexcol("#e8a91c"), 0.9, -0.04)
    c.ring(392, 164, 104, 30, 11, GOLD, 1.0, -0.04)
    c.ring(392, 160, 104, 30, 4, hexcol("#ffe08a"), 0.95, -0.04)
    for sx, sy, r in ((252, 150, 7), (536, 128, 6), (492, 196, 5), (300, 208, 5)):
        c.poly([(sx, sy - r * 2.4), (sx + r * 0.7, sy - r * 0.7), (sx + r * 2.4, sy),
                (sx + r * 0.7, sy + r * 0.7), (sx, sy + r * 2.4), (sx - r * 0.7, sy + r * 0.7),
                (sx - r * 2.4, sy), (sx - r * 0.7, sy - r * 0.7)], GOLD, 0.95)
    paw_print(c, 668, 952, 1.25, -0.5, 0.95)
    paw_print(c, 566, 978, 1.2, -0.15, 0.85)
    return c.downsample()


def main():
    rgb = draw()
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        write_png(out, rgb)
    except OSError:
        out = os.path.join("output", "entry.png")
        os.makedirs("output", exist_ok=True)
        write_png(out, rgb)
    print(out)


if __name__ == "__main__":
    main()
