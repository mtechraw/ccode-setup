"""Boot animation: a "aicode" chip (by Mukesh) in the centre, circuit rays around it, data flowing in and out.

Usage: python3 make-ai-chip-flow.py ../fonts/FiraCodeNerdFont-Bold.ttf ai-chip-flow.gif
"""
import math
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
FRAMES = 40
FRAME_MS = 60
CX, CY = W // 2, H // 2
CHIP = 180  # chip body side
PINS = 7  # pins per side

BG = (4, 5, 10)
TRACE = (38, 40, 70)
VIOLET = (124, 92, 255)
CYAN = (84, 214, 255)
AMBER = (229, 169, 62)
WHITE = (240, 240, 250)

rng = random.Random(7)


def lerp(a, b, t):
    return a + (b - a) * t


def build_paths():
    """Each path starts at a chip pin and runs outward in PCB style: straight, one 45° bend, straight."""
    paths = []
    half = CHIP // 2
    for side in range(4):
        for i in range(PINS):
            off = (i - (PINS - 1) / 2) * (CHIP / PINS)
            spread = off / half  # -1..1, fans traces outward
            a = rng.randint(24, 70)
            b = abs(spread) * rng.randint(60, 160)
            reach = rng.choice([1.0, 1.0, 1.0, 0.55, 0.75])  # some stop at a via before the edge
            s = 1 if spread >= 0 else -1
            if side == 0:  # top
                p0 = (CX + off, CY - half - 14)
                pts = [p0, (p0[0], p0[1] - a), (p0[0] + s * b, p0[1] - a - b), (p0[0] + s * b, lerp(p0[1] - a - b, -10, reach))]
            elif side == 1:  # bottom
                p0 = (CX + off, CY + half + 14)
                pts = [p0, (p0[0], p0[1] + a), (p0[0] + s * b, p0[1] + a + b), (p0[0] + s * b, lerp(p0[1] + a + b, H + 10, reach))]
            elif side == 2:  # left
                p0 = (CX - half - 14, CY + off)
                pts = [p0, (p0[0] - a, p0[1]), (p0[0] - a - b, p0[1] + s * b), (lerp(p0[0] - a - b, -10, reach), p0[1] + s * b)]
            else:  # right
                p0 = (CX + half + 14, CY + off)
                pts = [p0, (p0[0] + a, p0[1]), (p0[0] + a + b, p0[1] + s * b), (lerp(p0[0] + a + b, W + 10, reach), p0[1] + s * b)]
            paths.append({"pts": pts, "via": reach < 1.0})
    return paths


def path_length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def point_at(pts, d):
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if d <= seg or i == len(pts) - 2:
            t = 0 if seg == 0 else min(1, d / seg)
            return (lerp(pts[i][0], pts[i + 1][0], t), lerp(pts[i][1], pts[i + 1][1], t))
        d -= seg
    return pts[-1]


PATHS = build_paths()
for p in PATHS:
    p["len"] = path_length(p["pts"])
    # Whole laps per loop so the GIF repeats seamlessly; inbound packets run the path backwards.
    p["packets"] = [
        {"phase": rng.random(), "laps": rng.choice([1, 1, 2]), "inbound": rng.random() < 0.5}
        for _ in range(rng.choice([1, 1, 2]))
    ]


def static_layer(font):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # faint dot grid
    for x in range(0, W, 32):
        for y in range(0, H, 32):
            d.point((x, y), fill=(18, 19, 32))
    for p in PATHS:
        d.line(p["pts"], fill=TRACE, width=2, joint="curve")
        x, y = p["pts"][0]
        d.rectangle((x - 3, y - 3, x + 3, y + 3), fill=(70, 72, 110))
        if p["via"]:
            x, y = p["pts"][-1]
            d.ellipse((x - 5, y - 5, x + 5, y + 5), outline=(70, 72, 110), width=2)
    return img


def draw_chip(d, fonts, pulse):
    title_font, byline_font = fonts
    half = CHIP // 2
    # pins
    for side in range(4):
        for i in range(PINS):
            off = (i - (PINS - 1) / 2) * (CHIP / PINS)
            if side == 0:
                box = (CX + off - 4, CY - half - 14, CX + off + 4, CY - half)
            elif side == 1:
                box = (CX + off - 4, CY + half, CX + off + 4, CY + half + 14)
            elif side == 2:
                box = (CX - half - 14, CY + off - 4, CX - half, CY + off + 4)
            else:
                box = (CX + half, CY + off - 4, CX + half + 14, CY + off + 4)
            d.rectangle(box, fill=(150, 152, 175))
    # body
    edge = tuple(int(lerp(c * 0.6, c, pulse)) for c in VIOLET)
    d.rounded_rectangle((CX - half, CY - half, CX + half, CY + half), radius=18, fill=(16, 14, 34), outline=edge, width=4)
    d.rounded_rectangle((CX - half + 16, CY - half + 16, CX + half - 16, CY + half - 16), radius=10, outline=(60, 50, 120), width=2)
    # label
    text_color = tuple(int(lerp(c * 0.75, c, pulse)) for c in WHITE)
    d.text((CX, CY - 8), "aicode", font=title_font, fill=text_color, anchor="mm")
    d.text((CX, CY + 30), "by Mukesh", font=byline_font, fill=(150, 140, 210), anchor="mm")


def frame(t, base, font):
    """t in [0, 1): one loop."""
    pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    sharp = base.copy()
    s = ImageDraw.Draw(sharp)

    for p in PATHS:
        for k in p["packets"]:
            u = (k["phase"] + t * k["laps"]) % 1.0
            if k["inbound"]:
                u = 1.0 - u
            color = AMBER if k["inbound"] else CYAN
            # fade in/out near the ends so packets don't pop
            fade = min(1.0, u / 0.08, (1 - u) / 0.08)
            col = tuple(int(c * fade) for c in color)
            head = u * p["len"]
            trail_dir = 1 if k["inbound"] else -1  # trail points back where it came from
            for j in range(6):
                dist = head + trail_dir * j * 7
                if 0 <= dist <= p["len"]:
                    x, y = point_at(p["pts"], dist)
                    r = 4 - j * 0.5
                    c = tuple(int(v * (1 - j / 6)) for v in col)
                    s.ellipse((x - r, y - r, x + r, y + r), fill=c)
            x, y = point_at(p["pts"], head)
            g.ellipse((x - 9, y - 9, x + 9, y + 9), fill=col)

    # chip halo
    half = CHIP // 2 + 30
    halo = tuple(int(c * lerp(0.35, 0.8, pulse)) for c in VIOLET)
    g.rounded_rectangle((CX - half, CY - half, CX + half, CY + half), radius=40, fill=halo)

    glow = glow.filter(ImageFilter.GaussianBlur(14))
    out = ImageChops.add(sharp, glow)
    draw_chip(ImageDraw.Draw(out), font, pulse)
    return out


if __name__ == "__main__":


    font_path, out_path = sys.argv[1], sys.argv[2]
    font = (ImageFont.truetype(font_path, 36), ImageFont.truetype(font_path, 16))
    base = static_layer(font)
    frames = [frame(i / FRAMES, base, font) for i in range(FRAMES)]
    # One shared palette so colours don't shimmer between frames.
    palette = frames[FRAMES // 4].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    paletted = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    paletted[0].save(out_path, save_all=True, append_images=paletted[1:], duration=FRAME_MS, loop=0, optimize=True, disposal=1)
    frames[FRAMES // 4].save(out_path.rsplit(".", 1)[0] + "-preview.png")
    print(out_path)
