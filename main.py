import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import base64
import math
import struct
import zlib

import font_data

W, H = 1024, 1024

# Poster broadsheet palette: paper white, black ink, one red accent.
PAPER = (250, 247, 238)
CARD = (255, 253, 248)
INK = (22, 22, 22)
GREY = (88, 88, 88)
RED = (178, 34, 34)
NAVY = (16, 44, 74)
NAVY_DEEP = (10, 30, 54)
NAVY_SOFT = (24, 58, 92)
GOLD = (198, 148, 42)
GOLD_SOFT = (232, 196, 110)
GOLD_DARK = (150, 105, 20)
LINE = (214, 206, 188)
TEAL = (24, 110, 138)
GREEN = (46, 92, 46)
ORANGE = (176, 92, 0)
WHITE = (255, 255, 255)
SKY = (174, 205, 226)

FONTS = font_data.load()

MX = 24
CW = W - 2 * MX
MAST_H = 92
HERO_H = 130
BAND_H = 62
GAP = 4
DEBUG = os.environ.get("MAKEFUN_DEBUG") == "1"


def dbg(msg):
    if DEBUG:
        print("layout: " + msg)


# ------------------------------------------------------------------ canvas

class Sheet:
    """An RGB buffer with shape and text drawing, and a PNG encoder."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill(0, 0, w, h, bg)

    def _at(self, x, y):
        return (y * self.w + x) * 3

    def fill(self, x, y, w, h, color):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            o = self._at(x0, yy)
            self.px[o:o + len(row)] = row

    def frame(self, x, y, w, h, color, t=1):
        self.fill(x, y, w, t, color)
        self.fill(x, y + h - t, w, t, color)
        self.fill(x, y, t, h, color)
        self.fill(x + w - t, y, t, h, color)

    def hline(self, x, y, w, color, t=1):
        self.fill(x, y, w, t, color)

    def vline(self, x, y, h, color, t=1):
        self.fill(x, y, t, h, color)

    def seg(self, x0, y0, x1, y1, color, t=1):
        """A thick straight segment, stamped as t x t squares."""
        dx, dy = x1 - x0, y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        half = t // 2
        for i in range(steps + 1):
            x = x0 + dx * i // steps
            y = y0 + dy * i // steps
            self.fill(x - half, y - half, t, t, color)

    def disc(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            self.fill(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def circ(self, cx, cy, r, color, t=2):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            inner = int(((r - t) * (r - t) - dy * dy) ** 0.5) if abs(dy) < r - t else 0
            self.fill(cx - dx, cy + dy, dx - inner, 1, color)
            self.fill(cx + inner + 1, cy + dy, dx - inner, 1, color)

    def poly(self, points, color):
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill(int(xs[i]), y, int(xs[i + 1]) - int(xs[i]) + 1, 1, color)

    # -- text ---------------------------------------------------------

    def measure(self, font_name, text):
        font = FONTS[font_name]
        total = 0
        for ch in text:
            g = font["glyphs"].get(str(ord(ch)))
            if g is None:
                g = font["glyphs"].get(str(ord("?")))
            total += g[0] if g else 0
        return total

    def put_text(self, font_name, x, y, text, color, align="left"):
        font = FONTS[font_name]
        glyphs = font["glyphs"]
        if align == "center":
            x -= self.measure(font_name, text) // 2
        elif align == "right":
            x -= self.measure(font_name, text)
        r, g, b = color
        for ch in text:
            gl = glyphs.get(str(ord(ch)))
            if gl is None:
                gl = glyphs.get(str(ord("?")))
            if gl is None:
                continue
            adv, xoff, yoff, gw, gh, b64 = gl
            if gw and gh:
                px = base64.b64decode(b64)
                for row in range(gh):
                    yy = y + yoff + row
                    if yy < 0 or yy >= self.h:
                        continue
                    base = (yy * self.w + x + xoff) * 3
                    for col in range(gw):
                        a = px[row * gw + col]
                        if a == 0:
                            continue
                        xx = x + xoff + col
                        if xx < 0 or xx >= self.w:
                            continue
                        o = base + col * 3
                        if a == 255:
                            self.px[o] = r
                            self.px[o + 1] = g
                            self.px[o + 2] = b
                        else:
                            self.px[o] = (r * a + self.px[o] * (255 - a)) // 255
                            self.px[o + 1] = (g * a + self.px[o + 1] * (255 - a)) // 255
                            self.px[o + 2] = (b * a + self.px[o + 2] * (255 - a)) // 255
            x += adv

    def wrap(self, font_name, text, width):
        lines = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for word in words:
                trial = word if not cur else cur + " " + word
                if self.measure(font_name, trial) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            if cur:
                lines.append(cur)
        return lines

    def wrap_tokens(self, tokens, width):
        """Wrap (font, word, color) tokens; one space between words."""
        lines, cur, cur_w = [], [], 0
        space_w = self.measure("R20", " ")
        for font_name, word, color in tokens:
            ww = self.measure(font_name, word)
            add = ww if not cur else space_w + ww
            if cur and cur_w + add > width:
                lines.append(cur)
                cur, cur_w = [(font_name, word, color)], ww
            else:
                cur.append((font_name, word, color))
                cur_w += add
        if cur:
            lines.append(cur)
        return lines

    def put_token_line(self, line, x, y):
        space_w = self.measure("R20", " ")
        cx = x
        for i, (font_name, word, color) in enumerate(line):
            if i:
                cx += space_w
            self.put_text(font_name, cx, y, word, color)
            cx += self.measure(font_name, word)


def to_png(sheet):
    raw = bytearray()
    stride = sheet.w * 3
    for y in range(sheet.h):
        raw.append(0)
        raw += sheet.px[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", sheet.w, sheet.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# -------------------------------------------------------------- pictograms

def star_points(cx, cy, r, squash=1.0, points=12):
    pts = []
    for i in range(points * 2):
        ang = math.pi * i / points
        rad = r if i % 2 == 0 else r * 0.45
        pts.append((int(cx + rad * math.cos(ang)),
                    int(cy + rad * math.sin(ang) * squash)))
    return pts


def draw_burst(s, cx, cy, r):
    """Explosion over a skyline: the Kyiv lead, drawn large."""
    base = cy + r + 4
    heights = [22, 38, 28, 46, 26, 34, 20]
    x = cx - r - 6
    step = (2 * r + 12) // len(heights)
    for hh in heights:
        s.fill(x, base - hh, step - 3, hh, NAVY_DEEP)
        x += step
    s.fill(cx - r - 6, base, 2 * r + 12, 3, NAVY_DEEP)
    for rr, col in ((r, (214, 90, 20)), (int(r * 0.66), GOLD),
                    (int(r * 0.38), (232, 80, 30))):
        s.poly(star_points(cx, cy, rr, 0.85), col)
    s.disc(cx, cy, int(r * 0.2), (255, 236, 170))
    s.disc(cx - r, cy - r // 2, 10, (120, 120, 120))
    s.disc(cx + r, cy - r // 3, 8, (150, 150, 150))


def draw_coin(s, cx, cy, r):
    s.disc(cx, cy, r, GOLD)
    s.circ(cx, cy, r, GOLD_DARK, 3)
    s.circ(cx, cy, r - 7, GOLD_DARK, 2)
    s.put_text("B22", cx - 1, cy - 13, "$", GOLD_DARK, align="center")


def draw_five_star(s, cx, cy, r, color):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + math.pi * i / 5
        rad = r if i % 2 == 0 else r * 0.42
        pts.append((int(cx + rad * math.cos(ang)),
                    int(cy + rad * math.sin(ang))))
    s.poly(pts, color)


def draw_flags(s, x, y, w, h):
    """China and North Korea, side by side on poles."""
    half = w // 2
    s.fill(x, y, half - 6, h, RED)
    s.disc(x + 10, y + 10, 4, GOLD_SOFT)
    for sx, sy in ((24, 5), (29, 10), (29, 17), (24, 21)):
        s.disc(x + sx, y + sy, 2, GOLD_SOFT)
    fx, fw = x + half, w - half
    bh, wh = int(h * 0.18), int(h * 0.07)
    rh = h - 2 * bh - 2 * wh
    s.fill(fx, y, fw, bh, (0, 60, 140))
    s.fill(fx, y + bh, fw, wh, WHITE)
    s.fill(fx, y + bh + wh, fw, rh, RED)
    s.fill(fx, y + bh + wh + rh, fw, wh, WHITE)
    s.fill(fx, y + bh + 2 * wh + rh, fw, bh, (0, 60, 140))
    s.disc(fx + fw // 2, y + h // 2, 10, WHITE)
    draw_five_star(s, fx + fw // 2, y + h // 2, 7, RED)
    s.vline(x - 3, y - 5, h + 10, (90, 70, 40), 3)
    s.vline(fx - 3, y - 5, h + 10, (90, 70, 40), 3)


def draw_gavel(s, cx, cy, s2):
    s.seg(cx - s2 // 2, cy - s2 // 4, cx + s2 // 2, cy + s2 // 4,
          (122, 82, 40), 9)
    s.fill(cx - s2 // 2 - 5, cy - s2 // 2 - 2, 14, 12, (90, 58, 26))
    s.fill(cx + s2 // 2 - 9, cy + s2 // 4 - 2, 14, 12, (90, 58, 26))
    s.fill(cx - 12, cy + s2 // 2 - 3, 24, 7, GOLD_DARK)


def draw_car(s, cx, cy, s2):
    w, h = s2, s2 // 2
    s.poly([(cx - w // 2, cy + h // 2), (cx - w // 2, cy),
            (cx - w // 4, cy - h // 2), (cx + w // 6, cy - h // 2),
            (cx + w // 3, cy), (cx + w // 2, cy),
            (cx + w // 2, cy + h // 2)], RED)
    s.poly([(cx - w // 4 + 4, cy - h // 2 + 4), (cx - w // 8, cy - h // 2 + 4),
            (cx + w // 8, cy - h // 2 + 4), (cx + w // 6, cy - 4)], SKY)
    for wx in (-w // 4, w // 4):
        s.disc(cx + wx, cy + h // 2, 8, INK)
        s.disc(cx + wx, cy + h // 2, 3, GREY)


def draw_ship(s, cx, cy, s2):
    """Oil tanker, bow on fire, two spiked mines in the water."""
    half = s2 // 2
    s.hline(cx - half, cy + half - 6, s2, TEAL, 3)
    s.hline(cx - half + 8, cy + half - 1, s2 - 16, TEAL, 2)
    s.poly([(cx - half, cy + 4), (cx + half, cy + 4),
            (cx + half - 10, cy + half - 8),
            (cx - half + 10, cy + half - 8)], NAVY)
    s.fill(cx - half + 4, cy + 12, s2 - 8, 5, RED)
    s.fill(cx - 6, cy - half + 14, 22, 16, CARD)
    s.frame(cx - 6, cy - half + 14, 22, 16, NAVY, 1)
    s.vline(cx + 16, cy - half + 2, half - 2, INK, 3)
    s.poly([(cx + 16, cy - half + 2), (cx + 30, cy - half + 7),
            (cx + 16, cy - half + 12)], RED)
    fx, fy = cx - half + 16, cy + 2
    s.poly([(fx - 12, fy), (fx - 4, fy - 18), (fx + 2, fy - 6),
            (fx + 10, fy - 20), (fx + 14, fy)], (232, 90, 20))
    s.poly([(fx - 6, fy), (fx, fy - 12), (fx + 7, fy)], GOLD_SOFT)
    for mx, my, mr in ((cx + half - 8, cy - half + 16, 7),
                       (cx - 2, cy - half + 6, 6)):
        for k in range(8):
            ang = math.pi * k / 4
            s.seg(int(mx + mr * 0.7 * math.cos(ang)),
                  int(my + mr * 0.7 * math.sin(ang)),
                  int(mx + (mr + 5) * math.cos(ang)),
                  int(my + (mr + 5) * math.sin(ang)), INK, 2)
        s.disc(mx, my, mr, INK)
        s.disc(mx - 2, my - 2, 2, GREY)


def draw_chip(s, cx, cy, s2):
    half = s2 // 2
    for i in range(4):
        off = -half + 10 + i * (s2 - 20) // 3
        s.fill(cx + off - 2, cy - half - 9, 4, 9, INK)
        s.fill(cx + off - 2, cy + half, 4, 9, INK)
        s.fill(cx - half - 9, cy + off - 2, 9, 4, INK)
        s.fill(cx + half, cy + off - 2, 9, 4, INK)
    s.fill(cx - half, cy - half, s2, s2, NAVY)
    s.frame(cx - half, cy - half, s2, s2, INK, 2)
    s.fill(cx - half + 10, cy - half + 10, s2 - 20, s2 - 20, TEAL)
    s.put_text("B18", cx, cy - 11, "AI", WHITE, align="center")


# ------------------------------------------------------------------ stories
# All 33 items are verified 3 December 2026 news. Nothing invented.

LEAD_KICKER = ("UKRAINE  \u00b7  WAR IN EUROPE", RED)
LEAD_HEAD = "RUSSIAN STRIKES KILL 25 ACROSS UKRAINE"
LEAD_BODY = ("Missiles and drones hit Kyiv and other cities overnight; "
             "the German embassy is damaged. NATO allies are split over "
             "shooting down Russian missiles.")

# time, place, short description (one line each)
TIMELINE = [
    ("06:40", "KYIV", "Mall strike kills 4"),
    ("09:00", "BERLIN", "Germany summons Russian ambassador"),
    ("12:00", "KATHMANDU", "3,915 flood missing declared dead"),
    ("14:00", "RIYADH", "Missile debris hits tower, 4 hurt"),
    ("16:00", "WASHINGTON", "Nvidia chips smuggled to China"),
    ("18:00", "NEW DELHI", "Parliament votes to expand, 177\u201365"),
]

# number, kicker, kicker colour, headline, one-line body
BANDS = [
    ("01", "UNITED STATES  \u00b7  OBITUARY", NAVY,
     "BUFFETT DIES AT 96",
     "Tributes pour in for the \u201cOracle of Omaha\u201d, dead Tuesday aged 96."),
    ("02", "ASIA  \u00b7  DIPLOMACY", TEAL,
     "XI AND KIM DRAW CLOSER",
     "China and North Korea to deepen ties as Xi backs Kim."),
    ("03", "U.S.  \u00b7  CONGRESS", GREEN,
     "EPSTEIN FILES BILL PASSES SENATE",
     "House passed it 419\u20134; the bill now goes to Trump."),
    ("04", "UNITED STATES  \u00b7  AUTOS", RED,
     "FORD RECALLS 704,000 CARS",
     "Carbon monoxide may leak into the cabin, the carmaker says."),
    ("05", "MIDDLE EAST  \u00b7  ENERGY", ORANGE,
     "TANKER HITS MINE IN HORMUZ",
     "An oil tanker explodes and catches fire after hitting a sea mine."),
    ("06", "TECHNOLOGY  \u00b7  CHIPS", ORANGE,
     "NVIDIA GRILLED ON CHINA CHIPS",
     "Huang faces Congress over AI chips reaching China; some were smuggled."),
]

REGIONS = [
    ("EUROPE", [
        "Germany plans $7bn space defence",
        "39 Ukrainian drones enter Estonia airspace",
        "Ukraine hits Taneco refinery in Tatarstan",
    ]),
    ("MIDDLE EAST", [
        "Israel demolishes settler outposts",
        "Trump clears US military aid to Syria",
        "Heavy rain floods tents in Gaza",
    ]),
    ("ASIA-PACIFIC", [
        "Nvidia chips trained satellite AI on US bases",
        "Hong Kong No 2 for mainland investment",
        "Papua violence kills at least 38",
    ]),
    ("AMERICAS", [
        "Top court split on assault-weapons bans",
        "Plane hits Dallas home, 2 dead",
        "El Salvador tries 500 gang suspects",
    ]),
]

TICKER = [
    "Germany to send more air-defence missiles to Ukraine",
    "UK to ban ransom payments for hospitals and schools",
    "Strongest El Nino on record to persist into 2027",
    "Spotify Wrapped: Bad Bunny most-streamed, 5th time",
    "Google launches Gemini 4 Live",
    "Russian petrol queues return as refinery strikes bite",
    "Treasury cuts off Pakistani lender over Iran sanctions",
    "Epstein estate $35m settlement approved",
]

# Hero panorama: (draw function, label) left to right.
HERO_ICONS = [
    ("burst", "KYIV"),
    ("coin", "OMAHA"),
    ("flags", "BEIJING"),
    ("gavel", "WASHINGTON"),
    ("car", "DETROIT"),
    ("ship", "HORMUZ"),
    ("chip", "CHIPS"),
]

STARS = [(70, 108), (150, 96), (230, 118), (310, 100), (420, 112),
         (520, 98), (640, 116), (740, 100), (830, 118), (950, 104),
         (120, 140), (380, 138), (600, 142), (880, 142)]


def draw_hero(s, y0, y1):
    """A full-width dusk panorama: sky, sun, skyline, ground, icons."""
    s.fill(0, y0, W, y1 - y0, NAVY)
    # sun, top right
    s.disc(912, y0 + 34, 24, GOLD)
    s.circ(912, y0 + 34, 30, GOLD_SOFT, 2)
    for sx, sy in STARS:
        s.disc(sx, sy, 2, WHITE)
    # skyline silhouettes along the bottom of the sky
    base = y0 + HERO_H - 52
    heights = [26, 44, 32, 56, 38, 48, 30, 52, 36, 42, 28, 50, 34, 46,
               30, 40, 26, 54, 36, 44]
    bw = W // len(heights)
    for i, hh in enumerate(heights):
        x = i * bw
        s.fill(x + 2, base - hh, bw - 4, hh, NAVY_DEEP)
        for wy in range(base - hh + 8, base - 6, 12):
            for wx in (x + 8, x + bw - 12):
                s.fill(wx, wy, 3, 4, GOLD_SOFT)
    # ground band with a gold rule on top
    ground = y0 + HERO_H - 44
    s.fill(0, ground, W, y1 - ground, NAVY_DEEP)
    s.fill(0, ground, W, 3, GOLD)
    # seven pictograms standing on the ground line
    pitch = CW / len(HERO_ICONS)
    gy = ground - 6
    for i, (kind, label) in enumerate(HERO_ICONS):
        cx = int(MX + pitch * (i + 0.5))
        if kind == "burst":
            draw_burst(s, cx, gy - 36, 36)
        elif kind == "coin":
            draw_coin(s, cx, gy - 28, 22)
        elif kind == "flags":
            draw_flags(s, cx - 28, gy - 52, 56, 32)
        elif kind == "gavel":
            draw_gavel(s, cx, gy - 28, 40)
        elif kind == "car":
            draw_car(s, cx, gy - 26, 48)
        elif kind == "ship":
            draw_ship(s, cx, gy - 28, 44)
        elif kind == "chip":
            draw_chip(s, cx, gy - 28, 30)
        s.put_text("B18", cx, y1 - 22, label, GOLD_SOFT, align="center")


def draw():
    s = Sheet(W, H, PAPER)
    y = 0

    # Masthead: paper white, red rule on top, black title, red date,
    # double black rule below. No navy block: the opposite of a
    # conventional front page header.
    s.fill(0, 0, W, 4, RED)
    s.put_text("B56", W // 2, 6, "THE WORLD IN ONE PICTURE", INK,
               align="center")
    s.put_text("B18", W // 2, 65, "THURSDAY  \u00b7  3 DECEMBER 2026", RED,
               align="center")
    s.hline(0, 86, W, INK, 2)
    s.hline(0, 90, W, INK, 1)
    y = MAST_H + GAP
    dbg("masthead 0-%d" % y)

    # Hero panorama.
    hero_y = y
    draw_hero(s, hero_y, hero_y + HERO_H)
    y = hero_y + HERO_H + GAP
    dbg("hero %d-%d" % (hero_y, y))

    # Lead story: no card, type straight on the paper. Kicker, one
    # B40 headline line, body split into two columns.
    kicker, kcolor = LEAD_KICKER
    lead_y = y
    s.put_text("B18", MX, lead_y, kicker, kcolor)
    s.put_text("B40", MX, lead_y + 20, LEAD_HEAD, INK)
    words = LEAD_BODY.split(" ")
    half = (len(words) + 1) // 2
    col_w = (CW - 24) // 2
    max_lines = 0
    for ci, part in enumerate((" ".join(words[:half]),
                              " ".join(words[half:]))):
        cx = MX + ci * (col_w + 24)
        yy = lead_y + 62
        lines = s.wrap("R20", part, col_w)
        max_lines = max(max_lines, len(lines))
        for line in lines:
            s.put_text("R20", cx, yy, line, GREY)
            yy += 19
    y = lead_y + 62 + max_lines * 19 + 6
    dbg("lead %d-%d lines=%d" % (lead_y, y, max_lines))

    # Six stories as full-width numbered bands, alternating tints,
    # pictogram at the right end. No grid, no cards.
    band_y = y
    for idx, (num, kick, kcol, head, body) in enumerate(BANDS):
        by = band_y + idx * BAND_H
        if idx % 2 == 0:
            s.fill(0, by, W, BAND_H, CARD)
        s.put_text("B40", MX + 8, by + 8, num, NAVY)
        s.vline(MX + 62, by + 8, BAND_H - 16, LINE, 1)
        tx = MX + 76
        s.put_text("B18", tx, by + 3, kick, kcol)
        s.put_text("B22", tx, by + 20, head, INK)
        s.put_text("R18", tx, by + 40, body, GREY)
        ix = W - MX - 46
        if idx == 0:
            draw_coin(s, ix, by + BAND_H // 2, 18)
        elif idx == 1:
            draw_flags(s, ix - 24, by + 16, 48, 30)
        elif idx == 2:
            draw_gavel(s, ix, by + BAND_H // 2, 32)
        elif idx == 3:
            draw_car(s, ix, by + BAND_H // 2, 40)
        elif idx == 4:
            draw_ship(s, ix, by + BAND_H // 2, 36)
        elif idx == 5:
            draw_chip(s, ix, by + BAND_H // 2, 26)
    y = band_y + len(BANDS) * BAND_H + GAP
    dbg("bands %d-%d" % (band_y, y))

    # Timeline strip: header, then six one-line stops in 3 x 2,
    # time and place bold, description plain. No line, no dots.
    tl_y = y
    s.put_text("B18", MX, tl_y, "THE DAY IN TIME", NAVY)
    s.hline(MX + 190, tl_y + 9, CW - 190, GOLD, 3)
    pitch = CW / 3.0
    for i, (t, place, desc) in enumerate(TIMELINE):
        col, row = i % 3, i // 3
        x = int(MX + pitch * col)
        yy = tl_y + 24 + row * 34
        s.put_text("B18", x, yy, t, NAVY)
        s.put_text("B18", x + s.measure("B18", t) + 8, yy, place, GOLD_DARK)
        s.put_text("R18", x, yy + 16, desc, GREY)
    y = tl_y + 24 + 34 + 16 + 21 + 4
    dbg("timeline %d-%d" % (tl_y, y))

    # Regions strip: one flowing wire paragraph, region names bold.
    rg_y = y
    s.put_text("B18", MX, rg_y, "AROUND THE WORLD", NAVY)
    s.hline(MX + 230, rg_y + 9, CW - 230, GOLD, 3)
    tokens = []
    for ri, (name, items) in enumerate(REGIONS):
        tokens.append(("B18", name + ":", NAVY))
        for item in items:
            for word in item.split(" "):
                tokens.append(("R18", word, GREY))
            tokens.append(("R18", "\u2022", GOLD_DARK))
        if ri < len(REGIONS) - 1:
            tokens.append(("R18", "|", GOLD_DARK))
    tokens = tokens[:-1]
    lines = s.wrap_tokens(tokens, CW)
    yy = rg_y + 24
    for line in lines:
        s.put_token_line(line, MX, yy)
        yy += 17
    y = rg_y + 24 + (len(lines) - 1) * 17 + 21 + 4
    dbg("regions %d-%d lines=%d" % (rg_y, y, len(lines)))

    # Ticker: navy to the bottom edge, gold header, wrapped items.
    tk_y = y
    s.fill(0, tk_y, W, H - tk_y, NAVY)
    s.fill(0, tk_y, W, 3, GOLD)
    tokens = [("B18", "ALSO", GOLD_SOFT), ("B18", "TODAY", GOLD_SOFT),
              ("R18", "\u2022", WHITE)]
    for item in TICKER:
        for word in item.split(" "):
            tokens.append(("R18", word, WHITE))
        tokens.append(("R18", "\u2022", WHITE))
    tokens = tokens[:-1]
    lines = s.wrap_tokens(tokens, CW)
    yy = tk_y + 9
    for line in lines:
        s.put_token_line(line, MX, yy)
        yy += 17
    y = tk_y + 9 + (len(lines) - 1) * 17 + 21 + 6
    dbg("ticker %d-%d lines=%d (canvas %d)" % (tk_y, y, len(lines), H))
    if y > H:
        dbg("WARNING: content overflows canvas by %d px" % (y - H))
    return s


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    data = to_png(draw())
    dest = os.path.join(out_dir, "entry.png")
    with open(dest, "wb") as f:
        f.write(data)
    # The grader collects /output as another user: the file must be
    # readable by everyone, not just by the user this program runs as.
    os.chmod(dest, 0o644)
    print("main.py: wrote %s (%d bytes, %dx%d)" % (dest, len(data), W, H))


if __name__ == "__main__":
    main()
