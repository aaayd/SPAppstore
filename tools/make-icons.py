#!/usr/bin/env python3
"""SPAppstore - draws the app's logo and icons (needs Pillow).

  python tools/make-icons.py      -> assets/*.png (the unit's menu) and qml/logo.png (the app's own banner),
                                     qml/icon-*.png (on the buttons); assets/beta: the same for betas

A beer mug with an SUV coming out of the foam: drawn here from plain shapes, so it is nobody else's logo, and
simple, because the menu shows it about 57 pixels wide.

In the menu's icons the disc is two thirds of the canvas wide: the unit scales the whole canvas, and the
packages made for it leave about that much room around the picture."""
import os
import re
import math
from PIL import Image, ImageColor, ImageDraw, ImageFont

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARE = 0.68                 # disc width as a part of the canvas
S = 8                        # the logo is drawn on 256 x 256 units, this many pixels each
INK, SAND, BEER, SHINE, WHITE = "#15181f", "#e9d6b2", "#f9a826", "#fdd07f", "#ffffff"
VIOLET, BAND = "#a78bfa", "#5b21b6"          # a beta: the disc, and the band that says so
CAR, GLASS, LIGHT = "#1a73cc", "#cfe6fa", "#fff3c4"
LINE = 5                     # half the width of an outline


def logo():
    pic = Image.new("RGBA", (256 * S, 256 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(pic)

    def box(x0, y0, x1, y1, r, color, grow=0):
        d.rounded_rectangle([(x0 - grow) * S, (y0 - grow) * S, (x1 + grow) * S, (y1 + grow) * S], (r + grow) * S, fill=color)

    def dot(x, y, r, color, grow=0):
        d.ellipse([(x - r - grow) * S, (y - r - grow) * S, (x + r + grow) * S, (y + r + grow) * S], fill=color)

    def shape(points, color, grow=0):
        p = [(x * S, y * S) for x, y in points]
        d.polygon(p, fill=color)
        if grow:
            d.line(p + p[:2], fill=color, width=2 * grow * S, joint="curve")

    # the car, from the front; its lower half is in the beer
    cabin = [(80, 58), (92, 20), (142, 20), (154, 58)]
    for grow, color in ((LINE, INK), (0, CAR)):
        box(48, 48, 62, 60, 5, color, grow)                      # mirrors
        box(172, 48, 186, 60, 5, color, grow)
        shape(cabin, color, grow + 3)
        box(60, 56, 174, 130, 14, color, grow)
    shape([(87, 53), (97, 26), (137, 26), (147, 53)], GLASS)
    for x in (78, 156):
        dot(x, 78, 9, LIGHT)
    box(96, 71, 138, 85, 4, INK)

    # the mug
    box(160, 138, 214, 212, 22, INK, LINE)
    box(160, 138, 214, 212, 22, WHITE)
    box(168, 158, 194, 192, 8, INK, LINE - 1)
    box(168, 158, 194, 192, 8, SAND)
    box(56, 112, 178, 238, 12, INK, LINE)
    box(56, 112, 178, 238, 12, WHITE)
    box(67, 112, 167, 227, 6, BEER)
    box(80, 146, 91, 212, 5, SHINE)

    # the foam, over both
    foam = [(58, 116, 17), (84, 110, 17), (117, 113, 19), (150, 110, 17), (176, 116, 17)]
    for grow, color in ((LINE, INK), (0, WHITE)):
        for x, y, r in foam:
            dot(x, y, r, color, grow)
        box(58, 112, 176, 133, 8, color, grow)
        box(132, 120, 152, 160, 10, color, grow)                 # a drip
    return pic


PALE = ("apps", "check", "info", "install", "language", "more", "repos", "settings", "tick", "versions", "view-list", "view-names", "view-pictures")      # as in qml/Material.js


def button_icons():
    """white pictures for buttons, 96 pixels, drawn on 24 x 24 units"""
    k = 32

    def canvas():
        pic = Image.new("L", (24 * k, 24 * k), 0)
        return pic, ImageDraw.Draw(pic)

    def pt(x, y):
        return (x * k, y * k)

    refresh, d = canvas()                                  # most of a ring, and an arrow head at its end
    d.ellipse([pt(4, 4), pt(20, 20)], fill=255)
    d.ellipse([pt(6.2, 6.2), pt(17.8, 17.8)], fill=0)
    d.polygon([pt(12, 12), pt(24, 12), pt(24, 4), pt(12 + 12 * math.cos(math.radians(48)), 12 - 12 * math.sin(math.radians(48)))], fill=0)
    d.polygon([pt(20.4, 3.4), pt(20.4, 11.2), pt(12.6, 11.2)], fill=255)

    edit, d = canvas()                                     # a pencil
    turn = lambda a, b: pt(4 + (a + b) * 0.7071, 20 - (a - b) * 0.7071)      # a: along it from the tip, b: across
    d.polygon([turn(0, 0), turn(4.4, -2.6), turn(4.4, 2.6)], fill=255)
    d.polygon([turn(5.2, -2.6), turn(16, -2.6), turn(16, 2.6), turn(5.2, 2.6)], fill=255)
    d.polygon([turn(17.2, -2.6), turn(20.4, -2.6), turn(20.4, 2.6), turn(17.2, 2.6)], fill=255)

    remove, d = canvas()                                   # a bin
    d.rounded_rectangle([pt(9, 3), pt(15, 6)], k, fill=255)
    d.rounded_rectangle([pt(4.5, 4.6), pt(19.5, 6.8)], k * 0.6, fill=255)
    d.polygon([pt(6, 8.2), pt(18, 8.2), pt(17.2, 21), pt(6.8, 21)], fill=255)
    for x in (9.1, 11.3, 13.5):
        d.rounded_rectangle([pt(x, 10.4), pt(x + 1.4, 18.8)], k * 0.6, fill=0)

    search, d = canvas()                                   # a magnifying glass
    d.line([pt(14.4, 14.4), pt(20, 20)], fill=255, width=round(2.8 * k))
    d.ellipse([pt(18.6, 18.6), pt(21.4, 21.4)], fill=255)
    d.ellipse([pt(3, 3), pt(17, 17)], fill=255)
    d.ellipse([pt(5.4, 5.4), pt(14.6, 14.6)], fill=0)
    clear, d = canvas()                                    # a cross: empties the search
    for a, b in ((pt(6, 6), pt(18, 18)), (pt(18, 6), pt(6, 18))):
        d.line([a, b], fill=255, width=round(2.4 * k))
    check, d = canvas()                                    # the tick in a box: it lies on the light blue, so it is dark
    d.line([pt(5, 12.6), pt(10, 17.4), pt(19.4, 7.2)], fill=255, width=round(3 * k), joint="curve")
    gear, d = canvas()                                     # a gear: a ring with round teeth, and a smaller ring in it
    def wheel():
        out = []
        for i in range(720):
            a = 2 * math.pi * i / 720
            tooth = max(-1.0, min(1.0, 1.6 * math.cos(8 * a)))            # flat on top and in the gaps, round between
            r = 8.7 + 1.35 * math.sin(tooth * math.pi / 2)
            out.append(pt(12 + r * math.cos(a), 12 + r * math.sin(a)))
        return out
    d.polygon(wheel(), fill=255)
    d.ellipse([pt(5.6, 5.6), pt(18.4, 18.4)], fill=0)
    d.ellipse([pt(8.4, 8.4), pt(15.6, 15.6)], fill=255)
    d.ellipse([pt(10.6, 10.6), pt(13.4, 13.4)], fill=0)
    info, d = canvas()                                     # an i; the button is its ring
    d.ellipse([pt(10.3, 4.2), pt(13.7, 7.6)], fill=255)
    d.line([pt(12, 11.4), pt(12, 18.4)], fill=255, width=round(2.8 * k))
    for y in (11.4, 18.4):
        d.ellipse([pt(10.6, y - 1.4), pt(13.4, y + 1.4)], fill=255)
    language, d = canvas()                                 # a globe: the language of the screen
    def ring(x0, y0, x1, y1, wide=1.9):
        d.ellipse([pt(x0, y0), pt(x1, y1)], outline=255, width=round(wide * k))
    ring(2.9, 2.9, 21.1, 21.1, 2.1)
    ring(8.1, 2.9, 15.9, 21.1)                             # the meridians
    for y in (8.9, 15.1):                                  # two parallels
        d.line([pt(4.4, y), pt(19.6, y)], fill=255, width=round(1.9 * k))
    tick = check                                           # the same, on a filter that is on
    inks = {"go": (142, 145, 143, 0), "here": (10, 56, 24, 0), "tick": (215, 227, 248, 0), "check": (6, 46, 111, 0), "settings": (215, 227, 248, 0), "info": (215, 227, 248, 0), "language": (215, 227, 248, 0), "branch": (196, 199, 197, 0), "down": (196, 199, 197, 0), "back": (227, 227, 227, 0)}         # onTonal, onPrimary text and text2 of qml/Material.js; the others are white
    branch, d = canvas()                                   # a line with three dots, one of them beside it
    d.line([pt(7, 6), pt(7, 18)], fill=255, width=round(2 * k))
    d.line([pt(17, 8), pt(17, 10), pt(15, 12.6), pt(7, 13.6)], fill=255, width=round(2 * k), joint="curve")
    for x, y in ((7, 5.4), (7, 18.6), (17, 6.8)):
        d.ellipse([pt(x - 3, y - 3), pt(x + 3, y + 3)], fill=255)
        d.ellipse([pt(x - 1.2, y - 1.2), pt(x + 1.2, y + 1.2)], fill=0)
    down, d = canvas()
    d.polygon([pt(6.5, 9.5), pt(17.5, 9.5), pt(12, 15.4)], fill=255)
    def stroke(d, *points, wide=2.2):                      # a line with round ends and corners
        d.line([pt(*p) for p in points], fill=255, width=round(wide * k), joint="curve")
        for x, y in points:
            d.ellipse([pt(x - wide / 2, y - wide / 2), pt(x + wide / 2, y + wide / 2)], fill=255)

    back, d = canvas()                                     # an arrow to the left: out of a page
    stroke(d, (4.8, 12), (19.4, 12))
    stroke(d, (11.4, 5.4), (4.8, 12), (11.4, 18.6))
    go, d = canvas()                                       # there is more behind it
    stroke(d, (9, 5.6), (15.4, 12), (9, 18.4), wide=2.8)
    install, d = canvas()                                  # an arrow down into a tray
    stroke(d, (12, 3.6), (12, 14.6))
    stroke(d, (7.2, 10), (12, 14.8), (16.8, 10))
    stroke(d, (4, 15.6), (4, 20), (20, 20), (20, 15.6))
    update, d = canvas()                                   # an arrow up from a line: to the next version
    stroke(d, (12, 4.4), (12, 15.4))
    stroke(d, (7.2, 9), (12, 4.2), (16.8, 9))
    stroke(d, (5.4, 20), (18.6, 20))
    blocked, d = canvas()                                  # not on this unit: a ring with a bar across
    d.ellipse([pt(3.4, 3.4), pt(20.6, 20.6)], fill=255)
    d.ellipse([pt(5.8, 5.8), pt(18.2, 18.2)], fill=0)
    d.line([pt(6.6, 6.6), pt(17.4, 17.4)], fill=255, width=round(2.4 * k))
    waiting, d = canvas()                                  # a clock
    d.ellipse([pt(3.4, 3.4), pt(20.6, 20.6)], fill=255)
    d.ellipse([pt(5.6, 5.6), pt(18.4, 18.4)], fill=0)
    d.line([pt(12, 7.6), pt(12, 12.4), pt(15.4, 14.6)], fill=255, width=round(2 * k), joint="curve")
    versions, d = canvas()                                 # a clock that runs back
    d.ellipse([pt(4, 3.4), pt(21.2, 20.6)], fill=255)
    d.ellipse([pt(6.2, 5.6), pt(19, 18.4)], fill=0)
    d.polygon([pt(12.6, 12), pt(1, 12), pt(1, 19.5), pt(6.5, 19.5)], fill=0)
    d.polygon([pt(1.4, 11), pt(8.8, 11), pt(5.1, 15.4)], fill=255)
    d.line([pt(12.6, 7.6), pt(12.6, 12.4), pt(16, 14.6)], fill=255, width=round(2 * k), joint="curve")
    warning, d = canvas()                                  # a triangle with round corners, and a mark in it
    corners = ((12, 4.6), (20.6, 19.2), (3.4, 19.2))
    d.polygon([pt(*p) for p in corners], fill=255)
    stroke(d, *corners, corners[0], wide=3.2)
    d.line([pt(12, 9.6), pt(12, 14)], fill=0, width=round(2.4 * k))
    for y, r in ((9.6, 1.2), (14, 1.2), (17.6, 1.4)):
        d.ellipse([pt(12 - r, y - r), pt(12 + r, y + r)], fill=0)
    apps, d = canvas()                                     # four tiles
    for x, y in ((3.4, 3.4), (13.4, 3.4), (3.4, 13.4), (13.4, 13.4)):
        d.rounded_rectangle([pt(x, y), pt(x + 7.2, y + 7.2)], 2 * k, fill=255)
    def tile(d, x, y, side, r):
        d.rounded_rectangle([pt(x, y), pt(x + side, y + side)], r * k, fill=255)
    view_list, d = canvas()                                # how the apps are listed: a picture and a line, three times
    for y in (3.6, 9.7, 15.8):
        tile(d, 3, y, 4.6, 1.3)
        stroke(d, (11, y + 2.3), (20, y + 2.3), wide=2.2)
    view_names, d = canvas()                               # tiles with a line under each
    for x in (3.2, 13.6):
        for y in (2.6, 13):
            tile(d, x, y, 6.6, 1.8)
            stroke(d, (x + 1, y + 8.5), (x + 5.6, y + 8.5), wide=1.5)
    view_pictures, d = canvas()                            # nothing but tiles
    for x in (3, 9.7, 16.4):
        for y in (3, 9.7, 16.4):
            tile(d, x, y, 4.6, 1.3)
    repos, d = canvas()                                    # sheets on top of each other
    stroke(d, (3.6, 16), (12, 20.4), (20.4, 16))
    stroke(d, (3.6, 11.8), (12, 16.2), (20.4, 11.8))
    d.polygon([pt(12, 2.8), pt(21, 7.6), pt(12, 12.4), pt(3, 7.6)], fill=255)
    manage, d = canvas()                                   # three sliders
    for y, x in ((5.6, 15.4), (12, 8.2), (18.4, 13.6)):
        stroke(d, (3.8, y), (20.2, y), wide=2)
        d.ellipse([pt(x - 3.9, y - 3.9), pt(x + 3.9, y + 3.9)], fill=0)
        d.ellipse([pt(x - 2.7, y - 2.7), pt(x + 2.7, y + 2.7)], fill=255)
    more, d = canvas()                                     # three dots
    for x in (5.2, 12, 18.8):
        d.ellipse([pt(x - 2.1, 9.9), pt(x + 2.1, 14.1)], fill=255)
    text3 = (142, 145, 143, 0)                             # of qml/Paint.qml, as overGood and overInfoCard are
    inks.update({"install": (211, 227, 253, 0), "update": (10, 56, 24, 0), "versions": (215, 227, 248, 0), "warning": (255, 202, 69, 0), "manage": (196, 199, 197, 0), "more": (215, 227, 248, 0), "apps": (215, 227, 248, 0), "repos": (215, 227, 248, 0)})
    inks.update({"view-" + name: (215, 227, 248, 0) for name in ("list", "names", "pictures")})
    inks.update({name: text3 for name in ("install-off", "update-off", "done", "blocked", "waiting")})
    for name, pic in (("install", install), ("install-off", install), ("update", update), ("update-off", update), ("done", check), ("blocked", blocked),
                      ("waiting", waiting), ("versions", versions), ("branch", branch), ("back", back), ("down", down), ("settings", gear), ("info", info), ("language", language), ("check", check), ("here", check), ("go", go), ("tick", tick), ("search", search), ("clear", clear), ("refresh", refresh), ("edit", edit), ("remove", remove), ("warning", warning), ("manage", manage), ("more", more), ("apps", apps), ("repos", repos), ("view-list", view_list), ("view-names", view_names), ("view-pictures", view_pictures)):
        out = Image.new("RGBA", (96, 96), inks.get(name, (255, 255, 255, 0)))
        out.putalpha(pic.resize((96, 96), Image.LANCZOS))
        out.save(os.path.join(APP, "qml", "icon-%s.png" % name), optimize=True)
        if name in PALE:                                   # beside the colour of a mood light a blue one looks wrong
            alpha = out.getchannel("A")
            out = Image.new("RGBA", (96, 96), (28, 27, 27, 0) if name == "check" else (236, 236, 236, 0))
            out.putalpha(alpha)
            out.save(os.path.join(APP, "qml", "icon-%s-mood.png" % name), optimize=True)


def moods():
    """{the number of a mood light: its accent}, from qml/Material.js"""
    text = open(os.path.join(APP, "qml", "Material.js"), encoding="utf-8").read()
    rows = re.findall(r'^    "(\d)": \[(.*?)\]', text, re.S | re.M)
    return {n: ImageColor.getrgb(re.findall(r'"(#\w+)"', row)[10]) for n, row in rows}


def rings():
    """for ProgressRing.qml: a ring at 64 steps from empty to full, eight in a row, and the arc that runs round; and both in the
    accent of each mood light"""
    k, n = 8, 80

    def arc(size, start, end):
        pic = Image.new("L", (size * k, size * k), 0)
        d, edge, wide = ImageDraw.Draw(pic), size * k / 80, 5 * size * k / 80
        d.arc((edge, edge, size * k - edge, size * k - edge), start - 90, end - 90, fill=255, width=round(wide))
        r = size * k / 2 - edge - wide / 2
        for a in (start, end):
            x, y = size * k / 2 + r * math.sin(math.radians(a)), size * k / 2 - r * math.cos(math.radians(a))
            d.ellipse((x - wide / 2, y - wide / 2, x + wide / 2, y + wide / 2), fill=255)
        return pic.resize((size, size), Image.LANCZOS)

    def save(alpha, name):
        for end, ink in [("", (168, 199, 250))] + [("-" + m, c) for m, c in moods().items()]:       # the first is primary of qml/Paint.qml
            out = Image.new("RGBA", alpha.size, ink + (0,))
            out.putalpha(alpha)
            out.save(os.path.join(APP, "qml", "icon-%s%s.png" % (name, end)), optimize=True)
    sheet = Image.new("L", (8 * n, 8 * n), 0)
    for i in range(1, 64):
        sheet.paste(arc(n, 0, 360 * i / 63), (i % 8 * n, i // 8 * n))
    save(sheet, "ring")
    save(arc(96, 0, 80), "turning")


def disc(size, share, beta=False):
    """the logo on a sand-coloured disc; a beta's is violet, with a band that says BETA"""
    n = 1024
    pic, mask = Image.new("RGB", (n, n), VIOLET if beta else SAND), Image.new("L", (n, n), 0)
    r = n * share / 2
    ImageDraw.Draw(mask).ellipse((n / 2 - r, n / 2 - r, n / 2 + r, n / 2 + r), fill=255)
    art = logo()
    art = art.crop(art.getchannel("A").getbbox())
    h = round(r * 1.56)
    art = art.resize((round(h * art.width / art.height), h), Image.LANCZOS)
    pic.paste(art, (round(n / 2 - art.width / 2 + r * 0.03), round(n / 2 - h / 2)), art)
    if beta:
        d, y = ImageDraw.Draw(pic), n / 2 + r * 0.56
        d.rectangle((0, y - r * 0.23, n, y + r * 0.23), fill=BAND)
        d.text((n / 2, y), "BETA", fill=WHITE, anchor="mm", font=ImageFont.load_default(r * 0.42), stroke_width=round(r * 0.02), stroke_fill=WHITE)
    pic = pic.resize((size, size), Image.LANCZOS)
    pic.putalpha(mask.resize((size, size), Image.LANCZOS))
    return pic


if __name__ == "__main__":
    os.makedirs(os.path.join(APP, "assets", "beta"), exist_ok=True)
    for folder, beta in (("", False), ("beta", True)):
        for name, size in (("app_pane", 84), ("icon", 84), ("mini", 80), ("tile_icon", 176)):
            disc(size, SHARE, beta).save(os.path.join(APP, "assets", folder, name + ".png"), optimize=True)
    disc(240, 1).save(os.path.join(APP, "qml", "logo.png"), optimize=True)
    disc(240, 1, True).save(os.path.join(APP, "assets", "beta", "logo.png"), optimize=True)
    button_icons()
    rings()
