#!/usr/bin/env python3
"""SPAppstore - draws the app's logo and icons (needs Pillow).

  python tools/make-icons.py      -> assets/*.png (the unit's menu) and qml/logo.png (the app's own banner),
                                     qml/icon-*.png (on the buttons); assets/beta: the same for betas

A beer mug with an SUV coming out of the foam: drawn here from plain shapes, so it is nobody else's logo, and
simple, because the menu shows it about 57 pixels wide.

In the menu's icons the disc is two thirds of the canvas wide: the unit scales the whole canvas, and the
packages made for it leave about that much room around the picture."""
import os
import math
from PIL import Image, ImageDraw, ImageFont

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
    gear, d = canvas()                                     # eight teeth around a ring
    for i in range(8):
        a = math.pi * i / 4
        x, y, sx, sy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
        d.polygon([pt(12 + x * r + sx * w, 12 + y * r + sy * w) for r, w in ((6, 2.3), (10, 1.5), (10, -1.5), (6, -2.3))], fill=255)
    d.ellipse([pt(4.6, 4.6), pt(19.4, 19.4)], fill=255)
    d.ellipse([pt(8.6, 8.6), pt(15.4, 15.4)], fill=0)
    inks = {"check": (6, 46, 111, 0), "settings": (196, 199, 197, 0), "branch": (196, 199, 197, 0), "down": (196, 199, 197, 0)}         # onPrimary and text2 of qml/Material.js; the others are white
    branch, d = canvas()                                   # a line with three dots, one of them beside it
    d.line([pt(7, 6), pt(7, 18)], fill=255, width=round(2 * k))
    d.line([pt(17, 8), pt(17, 10), pt(15, 12.6), pt(7, 13.6)], fill=255, width=round(2 * k), joint="curve")
    for x, y in ((7, 5.4), (7, 18.6), (17, 6.8)):
        d.ellipse([pt(x - 3, y - 3), pt(x + 3, y + 3)], fill=255)
        d.ellipse([pt(x - 1.2, y - 1.2), pt(x + 1.2, y + 1.2)], fill=0)
    down, d = canvas()
    d.polygon([pt(6.5, 9.5), pt(17.5, 9.5), pt(12, 15.4)], fill=255)
    for name, pic in (("branch", branch), ("down", down), ("settings", gear), ("check", check), ("search", search), ("clear", clear), ("refresh", refresh), ("edit", edit), ("remove", remove)):
        out = Image.new("RGBA", (96, 96), inks.get(name, (255, 255, 255, 0)))
        out.putalpha(pic.resize((96, 96), Image.LANCZOS))
        out.save(os.path.join(APP, "qml", "icon-%s.png" % name), optimize=True)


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
