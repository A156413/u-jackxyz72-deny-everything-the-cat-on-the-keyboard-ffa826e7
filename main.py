#!/usr/bin/env python3
"""Deny Everything: a cat caught on the keyboard, paw still on the keys.

Pure standard library. Draws a 1024x1024 picture with hand-written
raster primitives (2x supersampled, then box-downscaled) and encodes
the PNG by hand. Deterministic, no network, no assets.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor
CW, CH = W * SS, H * SS
px = bytearray(CW * CH * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def blend(x, y, color, a=1.0):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        if a >= 1.0:
            px[i], px[i + 1], px[i + 2] = color
        elif a > 0.0:
            b = 1.0 - a
            px[i] = clamp(px[i] * b + color[0] * a)
            px[i + 1] = clamp(px[i + 1] * b + color[1] * a)
            px[i + 2] = clamp(px[i + 2] * b + color[2] * a)


def S(v):
    return v * SS


def span(y, xa, xb, color, a=1.0):
    """Fill one horizontal run; slice assignment keeps big shapes fast."""
    if y < 0 or y >= CH:
        return
    xa, xb = max(0, int(xa)), min(CW, int(xb))
    if xb <= xa:
        return
    i0, i1 = (y * CW + xa) * 3, (y * CW + xb) * 3
    if a >= 1.0:
        px[i0:i1] = bytes(color) * (xb - xa)
    elif a > 0.0:
        b = 1.0 - a
        for i in range(i0, i1, 3):
            px[i] = clamp(px[i] * b + color[0] * a)
            px[i + 1] = clamp(px[i + 1] * b + color[1] * a)
            px[i + 2] = clamp(px[i + 2] * b + color[2] * a)


def rect(x0, y0, x1, y1, color, a=1.0):
    for y in range(int(S(y0)), int(S(y1))):
        span(y, S(x0), S(x1), color, a)


def rrect(x0, y0, x1, y1, r, color, a=1.0):
    x0, y0, x1, y1, r = S(x0), S(y0), S(x1), S(y1), S(r)
    for y in range(int(y0), int(y1)):
        dy = max(y0 + r - y, 0, y - (y1 - r - 1))
        inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0
        span(y, x0 + inset, x1 - inset, color, a)


def ellipse(cx, cy, rx, ry, color, a=1.0, rot=0.0):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) <= 1.0:
                half = rx * math.sqrt(1.0 - t * t)
                span(y, cx - half, cx + half, color, a)
        return
    ext = max(rx, ry) + 2
    cs, sn = math.cos(rot), math.sin(rot)
    for y in range(int(cy - ext), int(cy + ext)):
        for x in range(int(cx - ext), int(cx + ext)):
            dx, dy = x - cx, y - cy
            u = dx * cs + dy * sn
            v = -dx * sn + dy * cs
            if (u / rx) ** 2 + (v / ry) ** 2 <= 1.0:
                blend(x, y, color, a)


def ring(cx, cy, rx, ry, thick, color, a=1.0, rot=0.0, a0=0.0, a1=math.tau):
    cx, cy, rx, ry, thick = S(cx), S(cy), S(rx), S(ry), S(thick)
    ext = max(rx, ry) + thick + 2
    cs, sn = math.cos(rot), math.sin(rot)
    for y in range(int(cy - ext), int(cy + ext)):
        for x in range(int(cx - ext), int(cx + ext)):
            dx, dy = x - cx, y - cy
            u = dx * cs + dy * sn
            v = -dx * sn + dy * cs
            d = math.sqrt((u / rx) ** 2 + (v / ry) ** 2)
            ang = math.atan2(v / ry, u / rx) % math.tau
            if abs(d - 1.0) * min(rx, ry) <= thick / 2 and a0 <= ang <= a1:
                blend(x, y, color, a)


def poly(points, color, a=1.0):
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], color, a)


def line(x0, y0, x1, y1, thick, color, a=1.0):
    steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS * 2))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                thick / 2, thick / 2, color, a)


def curve(p0, p1, p2, thick, color, a=1.0):
    steps = 90
    prev = p0
    for i in range(1, steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        line(prev[0], prev[1], x, y, thick, color, a)
        prev = (x, y)


# tiny 5x7 font, only the glyphs the gibberish needs
FONT = {
    'a': "01110 10001 10001 11111 10001 10001 10001",
    's': "01111 10000 10000 01110 00001 00001 11110",
    'd': "11110 10001 10001 10001 10001 10001 11110",
    'f': "11111 10000 10000 11110 10000 10000 10000",
    'g': "01110 10001 10000 10111 10001 10001 01111",
    'h': "10001 10001 10001 11111 10001 10001 10001",
    'j': "00111 00010 00010 00010 00010 10010 01100",
    'k': "10001 10010 10100 11000 10100 10010 10001",
    'l': "10000 10000 10000 10000 10000 10000 11111",
    ';': "00000 00110 00110 00000 00110 00110 01100",
    'q': "01110 10001 10001 10001 10101 10010 01101",
    'w': "10001 10001 10001 10101 10101 10101 01010",
    'e': "11111 10000 10000 11110 10000 10000 11111",
    'r': "11110 10001 10001 11110 10100 10010 10001",
    't': "11111 00100 00100 00100 00100 00100 00100",
    'y': "10001 10001 01010 00100 00100 00100 00100",
    'u': "10001 10001 10001 10001 10001 10001 01110",
    'i': "01110 00100 00100 00100 00100 00100 01110",
    'o': "01110 10001 10001 10001 10001 10001 01110",
    'p': "11110 10001 10001 11110 10000 10000 10000",
    'z': "11111 00001 00010 00100 01000 10000 11111",
    'x': "10001 01010 00100 00100 00100 01010 10001",
    'c': "01110 10001 10000 10000 10000 10001 01110",
    'v': "10001 10001 10001 10001 10001 01010 00100",
    'b': "11110 10001 10001 11110 10001 10001 11110",
    'n': "10001 11001 10101 10011 10001 10001 10001",
    'm': "10001 11011 10101 10101 10001 10001 10001",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(x, y, s, scale, color):
    cx = x
    for ch in s:
        glyph = FONT.get(ch, FONT[' ']).split()
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    rect(cx + gx * scale, y + gy * scale,
                         cx + (gx + 1) * scale, y + (gy + 1) * scale, color)
        cx += 6 * scale


# palette
INK = (38, 26, 34)
FUR = (242, 150, 62)
FUR_D = (214, 112, 38)
FUR_DD = (176, 82, 28)
CREAM = (255, 238, 214)
PINK = (250, 150, 160)
PINK_D = (232, 105, 125)


def background():
    top, bot = (43, 32, 66), (94, 52, 44)
    for y in range(H):
        t = y / H
        c = tuple(clamp(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        rect(0, y, W, y + 1, c)
    # warm lamp glow, upper left
    for r, a in ((430, 0.10), (320, 0.12), (210, 0.14)):
        ellipse(120, 90, r, r * 0.8, (255, 190, 110), a)
    # desk
    poly([(0, 800), (1024, 760), (1024, 1024), (0, 1024)], (122, 74, 52))
    poly([(0, 800), (1024, 760), (1024, 792), (0, 834)], (150, 96, 64))


def monitor():
    # glow halo behind the screen
    ellipse(790, 290, 330, 260, (140, 220, 235), 0.16)
    ellipse(790, 290, 260, 205, (170, 235, 245), 0.16)
    # stand + bezel, tucked top-right so the cat owns the left
    poly([(760, 440), (845, 440), (868, 530), (738, 530)], (30, 30, 44))
    rrect(588, 58, 1006, 462, 26, (24, 24, 38))
    rrect(608, 78, 986, 420, 14, (196, 240, 246))
    # screen sheen
    poly([(608, 420), (780, 78), (905, 78), (715, 420)], (255, 255, 255), 0.20)
    # the gibberish it just typed, kept fully inside the glass
    lines = [
        ("asdfghjkl", (30, 90, 105)),
        ("qwertyuio", (30, 90, 105)),
        ("zxcvbnm;;", (214, 70, 80)),
        ("ppppppppp", (30, 90, 105)),
        ("asdasdasd", (30, 90, 105)),
    ]
    for i, (s, c) in enumerate(lines):
        text(636, 104 + i * 58, s, 6, c)
    rect(636, 104 + 5 * 58, 672, 104 + 5 * 58 + 36, (30, 90, 105))  # cursor


def keyboard():
    # board in the foreground, slight perspective, keys big and readable
    poly([(36, 796), (988, 772), (1016, 1024), (8, 1024)], (36, 34, 52))
    poly([(36, 796), (988, 772), (994, 802), (42, 828)], (64, 60, 88))
    for r in range(4):
        y0 = 818 + r * 50
        for i in range(13):
            x0 = 62 + r * 5 + i * 71
            pressed = (r == 2 and i == 9)
            c = (255, 196, 64) if pressed else (214, 212, 230)
            rrect(x0, y0, x0 + 60, y0 + 40, 8, c)
            rrect(x0 + 5, y0 + 4, x0 + 55, y0 + 31, 6,
                  (255, 224, 130) if pressed else (248, 247, 252))
    # space bar along the front edge
    rrect(318, 986, 706, 1018, 9, (226, 224, 238))


def cat():
    # tail curling around the right side, striped
    curve((680, 830), (955, 855), (930, 660), 72, FUR)
    for t in (0.55, 0.72, 0.88):
        x = (1 - t) ** 2 * 680 + 2 * (1 - t) * t * 955 + t * t * 930
        y = (1 - t) ** 2 * 830 + 2 * (1 - t) * t * 855 + t * t * 660
        ellipse(x, y, 38, 38, FUR_D, 0.55)
    ellipse(930, 652, 41, 45, CREAM)          # tail tip

    # body sitting squarely on the board, lifted so the keys show
    ellipse(405, 725, 300, 215, FUR)
    ellipse(405, 760, 195, 155, CREAM)        # chest / belly
    # haunches planted among the keycaps
    ellipse(172, 845, 122, 98, FUR)
    ellipse(648, 845, 122, 98, FUR)
    for sx in (142, 198, 618, 674):          # haunch stripes
        curve((sx, 792), (sx + 18, 848), (sx, 905), 16, FUR_D, 0.8)
    # hind paws peeking out on the front row
    ellipse(196, 952, 78, 42, FUR)
    ellipse(620, 952, 78, 42, FUR)
    for hx in (196, 620):
        for dx in (-36, 0, 36):
            line(hx + dx, 928, hx + dx, 958, 8, FUR_D, 0.8)

    # ears
    poly([(172, 268), (202, 78), (355, 188)], FUR)
    poly([(632, 268), (608, 78), (458, 188)], FUR)
    poly([(208, 242), (224, 132), (318, 196)], PINK)
    poly([(596, 242), (586, 132), (494, 196)], PINK)

    # head: big, round, front and centre
    ellipse(402, 412, 292, 248, FUR)
    ellipse(402, 525, 198, 132, CREAM)        # muzzle / cheeks
    # forehead stripes
    for dx in (-92, -31, 31, 92):
        curve((402 + dx, 178), (402 + dx * 1.12, 242), (402 + dx, 300),
              20, FUR_D, 0.85)
    for sx, sy in ((138, 438), (148, 510), (666, 438), (656, 510)):
        curve((sx, sy), (sx + (46 if sx < 402 else -46), sy + 12),
              (sx + (70 if sx < 402 else -70), sy + 42), 15, FUR_D, 0.7)

    # innocent eyes: huge, glossy, glancing away from the screen
    for ex in (290, 515):
        ellipse(ex, 412, 76, 90, (255, 255, 255))
        ellipse(ex - 22, 396, 45, 57, (64, 160, 92))
        ellipse(ex - 26, 396, 24, 38, (20, 24, 20))
        ellipse(ex - 40, 366, 15, 15, (255, 255, 255))
        ellipse(ex - 8, 426, 8, 8, (255, 255, 255), 0.9)
        ring(ex, 412, 76, 90, 9, INK, 0.85, a0=math.pi * 1.05, a1=math.pi * 1.95)
    # raised worried brows
    curve((214, 300), (290, 262), (368, 292), 17, FUR_DD)
    curve((438, 292), (515, 262), (592, 300), 17, FUR_DD)

    # nose + tiny "o" of denial
    poly([(378, 515), (428, 515), (403, 547)], PINK_D)
    ellipse(403, 595, 26, 32, (120, 52, 58))
    ellipse(403, 607, 15, 16, PINK)
    # blush
    ellipse(196, 552, 52, 30, PINK, 0.55)
    ellipse(610, 552, 52, 30, PINK, 0.55)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-26, -34), (4, 0), (34, 34)):
            curve((403 + sgn * 118, 542 + dy),
                  (403 + sgn * 245, 542 + dy + tilt // 2),
                  (403 + sgn * 352, 542 + dy + tilt), 7, (255, 250, 240), 0.9)

    # raised paw in the foreground: the universal "wasn't me"
    curve((205, 700), (92, 615), (96, 495), 88, FUR)
    ellipse(98, 466, 64, 76, FUR)
    ellipse(98, 492, 33, 29, PINK)            # main pad
    for dx, dy in ((-42, -38), (-14, -52), (16, -52), (44, -36)):
        ellipse(98 + dx, 466 + dy, 15, 19, PINK)

    # front leg planted on the keys, paw flat over the glowing pressed key
    curve((565, 690), (650, 790), (718, 900), 98, FUR)
    ellipse(732, 928, 86, 54, FUR)
    for dx in (-50, -17, 17, 50):            # toe beans on the keycaps
        ellipse(732 + dx, 960, 17, 15, PINK)
        line(732 + dx, 896, 732 + dx, 928, 8, FUR_D, 0.8)
    # impact ticks around the pressed key
    for dx, dy in ((-128, -56), (130, -62), (-136, 28), (138, 24)):
        line(732 + dx * 0.74, 928 + dy * 0.74, 732 + dx, 928 + dy, 11,
             (255, 214, 90))

    # a tilted halo: totally innocent, obviously
    ring(408, 104, 126, 33, 20, (255, 205, 70), 0.95, rot=-0.16)
    ring(408, 104, 126, 33, 8, (255, 236, 160), 0.95, rot=-0.16)


def downscale():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


def main():
    background()
    monitor()
    keyboard()
    cat()
    rgb = downscale()
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        probe = os.path.join(out_dir, ".probe")
        with open(probe, "wb") as f:
            f.write(b"")
        os.remove(probe)
    except OSError:
        out_dir = os.path.join(os.getcwd(), "output")
        os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rgb)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
