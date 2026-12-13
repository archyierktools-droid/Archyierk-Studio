import os, json, math, random, subprocess, urllib.request
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 720, 1280, 24
IDEA = (os.environ.get("IDEA") or "rumah kosong di ujung gang").strip()
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FLOOR = 940

CAST = {
    "Rani": dict(shirt=(236, 102, 160), hair=(60, 40, 35), skin=(240, 200, 170), voice="id-ID-GadisNeural", pitch="+0Hz", girl=True),
    "Doni": dict(shirt=(60, 190, 130), hair=(30, 25, 25), skin=(225, 180, 145), voice="id-ID-ArdiNeural", pitch="+0Hz", girl=False),
    "Mira": dict(shirt=(110, 120, 235), hair=(90, 50, 30), skin=(245, 210, 185), voice="id-ID-GadisNeural", pitch="+12Hz", girl=True),
}

PROMPT = """Tulis naskah video TikTok animasi horor ringan (seram tapi aman, tanpa darah dan tanpa kekerasan) berbahasa Indonesia santai, total sekitar 35-45 detik.
Ide: {idea}
Tokoh tetap: Rani (cewek), Doni (cowok), Mira (cewek). Pakai 2 atau 3 tokoh.
Aturan: 8-10 dialog pendek (maksimal 14 kata per dialog), dialog pertama harus hook yang bikin penasaran, akhiri dengan cliffhanger.
Balas HANYA JSON dengan bentuk:
{{"title":"judul pendek","caption":"caption TikTok singkat + 5 hashtag","scenes":[{{"bg":"rumah","lines":[{{"who":"Rani","text":"...","mood":"normal"}}]}}]}}
Nilai bg hanya: rumah, koridor, hutan, kelas. Nilai mood hanya: normal, takut, kaget, senang. Maksimal 3 scene."""

FALLBACK = {
    "title": "Suara di Lantai Dua",
    "caption": "Ada yang jalan di lantai atas... padahal rumahnya kosong. #horor #ceritaseram #fyp #animasi #bersambung",
    "scenes": [
        {"bg": "rumah", "lines": [
            {"who": "Rani", "text": "Don, kamu dengar nggak? Ada yang jalan di atas.", "mood": "takut"},
            {"who": "Doni", "text": "Ah, paling tikus. Rumah ini kan kosong dua tahun.", "mood": "normal"},
            {"who": "Rani", "text": "Tikus nggak pakai sepatu, Don.", "mood": "takut"},
            {"who": "Doni", "text": "Ya sudah, aku cek ke atas dulu.", "mood": "normal"},
            {"who": "Rani", "text": "Jangan! Eh, tunggu... lampunya kok mati?", "mood": "kaget"},
            {"who": "Doni", "text": "Rani... itu bukan suara kamu, kan?", "mood": "kaget"},
        ]},
    ],
}


def gemini(prompt):
    if not KEY:
        return None
    for model in ("gemini-flash-latest", "gemini-2.0-flash", "gemini-1.5-flash"):
        try:
            url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (model, KEY)
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                               "generationConfig": {"responseMimeType": "application/json"}}).encode()
            req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=90))
            return json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            print("gemini gagal:", model, type(e).__name__)
    return None


def clean(story):
    try:
        scenes = []
        for sc in story["scenes"][:3]:
            lines = []
            for ln in sc["lines"]:
                who = ln.get("who")
                text = str(ln.get("text", "")).strip()
                if who in CAST and text:
                    mood = ln.get("mood") if ln.get("mood") in ("normal", "takut", "kaget", "senang") else "normal"
                    lines.append({"who": who, "text": text[:140], "mood": mood})
            if lines:
                bg = sc.get("bg") if sc.get("bg") in ("rumah", "koridor", "hutan", "kelas") else "rumah"
                scenes.append({"bg": bg, "lines": lines[:6]})
        if scenes:
            return {"title": str(story.get("title", "Cerita Seram"))[:40],
                    "caption": str(story.get("caption", "#horor #fyp")), "scenes": scenes}
    except Exception as e:
        print("story tidak valid:", type(e).__name__)
    return None


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, timeout=300)


def dur_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", path], capture_output=True, text=True)
    return float(r.stdout.strip())


def silence(path, secs):
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "%.3f" % secs,
         "-c:a", "pcm_s16le", path])


def make_voice(text, who, idx):
    mp3, wav = "tmp/l%02d.mp3" % idx, "tmp/l%02d.wav" % idx
    c = CAST[who]
    speech = None
    try:
        run(["python", "-m", "edge_tts", "--voice", c["voice"], "--pitch=" + c["pitch"],
             "--text", text, "--write-media", mp3])
        speech = dur_of(mp3)
        run(["ffmpeg", "-y", "-i", mp3, "-ar", "44100", "-ac", "1", "-af", "apad=pad_dur=0.4",
             "-c:a", "pcm_s16le", wav])
    except Exception as e:
        print("tts gagal:", type(e).__name__)
        speech = 0.4 * len(text.split()) + 0.5
        silence(wav, speech + 0.4)
    return wav, speech, speech + 0.4


def fnt(size):
    return ImageFont.truetype(FONT, size)


def make_bg(kind):
    top, bot = {"rumah": ((18, 20, 48), (52, 36, 70)), "koridor": ((15, 28, 40), (40, 58, 66)),
                "hutan": ((8, 16, 34), (20, 44, 48)), "kelas": ((26, 24, 48), (62, 50, 80))}[kind]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    random.seed(kind)
    if kind in ("rumah", "kelas", "koridor"):
        d.rectangle([90, 220, 330, 520], fill=(14, 18, 40), outline=(90, 80, 120), width=8)
        d.ellipse([190, 290, 260, 360], fill=(230, 230, 200))
        d.line([(210, 220), (210, 520)], fill=(90, 80, 120), width=6)
        d.line([(90, 370), (330, 370)], fill=(90, 80, 120), width=6)
        d.rectangle([470, 260, 620, 640], fill=(40, 26, 36), outline=(90, 70, 80), width=8)
        d.ellipse([590, 450, 606, 466], fill=(200, 170, 90))
    if kind == "hutan":
        d.ellipse([480, 150, 590, 260], fill=(230, 230, 200))
        for i in range(9):
            x = 40 + i * 85
            h = random.randint(330, 560)
            d.rectangle([x, FLOOR - h, x + 24, FLOOR], fill=(8, 14, 20))
            d.polygon([(x - 50, FLOOR - h + 90), (x + 12, FLOOR - h - 90), (x + 74, FLOOR - h + 90)], fill=(10, 24, 26))
    d.rectangle([0, FLOOR, W, H], fill=(24, 18, 28))
    d.line([(0, FLOOR), (W, FLOOR)], fill=(70, 56, 80), width=6)
    return img


def rr(d, box, fill, r=14, outline=None, width=0):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw_char(d, cx, who, t, speaking, mood, seed):
    c = CAST[who]
    bounce = abs(math.sin(t * 11)) * 12 if speaking else math.sin(t * 2 + seed) * 4
    shake = math.sin(t * 45) * 4 if mood in ("takut", "kaget") else 0
    cx = int(cx + shake)
    base = int(FLOOR + 70 - bounce)
    d.ellipse([cx - 90, FLOOR + 40, cx + 90, FLOOR + 80], fill=(10, 8, 14))
    rr(d, [cx - 50, base - 120, cx - 6, base], (50, 54, 80), 10)
    rr(d, [cx + 6, base - 120, cx + 50, base], (50, 54, 80), 10)
    rr(d, [cx - 62, base - 270, cx + 62, base - 110], c["shirt"], 16)
    up = mood in ("takut", "kaget") or (speaking and math.sin(t * 9) > 0.3)
    if up:
        rr(d, [cx - 100, base - 330, cx - 62, base - 200], c["skin"], 12)
        rr(d, [cx + 62, base - 330, cx + 100, base - 200], c["skin"], 12)
    else:
        rr(d, [cx - 96, base - 262, cx - 62, base - 150], c["skin"], 12)
        rr(d, [cx + 62, base - 262, cx + 96, base - 150], c["skin"], 12)
    hy = base - 280
    rr(d, [cx - 66, hy - 150, cx + 66, hy], c["skin"], 22)
    rr(d, [cx - 72, hy - 170, cx + 72, hy - 112], c["hair"], 20)
    if c["girl"]:
        rr(d, [cx - 78, hy - 150, cx - 52, hy - 40], c["hair"], 12)
        rr(d, [cx + 52, hy - 150, cx + 78, hy - 40], c["hair"], 12)
    blink = (int(t * 10 + seed * 7) % 38) == 0
    ey = hy - 85
    big = mood in ("takut", "kaget")
    for ex in (cx - 28, cx + 28):
        if blink:
            d.line([(ex - 14, ey), (ex + 14, ey)], fill=(20, 16, 24), width=5)
        else:
            w = 20 if big else 14
            d.ellipse([ex - w, ey - w - 2, ex + w, ey + w + 2], fill=(255, 255, 255), outline=(20, 16, 24), width=3)
            pr = 5 if big else 7
            d.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=(20, 16, 24))
    if mood in ("takut", "kaget"):
        d.line([(cx - 46, ey - 34), (cx - 14, ey - 42)], fill=(20, 16, 24), width=5)
        d.line([(cx + 14, ey - 42), (cx + 46, ey - 34)], fill=(20, 16, 24), width=5)
    my = hy - 36
    if speaking:
        o = 6 + int(abs(math.sin(t * 14)) * 16)
        d.ellipse([cx - 16, my - o // 2, cx + 16, my + o], fill=(90, 20, 40), outline=(20, 16, 24), width=3)
    elif mood == "kaget":
        d.ellipse([cx - 14, my - 8, cx + 14, my + 20], fill=(90, 20, 40), outline=(20, 16, 24), width=3)
    elif mood == "takut":
        pts = [(cx - 22 + i * 11, my + (5 if i % 2 else -3)) for i in range(5)]
        d.line(pts, fill=(20, 16, 24), width=4)
    elif mood == "senang":
        d.arc([cx - 20, my - 14, cx + 20, my + 16], 10, 170, fill=(20, 16, 24), width=4)
    else:
        d.line([(cx - 14, my + 4), (cx + 14, my + 4)], fill=(20, 16, 24), width=4)


def chunks_of(text):
    words = text.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == 2 or w[-1] in ".,?!":
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def stroke_text(img, text, y, size, fill=(255, 255, 255)):
    d = ImageDraw.Draw(img)
    f = fnt(size)
    while f.getlength(text) > W - 60 and size > 34:
        size -= 4
        f = fnt(size)
    x = (W - f.getlength(text)) / 2
    d.text((x, y), text, font=f, fill=fill, stroke_width=7, stroke_fill=(0, 0, 0))


def main():
    os.makedirs("tmp", exist_ok=True)
    os.makedirs("frames", exist_ok=True)
    story = clean(gemini(PROMPT.format(idea=IDEA)) or {}) or clean(FALLBACK)
    print("judul:", story["title"])

    segs = [{"kind": "title", "dur": 2.0, "bg": story["scenes"][0]["bg"], "wav": "tmp/title.wav"}]
    silence("tmp/title.wav", 2.0)
    idx = 0
    for si, sc in enumerate(story["scenes"]):
        names = []
        for ln in sc["lines"]:
            if ln["who"] not in names:
                names.append(ln["who"])
        for ln in sc["lines"]:
            wav, speech, total = make_voice(ln["text"], ln["who"], idx)
            idx += 1
            segs.append({"kind": "line", "dur": total, "speech": speech, "bg": sc["bg"], "names": names,
                         "who": ln["who"], "text": ln["text"], "mood": ln["mood"], "wav": wav})
    silence("tmp/end.wav", 2.2)
    segs.append({"kind": "end", "dur": 2.2, "bg": story["scenes"][-1]["bg"], "wav": "tmp/end.wav"})

    bgs = {}
    n = 0
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for i in range(14):
        vd.rectangle([i * 6, i * 6, W - i * 6, H - i * 6], outline=(0, 0, 0, 14 - i), width=6)
    for sg in segs:
        if sg["bg"] not in bgs:
            bgs[sg["bg"]] = make_bg(sg["bg"])
        frames = int(round(sg["dur"] * FPS))
        ch = chunks_of(sg["text"]) if sg["kind"] == "line" else []
        tot = sum(len(c) for c in ch) or 1
        for f in range(frames):
            t = f / FPS
            img = bgs[sg["bg"]].copy()
            d = ImageDraw.Draw(img)
            if sg["kind"] == "line":
                k = len(sg["names"])
                xs = {1: [0.5], 2: [0.3, 0.7], 3: [0.2, 0.5, 0.8]}[k]
                for i, nm in enumerate(sg["names"]):
                    sp = nm == sg["who"] and t < sg["speech"]
                    draw_char(d, xs[i] * W, nm, t, sp, sg["mood"] if nm == sg["who"] else "normal", i)
            extra = 150 if sg["kind"] == "title" else (170 if sg["kind"] == "end" else 0)
            flick = random.random() < 0.04
            alpha = max(extra, 20 if flick else 45)
            img = Image.alpha_composite(img.convert("RGBA"), Image.new("RGBA", (W, H), (0, 0, 0, alpha)))
            img = Image.alpha_composite(img, vig).convert("RGB")
            if sg["kind"] == "line":
                if t < sg["speech"] and ch:
                    p = t / sg["speech"] * tot
                    acc, show = 0, ch[-1]
                    for c in ch:
                        acc += len(c)
                        if p < acc:
                            show = c
                            break
                    stroke_text(img, show.upper(), 1040, 78)
                d2 = ImageDraw.Draw(img)
                nm_f = fnt(34)
                d2.text(((W - nm_f.getlength(sg["who"])) / 2, 990), sg["who"], font=nm_f, fill=(255, 220, 120),
                        stroke_width=4, stroke_fill=(0, 0, 0))
            elif sg["kind"] == "title":
                stroke_text(img, "HOROR RINGAN", 480, 40, (255, 120, 120))
                stroke_text(img, story["title"], 560, 84)
            else:
                stroke_text(img, "BERSAMBUNG...", 560, 76, (255, 120, 120))
                stroke_text(img, "Follow biar nggak ketinggalan", 670, 40)
            img.save("frames/%05d.jpg" % n, quality=88)
            n += 1

    with open("tmp/list.txt", "w") as fh:
        for sg in segs:
            fh.write("file '%s'\n" % os.path.abspath(sg["wav"]))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tmp/list.txt", "-c:a", "pcm_s16le", "tmp/voice.wav"])
    total = dur_of("tmp/voice.wav")
    run(["ffmpeg", "-y", "-i", "tmp/voice.wav", "-f", "lavfi", "-i", "anoisesrc=d=%.2f:c=brown:a=0.4" % total,
         "-filter_complex", "[1:a]lowpass=f=300,volume=0.25[a1];[0:a][a1]amix=inputs=2:duration=first,volume=2[a]",
         "-map", "[a]", "tmp/mix.wav"])
    run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", "frames/%05d.jpg", "-i", "tmp/mix.wav",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", "out.mp4"])
    with open("caption.txt", "w") as fh:
        fh.write(story["title"] + "\n\n" + story["caption"])
    print("selesai, frame:", n)


main()
