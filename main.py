#!/usr/bin/env python3
"""THE WORLD TODAY - front page for Thursday 3 December 2026.

Pure-stdlib Python 3.13 program. Draws a 1024x1024 newspaper front page
summarising the world news of 3 December 2026 and writes it to
/output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png).

Everything is drawn in code: a fixed-width 5x7 bitmap font embedded below
as data, flat-colour vector illustrations, no external files, no network.
The output is deterministic: same bytes on every run.
"""

import os
import struct
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------------------
# 5x7 bitmap font. Each glyph is 7 rows of 5 bits; bit 4 is the leftmost
# column, bit 0 the rightmost. Fixed width 5, advance 6 at scale 1, so
# every glyph is rendered from all 7 of its rows with the same geometry.
# ---------------------------------------------------------------------------
FONT = {
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 21, 10),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
}

FONT.update({
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (31, 2, 4, 2, 1, 17, 14),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    " ": (0, 0, 0, 0, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 12, 12),
    ",": (0, 0, 0, 0, 0, 12, 4),
    ":": (0, 12, 12, 0, 12, 12, 0),
    ";": (0, 12, 12, 0, 12, 4, 8),
    "!": (4, 4, 4, 4, 4, 0, 4),
    "?": (14, 17, 1, 2, 4, 0, 4),
    "-": (0, 0, 0, 31, 0, 0, 0),
    "'": (4, 4, 8, 0, 0, 0, 0),
    '"': (10, 10, 10, 0, 0, 0, 0),
    "(": (2, 4, 8, 8, 8, 4, 2),
    ")": (8, 4, 2, 2, 2, 4, 8),
    "/": (1, 1, 2, 4, 8, 16, 16),
    "&": (12, 18, 20, 8, 21, 18, 13),
    "%": (25, 25, 2, 4, 8, 19, 19),
    "$": (4, 15, 20, 14, 5, 30, 4),
    "+": (0, 4, 4, 31, 4, 4, 0),
    "=": (0, 0, 31, 0, 31, 0, 0),
    "*": (0, 4, 21, 14, 21, 4, 0),
    "\u2022": (0, 0, 14, 14, 14, 0, 0),
})


def text_width(s, scale):
    """Width in pixels of string s at the given scale (fixed advance 6)."""
    if not s:
        return 0
    return (len(s) * 6 - 1) * scale


def wrap_text(s, max_width, scale):
    """Greedy word wrap; returns a list of lines that fit max_width px."""
    words = s.split(" ")
    lines = []
    cur = ""
    for w in words:
        trial = w if not cur else cur + " " + w
        if text_width(trial, scale) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class Canvas:
    """RGB framebuffer with flat-colour drawing primitives."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bg * (w * h))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = c

    def rect(self, x, y, w, h, c):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:(i + (x1 - x0) * 3)] = c * (x1 - x0)

    def hline(self, x, y, w, c, t=1):
        self.rect(x, y, w, t, c)

    def vline(self, x, y, h, c, t=1):
        self.rect(x, y, t, h, c)

    def line(self, x0, y0, x1, y1, c):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, c, fill=True):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d = (xx - cx) * (xx - cx) + (yy - cy) * (yy - cy)
                if fill:
                    if d <= r * r:
                        self.set(xx, yy, c)
                else:
                    if r * r - r <= d <= r * r + r:
                        self.set(xx, yy, c)

    def triangle(self, x0, y0, x1, y1, x2, y2, c):
        minx = max(0, min(x0, x1, x2))
        maxx = min(self.w - 1, max(x0, x1, x2))
        miny = max(0, min(y0, y1, y2))
        maxy = min(self.h - 1, max(y0, y1, y2))
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if den == 0:
            return
        for yy in range(miny, maxy + 1):
            for xx in range(minx, maxx + 1):
                a = ((y1 - y2) * (xx - x2) + (x2 - x1) * (yy - y2)) / den
                b = ((y2 - y0) * (xx - x2) + (x0 - x2) * (yy - y2)) / den
                cc = 1 - a - b
                if a >= 0 and b >= 0 and cc >= 0:
                    self.set(xx, yy, c)


def draw_char(cv, x, y, ch, scale, color):
    """Draw one glyph; every row of the glyph is sampled, all 5 columns."""
    glyph = FONT.get(ch, FONT["?"])
    for row in range(7):
        bits = glyph[row]
        for col in range(5):
            if (bits >> (4 - col)) & 1:
                cv.rect(x + col * scale, y + row * scale, scale, scale, color)


def draw_text(cv, x, y, s, scale, color, align="left"):
    w = text_width(s, scale)
    if align == "center":
        x = x - w // 2
    elif align == "right":
        x = x - w
    for i, ch in enumerate(s):
        draw_char(cv, x + i * 6 * scale, y, ch, scale, color)
    return w


def chunk(tag, data):
    c = tag + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def write_png(cv, path):
    raw = bytearray()
    stride = cv.w * 3
    for yy in range(cv.h):
        raw.append(0)
        raw += cv.px[yy * stride:(yy + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
PAPER = bytes((247, 242, 231))
INK = bytes((26, 26, 26))
RED = bytes((163, 18, 18))
BLUE = bytes((28, 61, 110))
GREY = bytes((110, 105, 95))
NIGHT = bytes((13, 24, 46))
NIGHT2 = bytes((8, 16, 32))
WIN = bytes((255, 205, 90))
FIRE = bytes((255, 122, 26))
FIRE2 = bytes((255, 190, 60))
SMOKE = bytes((70, 80, 100))
WHITE = bytes((255, 255, 255))
GREEN = bytes((118, 185, 0))
DARKGREEN = bytes((20, 60, 30))
GOLD = bytes((212, 175, 55))
TAN = bytes((232, 214, 180))
SKY = bytes((168, 205, 235))
FLAGRED = bytes((200, 16, 46))
FLAGBLUE = bytes((0, 70, 160))
FLAGYEL = bytes((255, 210, 0))


def star(cv, cx, cy, r, color):
    """Four-point sparkle: a plus of length r and diagonals half as long."""
    cv.line(cx - r, cy, cx + r, cy, color)
    cv.line(cx, cy - r, cx, cy + r, color)
    cv.line(cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2, color)
    cv.line(cx - r // 2, cy + r // 2, cx + r // 2, cy - r // 2, color)


def draw_lead_kyiv(cv, x, y, w, h):
    """Night skyline over Kyiv: dark sky, drone dots with trails, orange
    blasts over the rooftops, lit windows, the opera house dome."""
    cv.rect(x, y, w, h, NIGHT)
    # stars
    for sx, sy, sr in ((30, 18, 2), (120, 40, 2), (210, 14, 3), (330, 30, 2),
                       (470, 16, 2), (560, 44, 3), (700, 20, 2), (820, 36, 2),
                       (920, 14, 3), (640, 12, 2), (260, 52, 2), (880, 52, 2)):
        star(cv, x + sx, y + sy, sr, WHITE)
    # distant skyline
    for bx, bw, bh in ((0, 70, 70), (80, 46, 96), (136, 90, 60), (236, 54, 110),
                       (300, 80, 74), (390, 48, 100), (448, 96, 62),
                       (554, 60, 104), (624, 84, 70), (718, 52, 98),
                       (780, 88, 66), (878, 52, 90)):
        cv.rect(x + bx, y + h - bh - 26, bw, bh + 26, NIGHT2)
    # lit windows in the skyline
    for wx, wy in ((14, 96), (46, 120), (100, 84), (150, 128), (180, 104),
                   (250, 74), (320, 110), (360, 92), (410, 118), (470, 100),
                   (500, 130), (570, 84), (640, 122), (700, 96), (740, 128),
                   (800, 104), (850, 86), (900, 122), (930, 100)):
        cv.rect(x + wx, y + wy, 5, 7, WIN)
    # opera house dome, centre right
    cv.rect(x + 600, y + h - 84, 120, 58, NIGHT2)
    cv.circle(x + 660, y + h - 84, 34, NIGHT2)
    cv.rect(x + 656, y + h - 122, 8, 12, WIN)
    # explosion blasts: concentric circles with spikes
    for ex, ey, r in ((180, 108, 26), (430, 96, 32), (790, 104, 24)):
        cv.circle(x + ex, y + ey, r + 14, FIRE2)
        cv.circle(x + ex, y + ey, r + 4, FIRE)
        cv.circle(x + ex, y + ey, r - 8, bytes((255, 230, 140)))
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, -1), (0, 1)):
            cv.line(x + ex, y + ey, x + ex + dx * (r + 26),
                    y + ey + dy * (r + 26), FIRE2)
    # smoke columns above the blasts
    for sx in (160, 200, 410, 450, 775, 810):
        cv.circle(x + sx, y + 52, 12, SMOKE)
        cv.circle(x + sx + 8, y + 34, 9, SMOKE)
    # drones: small dark crosses with dotted trails
    for dx, dy, ln in ((90, 30, 46), (350, 22, 60), (600, 30, 50), (860, 24, 56)):
        for t in range(0, ln, 8):
            cv.set(x + dx - t, y + dy, WHITE)
        cv.rect(x + dx - 2, y + dy - 2, 5, 5, WHITE)
        cv.rect(x + dx - 6, y + dy - 1, 13, 3, WHITE)
    # ground line
    cv.rect(x, y + h - 8, w, 8, bytes((4, 8, 16)))


def draw_icon_chip(cv, x, y, w, h):
    """Nvidia: green chip on dark blue, with a capitol dome behind."""
    cv.rect(x, y, w, h, bytes((10, 25, 45)))
    cv.circle(x + w // 2, y + h - 14, 34, bytes((30, 55, 95)))
    cv.rect(x + w // 2 - 34, y + h - 16, 68, 16, bytes((30, 55, 95)))
    cv.rect(x + w // 2 - 2, y + h - 52, 4, 10, bytes((30, 55, 95)))
    cv.rect(x + 14, y + 12, 52, 40, GREEN)
    cv.rect(x + 24, y + 22, 32, 20, DARKGREEN)
    for px in (14, 26, 38, 50, 62):
        cv.rect(x + px, y + 4, 4, 8, GREEN)
        cv.rect(x + px, y + 52, 4, 8, GREEN)
    for py in (12, 24, 36, 48):
        cv.rect(x + 6, y + py, 8, 4, GREEN)
        cv.rect(x + 66, y + py, 8, 4, GREEN)


def draw_icon_flags(cv, x, y, w, h):
    """Kim-Xi: Chinese and North Korean flags side by side on red."""
    cv.rect(x, y, w, h, FLAGRED)
    cv.rect(x + 8, y + 10, 70, 44, FLAGRED)
    star(cv, x + 24, y + 26, 7, FLAGYEL)
    star(cv, x + 52, y + 20, 3, FLAGYEL)
    star(cv, x + 60, y + 30, 3, FLAGYEL)
    star(cv, x + 52, y + 40, 3, FLAGYEL)
    cv.rect(x + 90, y + 10, 70, 44, bytes((240, 240, 240)))
    cv.rect(x + 90, y + 10, 70, 12, FLAGBLUE)
    cv.rect(x + 90, y + 42, 70, 12, FLAGBLUE)
    cv.rect(x + 90, y + 22, 70, 20, FLAGRED)
    cv.circle(x + 110, y + 32, 10, WHITE)
    star(cv, x + 110, y + 32, 5, FLAGRED)
    cv.rect(x + 8, y + 54, 152, 4, GOLD)


def draw_icon_knesset(cv, x, y, w, h):
    """Bennett/Eisenkot: white Knesset building with a blue dome."""
    cv.rect(x, y, w, h, SKY)
    cv.rect(x + 20, y + 34, 128, 26, WHITE)
    cv.circle(x + 84, y + 34, 22, bytes((30, 90, 170)))
    cv.rect(x + 82, y + 8, 4, 8, bytes((30, 90, 170)))
    for cx in (30, 52, 74, 96, 118, 138):
        cv.rect(x + cx, y + 40, 6, 20, bytes((120, 140, 170)))
    cv.rect(x + 8, y + 60, 152, 4, bytes((60, 90, 130)))


def draw_icon_scales(cv, x, y, w, h):
    """Fort Hood: scales of justice on tan, US flag stripes at top."""
    cv.rect(x, y, w, h, TAN)
    for i in range(6):
        c = FLAGRED if i % 2 == 0 else WHITE
        cv.rect(x, y + i * 4, w, 4, c)
    cv.rect(x, y, 66, 22, FLAGBLUE)
    for sx in (12, 28, 44):
        for sy in (6, 14):
            star(cv, x + sx, y + sy, 2, WHITE)
    cv.rect(x + 82, y + 30, 4, 26, INK)
    cv.rect(x + 62, y + 30, 44, 3, INK)
    cv.line(x + 62, y + 33, x + 62, y + 44, INK)
    cv.line(x + 106, y + 33, x + 106, y + 44, INK)
    cv.triangle(x + 52, y + 44, x + 72, y + 44, x + 62, y + 54, INK)
    cv.triangle(x + 96, y + 44, x + 116, y + 44, x + 106, y + 54, INK)
    cv.rect(x + 76, y + 56, 16, 3, INK)


def draw_icon_gavel(cv, x, y, w, h):
    """Bolivia: courthouse on the red-yellow-green bands of its flag."""
    cv.rect(x, y, w, h, FLAGRED)
    cv.rect(x, y + 21, w, 22, FLAGYEL)
    cv.rect(x, y + 43, w, 21, bytes((0, 120, 60)))
    cv.rect(x + 24, y + 16, 120, 34, WHITE)
    cv.triangle(x + 24, y + 16, x + 144, y + 16, x + 84, y + 2, bytes((120, 40, 40)))
    for cx in (36, 58, 80, 102, 124):
        cv.rect(x + cx, y + 24, 8, 26, bytes((120, 140, 170)))
    cv.rect(x + 16, y + 50, 136, 4, bytes((90, 60, 40)))


def draw_icon_globe(cv, x, y, w, h):
    """Mercosur: globe with South America over a pale blue field."""
    cv.rect(x, y, w, h, bytes((190, 220, 245)))
    cv.circle(x + 84, y + 32, 26, bytes((40, 110, 190)))
    cv.circle(x + 84, y + 32, 22, bytes((90, 190, 120)))
    cv.triangle(x + 78, y + 16, x + 92, y + 16, x + 86, y + 34, bytes((40, 110, 190)))
    cv.triangle(x + 74, y + 34, x + 90, y + 34, x + 82, y + 52, bytes((40, 110, 190)))
    for ax in (20, 40, 60, 108, 128, 148):
        star(cv, x + ax, y + 12, 3, GOLD)
        star(cv, x + ax, y + 54, 3, GOLD)


# ---------------------------------------------------------------------------
# Stories of Thursday 3 December 2026. Every item below is a development
# of 3 December itself (event, announcement or first report that day),
# checked against the announcement time, not the roundup date:
# - Kyiv: 77 drones launched overnight into 3 Dec (Ukraine Air Force);
#   the 25 killed and the German embassy damage were Wednesday's raids.
# - Nvidia: public hearing Thursday 3 Dec; DOJ subpoenas reported 3 Dec.
# - Kim: left Beijing 3 Dec, closing the state visit; KCNA photos 3 Dec.
# - Bennett: refusal reported 3 Dec, a day after Eisenkot's deals.
# - Fort Hood: Army announced the move to Saturday on 3 Dec.
# - Bolivia: 15-year sentence reported 3 Dec (Le Monde / Folha).
# - Mercosur: 69th summit opens in Montevideo on 3 Dec.
# Deliberately NOT used: Buffett died 1 Dec, Epstein bill passed 2 Dec,
# Supreme Court AR-15 arguments 2 Dec, India Lok Sabha vote 1 Dec,
# Congo Ebola first doses 30 Nov - all of them headlined 3 Dec roundups
# but belong to earlier days.
# ---------------------------------------------------------------------------
LEAD_HEADLINE = ["RUSSIA RENEWS KYIV STRIKES", "77 DRONES FLY IN OVERNIGHT"]
LEAD_SUMMARY = (
    "RUSSIA LAUNCHED 77 DRONES OVERNIGHT INTO THURSDAY, UKRAINE'S AIR FORCE "
    "SAID, WITH HITS AT 12 SITES. IT FOLLOWS WEDNESDAY'S RAIDS THAT KILLED "
    "AT LEAST 25 PEOPLE AND DAMAGED THE GERMAN EMBASSY IN KYIV."
)

STORIES = [
    ("HUANG FACES CONGRESS OVER CHIPS IN CHINA",
     "HUANG FACED A PUBLIC HEARING AFTER 12 HOURS OF CLOSED TESTIMONY. "
     "PROSECUTORS SUBPOENAED NVIDIA OVER CHIPS SENT TO CHINA.",
     draw_icon_chip),
    ("KIM WRAPS UP FIRST STATE VISIT TO CHINA",
     "KIM JONG UN LEFT BEIJING AFTER TWO DAYS OF TALKS WITH XI JINPING. THE "
     "SIDES PLEDGED CLOSER TIES, WITH NO WORD ON DENUCLEARISATION.",
     draw_icon_flags),
    ("BENNETT BLOCKS EISENKOT'S PATH TO POWER",
     "BENNETT WILL NOT JOIN A MINORITY GOVERNMENT BACKED BY ARAB-LED "
     "PARTIES. EISENKOT'S BID TO REPLACE NETANYAHU STALLS.",
     draw_icon_knesset),
    ("FORT HOOD EXECUTION MOVED TO SATURDAY",
     "HASAN'S FIRING-SQUAD EXECUTION MOVED TO SATURDAY AFTER A COURT LIFTED "
     "THE STAY. FIRST U.S. MILITARY EXECUTION SINCE 1961.",
     draw_icon_scales),
    ("COUP GENERAL JAILED 15 YEARS IN BOLIVIA",
     "A BOLIVIAN COURT SENTENCED EX-ARMY CHIEF JUAN JOSE ZUNIGA TO 15 YEARS "
     "FOR LEADING THE FAILED COUP ATTEMPT OF JUNE 2024.",
     draw_icon_gavel),
    ("MERCOSUR SUMMIT OPENS AMID TRADE ROW",
     "LEADERS MET IN MONTEVIDEO FOR THE BLOC'S 69TH SUMMIT AS BRAZIL AND "
     "ARGENTINA CLASHED OVER TRADE DEALS WITH OUTSIDERS.",
     draw_icon_globe),
]

TICKER = "YEN PAST 160 PER DOLLAR \u2022 U.S. 10-YEAR ABOVE 5% \u2022 BRENT $92"
SOURCES = "SOURCES: BBC, AP, AFP, REUTERS, AL JAZEERA, THE GUARDIAN"


def build():
    cv = Canvas(W, H, PAPER)
    # outer frame
    cv.rect(0, 0, W, 4, INK)
    cv.rect(0, H - 4, W, 4, INK)
    cv.rect(0, 0, 4, H, INK)
    cv.rect(W - 4, 0, 4, H, INK)

    # masthead
    draw_text(cv, W // 2, 30, "THE WORLD TODAY", 10, INK, align="center")
    cv.hline(28, 116, 968, INK, 3)
    draw_text(cv, W // 2, 128, "THURSDAY 3 DECEMBER 2026", 3, RED, align="center")
    cv.hline(28, 156, 968, INK, 2)
    cv.hline(28, 161, 968, INK, 1)

    # lead story
    draw_text(cv, 28, 176, "KYIV, UKRAINE - THE WAR", 2, RED)
    y = 198
    for line in LEAD_HEADLINE:
        draw_text(cv, 28, y, line, 5, INK)
        y += 40
    draw_lead_kyiv(cv, 28, 282, 968, 186)
    y = 482
    for line in wrap_text(LEAD_SUMMARY, 968, 2):
        draw_text(cv, 28, y, line, 2, INK)
        y += 17
    cv.hline(28, 540, 968, INK, 2)

    # six stories: icon left, headline scale 3, two summary lines scale 2
    y = 552
    for headline, summary, icon in STORIES:
        icon(cv, 28, y, 168, 64)
        draw_text(cv, 212, y + 1, headline, 3, INK)
        lines = wrap_text(summary, 784, 2)[:2]
        yy = y + 27
        for line in lines:
            draw_text(cv, 212, yy, line, 2, INK)
            yy += 16
        cv.hline(28, y + 68, 968, GREY, 1)
        y += 70

    # footer: markets ticker and sources
    draw_text(cv, W // 2, 980, TICKER, 2, BLUE, align="center")
    draw_text(cv, W // 2, 1000, SOURCES, 2, GREY, align="center")
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    cv = build()
    write_png(cv, path)


if __name__ == "__main__":
    main()
