import os, math, subprocess
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 720, 1280, 30
idea = (os.environ.get("IDEA") or "Halo dari Archyierk").strip()
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

words = idea.split()
chunks, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) == 3:
        chunks.append(" ".join(cur)); cur = []
if cur:
    chunks.append(" ".join(cur))
chunks = chunks[:8]

scenes = [("ARCHYIERK", 1.4)] + [(c, 1.6) for c in chunks] + [("Archyierk Studio", 1.4)]
palettes = [((255, 94, 98), (255, 195, 113)), ((72, 52, 212), (104, 109, 224)),
            ((0, 184, 148), (85, 239, 196)), ((232, 67, 147), (253, 121, 168)),
            ((9, 132, 227), (116, 185, 255)), ((225, 112, 85), (253, 203, 110))]

def grad(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img

def wrap(text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if font.getlength(test) <= maxw:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

os.makedirs("frames", exist_ok=True)
n = 0
for si, (text, dur) in enumerate(scenes):
    base = grad(*palettes[si % len(palettes)]).convert("RGBA")
    for size in (110, 96, 84, 72, 60):
        font = ImageFont.truetype(FONT, size)
        lines = wrap(text, font, W - 100)
        if max(font.getlength(l) for l in lines) <= W - 100:
            break
    lh = int(size * 1.25)
    total = lh * len(lines)
    for f in range(int(dur * FPS)):
        t = f / FPS
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        for k in range(4):
            cx = W * (0.2 + 0.2 * k) + math.sin(t * 1.5 + k + si) * 60
            cy = H * (0.25 + 0.15 * k) + math.cos(t * 1.2 + k * 2) * 80
            r = 120 + 40 * k
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 30))
        img = Image.alpha_composite(base, ov)
        e = min(1.0, t / 0.4)
        e = 1 - (1 - e) ** 3
        alpha = e
        if t > dur - 0.2:
            alpha *= max(0.0, (dur - t) / 0.2)
        tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        y0 = H / 2 - total / 2 + (1 - e) * 80
        for line in lines:
            w = td.textlength(line, font=font)
            td.text(((W - w) / 2, y0), line, font=font, fill=(255, 255, 255, int(255 * alpha)))
            y0 += lh
        img = Image.alpha_composite(img, tl).convert("RGB")
        img.save(f"frames/{n:05d}.jpg", quality=90)
        n += 1

subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", "frames/%05d.jpg",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "out.mp4"], check=True)
