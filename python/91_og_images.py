"""
91 · Link preview images (1200 x 630) for the two site pages: report/site/puzzle/og_en.png and og_tr.png.

The picture repeats the first screen of the report: the headline and the star ladder of review topics.
Numbers come from the built report (window.DATA), so run 90_build_report.py first.
Fonts: Bricolage Grotesque (SIL Open Font License, report/fonts/OFL.txt), the display font of duruunalan.com.
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

html = open("report/index.html", encoding="utf-8").read()
DATA = json.JSONDecoder().raw_decode(html[html.index("window.DATA = ") + len("window.DATA = "):])[0]
stars = {s["topic"]: s for s in DATA["reviews"]["stars"]}

W, H, PAD = 1200, 630, 72
BG, CARD, INK, INK2, PINK, TRACK = "#2a1320", "#3a2230", "#f6e9ee", "#cdb7c1", "#f2558c", "#5c4050"
FONT = {k: f"report/fonts/Bricolage-{k}.ttf" for k in ("Regular", "SemiBold", "ExtraBold")}
font = lambda w, size: ImageFont.truetype(FONT[w], size)

COPY = {
    "en": {"kicker": "A data study of mobile puzzle games",
           "headline": "Players forgive a hard level. They punish pressure to pay.",
           "card": "Expected stars by review topic",
           "foot": "Python, SQL and R"},
    "tr": {"kicker": "Mobil bulmaca oyunları üzerine bir veri çalışması",
           "headline": "Oyuncu zor seviyeyi affediyor, ödeme baskısını affetmiyor.",
           "card": "Konuya göre beklenen yıldız",
           "foot": "Python, SQL ve R"},
}
TOPICS = ["t3", "t1", "t4", "t6"]  # relaxing, hard levels, pay to progress, not the game from the ads


def wrap(draw, text, f, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=f) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + [cur]


def star(draw, cx, cy, r, fill):
    pts = [(cx + (r if i % 2 == 0 else r * 0.45) * math.sin(i * math.pi / 5),
            cy - (r if i % 2 == 0 else r * 0.45) * math.cos(i * math.pi / 5)) for i in range(10)]
    draw.polygon(pts, fill=fill)


def number(x, lang):
    s = f"{x:.1f}"
    return s.replace(".", ",") if lang == "tr" else s


def make(lang):
    c = COPY[lang]
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # left: kicker, headline, signature
    left_w = 590
    y = PAD
    for line in wrap(d, c["kicker"], font("Regular", 26), left_w):
        d.text((PAD, y), line, font=font("Regular", 26), fill=INK2)
        y += 34
    y += 18
    size = 64
    while True:  # the largest headline that fits in four lines
        lines = wrap(d, c["headline"], font("ExtraBold", size), left_w)
        if len(lines) <= 4 or size <= 44:
            break
        size -= 2
    for line in lines:
        d.text((PAD, y), line, font=font("ExtraBold", size), fill=INK)
        y += int(size * 1.06)
    d.text((PAD, H - PAD - 62), "Duru Ünalan", font=font("SemiBold", 30), fill=INK)
    d.text((PAD, H - PAD - 24), f"duruunalan.com/puzzle  ·  {c['foot']}", font=font("Regular", 22), fill=PINK)

    # right: the star ladder
    x0, y0, x1, y1 = 712, PAD, W - PAD, H - PAD
    d.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=CARD)
    cx0, cx1 = x0 + 34, x1 - 34
    y = y0 + 30
    for line in wrap(d, c["card"], font("Regular", 22), cx1 - cx0):
        d.text((cx0, y), line, font=font("Regular", 22), fill=INK2)
        y += 30
    y += 16
    row = (y1 - 64 - y) / len(TOPICS)
    lab, val = font("SemiBold", 22), font("ExtraBold", 24)
    tx0, tx1 = cx0 + 8, cx1 - 96
    pos = lambda v: tx0 + (v - 1) / 4 * (tx1 - tx0)
    for i, t in enumerate(TOPICS):
        s = stars[t]
        ry = y + i * row
        d.text((cx0, ry), s[lang], font=lab, fill=INK)
        ty = ry + 48
        d.line((tx0, ty, tx1, ty), fill=TRACK, width=4)
        px = pos(s["est"])
        d.ellipse((px - 11, ty - 11, px + 11, ty + 11), fill=PINK, outline=CARD, width=3)
        v = number(s["est"], lang)
        vw = d.textlength(v, font=val)
        d.text((cx1 - vw - 26, ty - 16), v, font=val, fill=INK)
        star(d, cx1 - 10, ty - 1, 10, PINK)
    ay = y1 - 44
    for v in (1, 2, 3, 4, 5):
        tx = pos(v)
        txt = number(v, lang).split(",")[0].split(".")[0]
        tw = d.textlength(txt, font=font("Regular", 18))
        d.text((tx - tw / 2 - 7, ay), txt, font=font("Regular", 18), fill=INK2)
        star(d, tx + tw / 2 + 4, ay + 11, 6, INK2)

    out = f"report/site/puzzle/og_{lang}.png"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, optimize=True)
    print(f"{out} written ({os.path.getsize(out) / 1024:.0f} KB)")


for lang in ("en", "tr"):
    make(lang)
