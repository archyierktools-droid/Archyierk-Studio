import os, re, json, math, random, hashlib, subprocess, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont, ImageChops

W, H, FPS, S = 720, 1280, 24, 2
GROUND = 1010
FLOORY = 940
INK = (52, 38, 40)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
IDEA = (os.environ.get("IDEA") or "").strip() or "dua sahabat menemukan pintu rahasia di sekolah"
SYS = ("Kamu bagian dari studio animasi AI bernama Archyierk. Balas HANYA dengan JSON valid, "
       "tanpa teks lain, dalam bahasa Indonesia.")
MOODS = ("normal", "takut", "kaget", "senang", "sedih", "marah")
PLACES = ("rumah", "kamar", "kelas", "jalan", "hutan", "taman", "dapur", "koridor")
TIMES = ("siang", "sore", "malam")
HAIRS = ("short", "long", "spiky", "bun", "bob")
CAMS = ("zoom_in", "zoom_out", "pan_kiri", "pan_kanan", "diam")
try:
    SHOTS = max(2, min(10, int(os.environ.get("SHOTS") or 4)))
except ValueError:
    SHOTS = 4
VIDEO_MODEL = (os.environ.get("FAL_VIDEO_MODEL") or "fal-ai/kling-video/v2.1/standard/image-to-video").strip()


# =============== alat bantu umum ===============
def notify(text):
    print(text, flush=True)
    tok, cid = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("CHAT_ID")
    if not tok or not cid:
        return
    try:
        data = urllib.parse.urlencode({"chat_id": cid, "text": text}).encode()
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % tok, data, timeout=20)
    except Exception as e:
        print("notify gagal:", type(e).__name__)


def parse_json(txt):
    txt = re.sub(r"```(?:json)?", "", txt).strip()
    a, b = txt.find("{"), txt.rfind("}")
    return json.loads(txt[a:b + 1])


def ask(prompt, tokens=2500):
    """Otak AI: Gemini saja. Kalau tidak ada key return None."""
    gk = os.environ.get("GEMINI_API_KEY", "").strip()
    if gk:
        for model in ("gemini-flash-latest", "gemini-2.0-flash"):
            try:
                url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (model, gk)
                body = json.dumps({"contents": [{"parts": [{"text": SYS + "\n\n" + prompt}]}],
                                   "generationConfig": {"responseMimeType": "application/json"}}).encode()
                req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
                r = json.load(urllib.request.urlopen(req, timeout=120))
                return parse_json(r["candidates"][0]["content"]["parts"][0]["text"])
            except Exception as e:
                print("gemini gagal:", model, type(e).__name__, getattr(e, "code", ""))
    return None


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, timeout=600)


def dur_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", path], capture_output=True, text=True)
    return float(r.stdout.strip())


def silence(path, secs):
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "%.3f" % secs,
         "-c:a", "pcm_s16le", path])


# =============== PEKERJA 0: CREATIVE DIRECTOR ===============
def director(idea):
    p = """Kamu Creative Director studio animasi. Dari ide user, tentukan arah kreatif video animasi TikTok vertikal berdurasi 35-50 detik.
Ide user: %s
Aturan: aman untuk umum, tanpa kekerasan grafis, tanpa konten dewasa, tanpa tokoh atau merek berhak cipta.
Balas JSON: {"judul":"judul pendek","genre":"komedi|horor ringan|petualangan|romansa|misteri|drama","nada":"...","gaya_visual":"English phrase: visual style, e.g. colorful 2D hand-drawn cartoon, soft shading, expressive faces","tokoh":[{"nama":"nama pendek","gender":"cewek|cowok","rambut":"short|long|spiky|bun|bob","kacamata":false,"sifat":"...","visual":"English: age, hair, face, clothes and colors, 1 sentence"}],"alur":"ringkasan 3 kalimat dengan hook di awal dan cliffhanger di akhir"}
Maksimal 3 tokoh dengan nama Indonesia pendek (maks 10 huruf).""" % idea
    b = ask(p)
    try:
        tokoh = []
        for c in b["tokoh"][:3]:
            tokoh.append({"nama": str(c["nama"])[:10], "gender": "cewek" if c.get("gender") == "cewek" else "cowok",
                          "rambut": c.get("rambut"), "kacamata": bool(c.get("kacamata")),
                          "visual": str(c.get("visual", ""))[:240]})
        if tokoh:
            return {"judul": str(b.get("judul", idea))[:40], "genre": str(b.get("genre", "misteri")),
                    "alur": str(b.get("alur", idea)), "tokoh": tokoh, "ai": True,
                    "gaya": str(b.get("gaya_visual", "colorful 2D hand-drawn cartoon, soft shading, expressive faces"))[:160]}
    except Exception as e:
        print("brief tidak valid:", type(e).__name__)
    return {"judul": idea[:36], "genre": "misteri", "alur": idea, "ai": False,
            "gaya": "colorful 2D hand-drawn cartoon, soft shading, expressive faces",
            "tokoh": [{"nama": "Rani", "gender": "cewek"}, {"nama": "Doni", "gender": "cowok"}]}


# =============== PEKERJA 1: PENULIS NASKAH ===============
def scriptwriter(brief, feedback="", ai=False):
    names = ", ".join("%s (%s)" % (c["nama"], c["gender"]) for c in brief["tokoh"])
    p = """Kamu Penulis Naskah. Tulis naskah animasi TikTok berbahasa Indonesia santai.
Judul: %s | Genre: %s
Alur: %s
Tokoh: %s (boleh juga 'Narator')
Aturan: %s dialog total, maksimal 14 kata per dialog, dialog pertama harus hook yang bikin penasaran, akhiri cliffhanger, maksimal 3 scene, aman untuk umum.
%s
Balas JSON: {"scenes":[{"lines":[{"who":"Nama","text":"...","mood":"normal|takut|kaget|senang|sedih|marah","visual":"English: what the camera sees in this shot (place, which characters, pose, action), 1-2 sentences","motion":"English: movement and camera motion during this 5 second shot"}]}]}""" % (
        brief["judul"], brief["genre"], brief["alur"], names,
        ("TEPAT %d" % SHOTS + " (satu dialog = satu shot video)") if ai else "8-12",
        ("Perbaiki masalah berikut dari QC: " + feedback) if feedback else "")
    b = ask(p)
    out = clean_script(b, brief)
    if out:
        return out
    a, b2 = brief["tokoh"][0]["nama"], brief["tokoh"][-1]["nama"]
    return [{"lines": [
        {"who": "Narator", "text": "Cerita hari ini: %s." % brief["alur"][:90], "mood": "normal"},
        {"who": a, "text": "Eh, kamu lihat itu nggak?", "mood": "kaget"},
        {"who": b2, "text": "Lihat apa? Aku nggak lihat apa-apa.", "mood": "normal"},
        {"who": a, "text": "Itu, di sana! Ada yang aneh.", "mood": "takut"},
        {"who": b2, "text": "Ya sudah, ayo kita cek bareng.", "mood": "senang"},
        {"who": a, "text": "Tunggu... kok pintunya terbuka sendiri?", "mood": "kaget"},
    ]}]


def clean_script(b, brief):
    try:
        known = [c["nama"] for c in brief["tokoh"]]
        scenes = []
        for sc in b["scenes"][:3]:
            lines = []
            for ln in sc["lines"]:
                who, text = str(ln.get("who", "")).strip(), str(ln.get("text", "")).strip()
                if not text:
                    continue
                if who.lower() in ("narator", "narasi"):
                    who = "Narator"
                elif who not in known:
                    continue
                mood = ln.get("mood") if ln.get("mood") in MOODS else "normal"
                lines.append({"who": who, "text": text[:150], "mood": mood,
                              "visual": str(ln.get("visual", ""))[:320], "motion": str(ln.get("motion", ""))[:240]})
            if lines:
                scenes.append({"lines": lines[:12]})
        return scenes or None
    except Exception as e:
        print("naskah tidak valid:", type(e).__name__)
        return None


# =============== PEKERJA 2: STORYBOARD ===============
def storyboard(brief, scenes):
    resume = "\n".join("Scene %d: %s" % (i + 1, " / ".join(l["text"] for l in s["lines"][:3]))
                       for i, s in enumerate(scenes))
    p = """Kamu Storyboard Artist. Tentukan latar dan gerakan kamera tiap scene.
Genre: %s
%s
Balas JSON: {"scenes":[{"place":"%s","waktu":"%s","kamera":"%s"}]}
Jumlah item harus %d, urut sesuai scene.""" % (brief["genre"], resume, "|".join(PLACES), "|".join(TIMES),
                                               "|".join(CAMS), len(scenes))
    b = ask(p, 1000)
    default_place = "hutan" if "petualangan" in brief["genre"] else "rumah"
    default_tod = "malam" if ("horor" in brief["genre"] or "misteri" in brief["genre"]) else "siang"
    for i, sc in enumerate(scenes):
        try:
            sb = b["scenes"][i]
        except Exception:
            sb = {}
        sc["place"] = sb.get("place") if sb.get("place") in PLACES else default_place
        sc["tod"] = sb.get("waktu") if sb.get("waktu") in TIMES else default_tod
        sc["cam"] = sb.get("kamera") if sb.get("kamera") in CAMS else ("zoom_in" if i % 2 == 0 else "pan_kanan")
    return scenes


# =============== QC (naskah) ===============
def qc_script(brief, scenes, minimum=6):
    issues = []
    lines = [l for s in scenes for l in s["lines"]]
    words = sum(len(l["text"].split()) for l in lines)
    if len(lines) < minimum:
        issues.append("dialog terlalu sedikit, tambah sampai %d dialog" % max(minimum, 8))
    if words > 190:
        issues.append("naskah terlalu panjang, ringkas")
    b = ask("""Kamu Quality Control. Periksa naskah animasi berikut: apakah aman untuk umum, jelas, punya hook di awal dan cliffhanger di akhir.
%s
Balas JSON: {"ok":true,"masalah":["..."]}""" % json.dumps(scenes, ensure_ascii=False), 600)
    try:
        if b and b.get("ok") is False:
            issues += [str(m) for m in b.get("masalah", [])][:3]
    except Exception:
        pass
    return issues


# =============== PEKERJA 3: ANIMATOR (gambar) ===============
def wob(pts, amp, seed):
    return [(x + amp * math.sin(seed * 1.3 + i * 2.1), y + amp * math.cos(seed * 1.7 + i * 1.3))
            for i, (x, y) in enumerate(pts)]


def sc2(pts):
    return [(x * S, y * S) for x, y in pts]


def blob(d, pts, fill, seed=0, amp=1.3, lw=3.6, outline=True):
    p = sc2(wob(pts, amp, seed))
    d.polygon(p, fill=fill)
    if outline:
        d.line(p + [p[0]], fill=INK, width=max(1, int(lw * S)), joint="curve")


def ell(cx, cy, rx, ry, n=28):
    return [(cx + rx * math.cos(6.2832 * i / n), cy + ry * math.sin(6.2832 * i / n)) for i in range(n)]


def smooth(pts, it=2):
    for _ in range(it):
        out, n = [], len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def limb(d, pts, w, col, seed=0, lw=3.4):
    p = sc2(wob(pts, 0.9, seed))
    wo, wi = (w + 2 * lw) * S, w * S
    d.line(p, fill=INK, width=int(wo), joint="curve")
    for x, y in (p[0], p[-1]):
        d.ellipse([x - wo / 2, y - wo / 2, x + wo / 2, y + wo / 2], fill=INK)
    d.line(p, fill=col, width=int(wi), joint="curve")
    for x, y in (p[0], p[-1]):
        d.ellipse([x - wi / 2, y - wi / 2, x + wi / 2, y + wi / 2], fill=col)


def grad(d, top, bot, y0, y1):
    n = max(1, int((y1 - y0) * S))
    for i in range(n):
        t = i / n
        c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        y = y0 * S + i
        d.line([(0, y), (W * S, y)], fill=c)


TOD = {
    "siang": dict(top=(150, 205, 245), bot=(255, 240, 205), wall=(250, 228, 196), floor=(224, 188, 142),
                  shadow=(196, 160, 118), sun=(255, 226, 120), grass=(120, 184, 104), road=(150, 150, 160), win=(170, 220, 250)),
    "sore": dict(top=(255, 170, 130), bot=(255, 224, 170), wall=(246, 198, 162), floor=(204, 152, 118),
                 shadow=(164, 120, 94), sun=(255, 160, 90), grass=(150, 160, 90), road=(130, 118, 124), win=(255, 190, 140)),
    "malam": dict(top=(22, 26, 70), bot=(72, 68, 124), wall=(64, 60, 112), floor=(46, 40, 72),
                  shadow=(28, 24, 46), sun=(238, 238, 205), grass=(34, 70, 70), road=(60, 60, 84), win=(30, 36, 86)),
}


def tree(d, x, base, h, pal, rng):
    blob(d, [(x - 10, base), (x - 8, base - h), (x + 8, base - h), (x + 10, base)], (120, 84, 60) if pal != TOD["malam"] else (50, 38, 44))
    g = pal["grass"]
    gc = (max(0, g[0] - 20), max(0, g[1] - 10), max(0, g[2] - 20))
    for dx, dy, r in ((0, -h - 24, 48), (-30, -h, 36), (30, -h, 36)):
        blob(d, ell(x + dx, base + dy, r, r * 0.9, 18), gc, seed=rng.random() * 9, amp=2.2)


def make_bg(place, tod):
    pal = TOD[tod]
    rng = random.Random(place + tod)
    img = Image.new("RGB", (W * S, H * S), pal["wall"])
    d = ImageDraw.Draw(img)
    outdoor = place in ("jalan", "hutan", "taman")
    if outdoor:
        grad(d, pal["top"], pal["bot"], 0, FLOORY)
        cx, cy = (560, 190) if tod != "sore" else (200, 430)
        blob(d, ell(cx, cy, 52, 52, 22), pal["sun"], amp=1.5)
        if tod == "malam":
            for _ in range(22):
                x, y = rng.randint(20, 700), rng.randint(20, 520)
                d.ellipse([x * S, y * S, (x + 4) * S, (y + 4) * S], fill=(250, 250, 220))
        ground = pal["road"] if place == "jalan" else pal["grass"]
        d.rectangle([0, FLOORY * S, W * S, H * S], fill=ground)
        if place == "jalan":
            for i in range(6):
                blob(d, [(30 + i * 125, 1090), (110 + i * 125, 1090), (106 + i * 125, 1110), (34 + i * 125, 1110)], (240, 232, 200), amp=0.8)
            for i, x in enumerate((60, 250, 470)):
                hc = [(236, 130, 120), (120, 170, 230), (240, 200, 110)][i]
                if tod == "malam":
                    hc = tuple(int(v * 0.4) for v in hc)
                blob(d, [(x, 760), (x + 170, 760), (x + 170, 940), (x, 940)], hc)
                blob(d, [(x - 14, 764), (x + 85, 680), (x + 184, 764)], (130, 80, 72) if tod != "malam" else (46, 30, 36))
                blob(d, [(x + 66, 840), (x + 106, 840), (x + 106, 940), (x + 66, 940)], (110, 74, 58) if tod != "malam" else (40, 30, 34))
        else:
            n = 7 if place == "hutan" else 4
            for i in range(n):
                tree(d, 50 + i * (620 / max(1, n - 1)) + rng.randint(-20, 20), FLOORY + 10, rng.randint(240, 420) if place == "hutan" else rng.randint(160, 260), pal, rng)
            if place == "taman":
                for _ in range(26):
                    x, y = rng.randint(10, 700), rng.randint(960, 1250)
                    d.ellipse([x * S, y * S, (x + 12) * S, (y + 12) * S], fill=rng.choice([(255, 120, 150), (255, 220, 90), (255, 255, 255)]))
    else:
        grad(d, tuple(max(0, c - 14) for c in pal["wall"]), pal["wall"], 0, FLOORY)
        d.rectangle([0, FLOORY * S, W * S, H * S], fill=pal["floor"])
        d.line([(0, FLOORY * S), (W * S, FLOORY * S)], fill=INK, width=5 * S)
        for i in range(7):
            y = FLOORY + 40 + i * 48
            d.line([(0, y * S), (W * S, y * S)], fill=tuple(max(0, c - 14) for c in pal["floor"]), width=2 * S)
        win = pal["win"]
        if place != "koridor":
            blob(d, [(70, 200), (310, 200), (310, 520), (70, 520)], win, lw=6)
            d.line([(190 * S, 200 * S), (190 * S, 520 * S)], fill=INK, width=5 * S)
            d.line([(70 * S, 360 * S), (310 * S, 360 * S)], fill=INK, width=5 * S)
            blob(d, ell(130, 290, 24, 24, 16), pal["sun"], outline=False)
        if place == "rumah":
            blob(d, [(470, 300), (640, 300), (640, FLOORY - 6), (470, FLOORY - 6)], (150, 100, 76) if tod != "malam" else (70, 50, 62), lw=5)
            blob(d, ell(610, 640, 10, 10, 12), (240, 200, 90), lw=2.5)
            blob(d, [(380, 560), (440, 560), (440, 640), (380, 640)], (240, 180, 190) if tod != "malam" else (110, 80, 100))
        elif place == "kamar":
            blob(d, [(380, 700), (700, 700), (700, FLOORY), (380, FLOORY)], (120, 170, 230) if tod != "malam" else (60, 70, 120), lw=5)
            blob(d, [(400, 650), (520, 650), (520, 720), (400, 720)], (255, 255, 255) if tod != "malam" else (170, 170, 200))
            blob(d, [(520, 280), (660, 280), (660, 460), (520, 460)], (240, 200, 110) if tod != "malam" else (110, 90, 70))
        elif place == "kelas":
            blob(d, [(360, 240), (690, 240), (690, 560), (360, 560)], (60, 110, 90), lw=6)
            for k in range(4):
                d.line([((390 + k * 20) * S, (300 + k * 60) * S), ((600 - k * 30) * S, (310 + k * 60) * S)], fill=(235, 235, 235), width=4 * S)
            blob(d, ell(120, 120, 34, 34, 18), (255, 255, 255), lw=4)
            d.line([(120 * S, 120 * S), (120 * S, 98 * S)], fill=INK, width=4 * S)
            d.line([(120 * S, 120 * S), (138 * S, 126 * S)], fill=INK, width=4 * S)
        elif place == "dapur":
            blob(d, [(380, 200), (700, 200), (700, 420), (380, 420)], (200, 150, 110) if tod != "malam" else (80, 60, 70), lw=5)
            d.line([(540 * S, 200 * S), (540 * S, 420 * S)], fill=INK, width=4 * S)
            blob(d, [(300, 760), (720, 760), (720, FLOORY), (300, FLOORY)], (230, 220, 210) if tod != "malam" else (90, 88, 110), lw=5)
        elif place == "koridor":
            for i in range(3):
                x = 40 + i * 230
                blob(d, [(x, 280), (x + 160, 280), (x + 160, FLOORY - 6), (x, FLOORY - 6)], (150, 110, 84) if tod != "malam" else (70, 56, 70), lw=5)
                blob(d, [(x + 50, 330), (x + 110, 330), (x + 110, 372), (x + 50, 372)], (240, 235, 220))
                blob(d, ell(x + 136, 640, 8, 8, 10), (240, 200, 90), lw=2.5)
    noise = Image.effect_noise((W * S, H * S), 26).point(lambda v: min(255, 247 + (v - 128) // 9)).convert("RGB")
    return ImageChops.multiply(img, noise), pal


SKINS = [(247, 214, 186), (236, 190, 152), (214, 160, 118), (176, 120, 84)]
HAIRC = [(46, 36, 34), (88, 56, 36), (32, 28, 44), (150, 96, 48), (24, 24, 24)]
SHIRTS = [(232, 92, 92), (86, 170, 230), (98, 196, 134), (244, 190, 70), (170, 120, 220), (240, 140, 80), (90, 200, 200)]
PANTS = [(70, 80, 120), (60, 60, 70), (110, 90, 70), (80, 110, 100)]


def look_of(c):
    h = int(hashlib.md5(c["nama"].lower().encode()).hexdigest(), 16)
    pick = lambda arr, sh: arr[(h >> sh) % len(arr)]
    fem = c.get("gender") == "cewek"
    style = c.get("rambut") if c.get("rambut") in HAIRS else (pick(["long", "bob", "bun"], 8) if fem else pick(["short", "spiky"], 8))
    return dict(name=c["nama"], fem=fem, skin=pick(SKINS, 0), hair=pick(HAIRC, 4), shirt=pick(SHIRTS, 12),
                pants=pick(PANTS, 16), style=style, glasses=bool(c.get("kacamata")),
                voice="id-ID-GadisNeural" if fem else "id-ID-ArdiNeural",
                pitch=pick(["+0Hz", "+6Hz", "+12Hz"], 24) if fem else pick(["-8Hz", "+0Hz", "+4Hz"], 24),
                phase=(h % 628) / 100.0)


def pose_for(mood, speaking, t, ph, tseg):
    p = dict(lx=-66 + 4 * math.sin(t * 1.8 + ph), ly=-118, rx=66 + 4 * math.sin(t * 1.8 + ph + 1), ry=-118,
             tilt=0.0, bob=0.0, sq=0.012 * math.sin(t * 2.3 + ph), eye=1.0, brow=0.0, smile=0.2, hd=0.0)
    if mood == "takut":
        p.update(lx=-34, ly=-292, rx=34, ry=-292, eye=1.35, brow=1.0, smile=-0.4, sq=-0.02, hd=4)
    elif mood == "kaget":
        p.update(lx=-92, ly=-318, rx=92, ry=-318, eye=1.45, brow=1.2, smile=0.0,
                 bob=-30 * max(0.0, math.sin(min(tseg * 7, 3.1416))))
    elif mood == "senang":
        a = abs(math.sin(t * 6 + ph))
        p.update(lx=-86, ly=-236 - 20 * a, rx=86, ry=-236 - 20 * a, smile=1.0, bob=-8 * a, tilt=0.5 * math.sin(t * 3 + ph))
    elif mood == "sedih":
        p.update(lx=-54, ly=-96, rx=54, ry=-96, brow=0.9, smile=-0.9, eye=0.85, hd=10, tilt=-0.3)
    elif mood == "marah":
        p.update(lx=-62, ly=-190, rx=62, ry=-190, brow=-1.0, smile=-0.5, eye=0.9)
    if speaking:
        if mood in ("normal", "senang", "marah", "sedih"):
            g = 0.5 + 0.5 * math.sin(t * 2.4 + ph)
            p["rx"] = 62 + 34 * g
            p["ry"] = -118 - 120 * g
        p["tilt"] += 0.5 * math.sin(t * 1.7 + ph)
        p["hd"] += 3 * math.sin(t * 9 + ph)
        p["sq"] += 0.02 * abs(math.sin(t * 9 + ph))
    return p


def draw_char(d, lk, ox, gy, s, st, t, seed, mopen, lookx, shadow):
    skin, hair, shirt, pants = lk["skin"], lk["hair"], lk["shirt"], lk["pants"]
    sq, bob = st["sq"], st["bob"]
    hip = -122 + bob
    shy = hip + (-150) * (1 + sq)
    hy = shy - 82 + st["hd"]
    hx = st["tilt"] * 14
    Wd = lambda pts: [(ox + x * s, gy + y * s) for x, y in pts]
    lw = 3.6 * s
    blob(d, Wd(ell(0, 4, 72, 12, 20)), shadow, outline=False, amp=0)
    # kaki dan sepatu
    for sx in (-1, 1):
        limb(d, Wd([(sx * 22, hip), (sx * 26, -10)]), 26 * s, pants, seed, lw)
        blob(d, Wd(ell(sx * 29, -6, 24, 11, 16)), (84, 66, 64), seed, lw=3 * s)
    # rambut belakang
    if lk["style"] in ("long", "bob"):
        bottom = shy + 52 if lk["style"] == "long" else hy + 62
        pts = smooth([(hx - 76, hy - 30), (hx - 80, hy + 40), (hx - 70, bottom), (hx + 70, bottom),
                      (hx + 80, hy + 40), (hx + 76, hy - 30), (hx + 60, hy - 82), (hx, hy - 98), (hx - 60, hy - 82)], 1)
        blob(d, Wd(pts), hair, seed, lw=lw)
    # badan
    torso = smooth([(-52, shy + 6), (-30, shy - 4), (30, shy - 4), (52, shy + 6), (46, hip), (0, hip + 8), (-46, hip)], 1)
    blob(d, Wd(torso), shirt, seed, lw=lw)
    limb(d, Wd([(hx * 0.5, shy - 2), (hx * 0.8, hy + 52)]), 26 * s, skin, seed, lw)
    # lengan
    for sx, hxp, hyp in ((-1, st["lx"], st["ly"]), (1, st["rx"], st["ry"])):
        sh = (sx * 46, shy + 16)
        el = ((sh[0] + hxp) / 2 + sx * 16, (sh[1] + hyp) / 2 + 16)
        limb(d, Wd([sh, el, (hxp, hyp)]), 21 * s, shirt, seed, lw)
        blob(d, Wd(ell(hxp, hyp, 12, 12, 14)), skin, seed, lw=3 * s)
    # kepala
    for sx in (-1, 1):
        blob(d, Wd(ell(hx + sx * 66, hy + 6, 11, 14, 12)), skin, seed, lw=3 * s)
    blob(d, Wd(ell(hx, hy, 66, 72)), skin, seed, amp=1.5, lw=3.8 * s)
    # rambut depan
    if lk["style"] == "bun":
        blob(d, Wd(ell(hx, hy - 104, 25, 25, 16)), hair, seed, lw=lw)
    if lk["style"] == "spiky":
        cap = [(hx - 72, hy + 4), (hx - 70, hy - 40), (hx - 52, hy - 70), (hx - 40, hy - 112), (hx - 22, hy - 82),
               (hx - 6, hy - 122), (hx + 12, hy - 84), (hx + 30, hy - 118), (hx + 44, hy - 78), (hx + 66, hy - 44),
               (hx + 72, hy + 4), (hx + 58, hy - 24), (hx + 30, hy - 40), (hx, hy - 28), (hx - 30, hy - 42), (hx - 56, hy - 22)]
    else:
        cap = smooth([(hx - 72, hy + 4), (hx - 70, hy - 40), (hx - 48, hy - 78), (hx, hy - 94), (hx + 48, hy - 78),
                      (hx + 70, hy - 40), (hx + 72, hy + 4), (hx + 58, hy - 26), (hx + 36, hy - 44), (hx + 10, hy - 30),
                      (hx - 14, hy - 46), (hx - 40, hy - 36), (hx - 58, hy - 18)], 1)
    blob(d, Wd(cap), hair, seed, lw=lw)
    # wajah
    for sx in (-1, 1):
        blob(d, Wd(ell(hx + sx * 40, hy + 22, 12, 8, 12)), (255, 170, 160), outline=False, amp=0)
    ey, eye = hy - 4, st["eye"]
    blink = ((t + lk["phase"] * 3.1) % 3.6) < 0.13
    for sx in (-1, 1):
        ex = hx + sx * 27
        if blink:
            d.line(sc2(Wd([(ex - 14, ey), (ex + 14, ey)])), fill=INK, width=int(4 * s * S))
        else:
            blob(d, Wd(ell(ex, ey, 14 * eye, 17 * eye, 16)), (255, 255, 255), seed, amp=0.4, lw=2.6 * s)
            blob(d, Wd(ell(ex + lookx, ey + 1, 6.5, 7.5, 10)), INK, outline=False, amp=0)
        by = ey - 26 * eye - 4
        brow = st["brow"]
        d.line(sc2(Wd([(hx + sx * 44, by + 4 * brow), (hx + sx * 12, by - 10 * brow)])), fill=INK, width=int(5 * s * S))
        if lk["glasses"]:
            pts = Wd(ell(ex, ey, 23, 22, 20))
            d.line(sc2(pts + [pts[0]]), fill=INK, width=int(3.2 * s * S))
    if lk["glasses"]:
        d.line(sc2(Wd([(hx - 5, ey), (hx + 5, ey)])), fill=INK, width=int(3 * s * S))
    d.line(sc2(Wd([(hx - 4, hy + 12), (hx + 2, hy + 18), (hx + 6, hy + 14)])), fill=INK, width=int(2.6 * s * S), joint="curve")
    my, sm = hy + 38, st["smile"]
    if mopen > 0.12:
        rx, ry = 13 + 5 * max(0.0, sm), 3 + 17 * mopen
        blob(d, Wd(ell(hx, my + ry * 0.4, rx, ry, 16)), (140, 48, 60), seed, amp=0.3, lw=2.8 * s)
    else:
        pts = [(hx + x, my + sm * 9 * (1 - (x / 16.0) ** 2)) for x in range(-16, 17, 4)]
        d.line(sc2(Wd(pts)), fill=INK, width=int(3.6 * s * S), joint="curve")


def eob(x):
    c1 = 1.4
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def chunks_of(text):
    out, cur = [], []
    for w in text.split():
        cur.append(w)
        if len(cur) == 2 or w[-1] in ".,?!":
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def stroke_text(img, text, y, size, fill=(255, 255, 255)):
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, size)
    while f.getlength(text) > W - 60 and size > 32:
        size -= 4
        f = ImageFont.truetype(FONT, size)
    d.text(((W - f.getlength(text)) / 2, y), text, font=f, fill=fill, stroke_width=7, stroke_fill=(0, 0, 0))



# =============== PEKERJA 3 (versi AI): ANIMATOR VIDEO via fal.ai ===============
def fal_call(endpoint, payload, timeout=1200):
    key = os.environ["FAL_KEY"].strip()
    hdr = {"Authorization": "Key " + key, "Content-Type": "application/json"}
    req = urllib.request.Request("https://queue.fal.run/" + endpoint, json.dumps(payload).encode(), hdr)
    sub = json.load(urllib.request.urlopen(req, timeout=90))
    status_url, resp_url = sub.get("status_url"), sub.get("response_url")
    if not status_url or not resp_url:
        raise RuntimeError("respons fal tidak lengkap")
    t0 = time.time()
    while True:
        time.sleep(6)
        st = json.load(urllib.request.urlopen(urllib.request.Request(status_url, headers=hdr), timeout=60))
        if st.get("status") == "COMPLETED":
            break
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError("fal gagal memproses")
        if time.time() - t0 > timeout:
            raise TimeoutError("fal terlalu lama")
    return json.load(urllib.request.urlopen(urllib.request.Request(resp_url, headers=hdr), timeout=120))


def fetch(url, path):
    urllib.request.urlretrieve(url, path)
    return path


def gen_ref(style, c):
    desc = c.get("visual") or "%s, a %s" % (c["nama"], "girl" if c["gender"] == "cewek" else "boy")
    prompt = ("%s. Full body character design of %s. Standing, front view, plain light background, "
              "no text, no watermark." % (style, desc))
    try:
        r = fal_call("fal-ai/flux/schnell", {"prompt": prompt, "image_size": "portrait_16_9", "num_images": 1})
    except Exception as e:
        print("ref dengan ukuran gagal, coba default:", type(e).__name__)
        r = fal_call("fal-ai/flux/schnell", {"prompt": prompt, "num_images": 1})
    return r["images"][0]["url"]


def gen_key(style, visual, refs):
    prompt = ("%s. Keep the same characters as in the reference images: identical faces, hair and clothes. "
              "Scene: %s Vertical 9:16 composition, full scene visible, no text, no subtitles." % (style, visual))
    if refs:
        r = fal_call("fal-ai/nano-banana/edit", {"prompt": prompt, "image_urls": refs, "aspect_ratio": "9:16",
                                                  "num_images": 1, "output_format": "png"})
    else:
        r = fal_call("fal-ai/flux/schnell", {"prompt": prompt, "image_size": "portrait_16_9", "num_images": 1})
    return r["images"][0]["url"]


def gen_video(style, motion, img_url, seconds):
    prompt = "%s. %s Smooth natural animation, expressive faces, consistent characters." % (motion, style)
    r = fal_call(VIDEO_MODEL, {"prompt": prompt, "image_url": img_url, "duration": str(seconds),
                               "negative_prompt": "blur, distort, low quality, text, watermark, extra fingers",
                               "cfg_scale": 0.5})
    return r["video"]["url"]


def ai_path(brief, scenes):
    style = brief.get("gaya") or "colorful 2D hand-drawn cartoon, soft shading"
    looks = {c["nama"]: look_of(c) for c in brief["tokoh"]}
    shots = []
    for si, scn in enumerate(scenes):
        for ln in scn["lines"]:
            shots.append(dict(ln))
    shots = shots[:SHOTS]
    n = len(shots)
    per = 0.25 if "standard" in VIDEO_MODEL else 0.45
    notify("💸 Animator AI: %d shot, perkiraan biaya sekitar $%.2f di akunmu (cek dashboard fal untuk angka pasti)." % (n, n * per))

    # suara dulu, supaya durasi shot pas dengan dialog
    for i, sh in enumerate(shots):
        sh["wav"], sh["speech"], sh["total"] = make_voice(sh["text"], looks.get(sh["who"]), 100 + i)
        sh["secs"] = 5 if sh["total"] <= 5.0 else 10

    notify("🧑\u200d🎨 Animator AI: membuat gambar referensi tokoh...")
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {c["nama"]: ex.submit(gen_ref, style, c) for c in brief["tokoh"]}
        refs = {k: f.result() for k, f in futs.items()}

    def work(i):
        sh = shots[i]
        blob_txt = (sh["visual"] + " " + sh["who"] + " " + sh["text"]).lower()
        present = [nm for nm in refs if nm.lower() in blob_txt] or list(refs)[:2]
        visual = sh["visual"] or "%s in a room, %s mood." % (sh["who"], sh["mood"])
        motion = sh["motion"] or "Characters move naturally while talking, subtle camera push in."
        key_url = gen_key(style, visual, [refs[nm] for nm in present])
        vid_url = gen_video(style, motion, key_url, sh["secs"])
        return fetch(vid_url, "tmp/ai_raw%02d.mp4" % i)

    notify("🎥 Animator AI: membuat %d video shot (sekitar 5-10 menit)..." % n)
    with ThreadPoolExecutor(max_workers=4) as ex:
        raws = list(ex.map(work, range(n)))
    notify("🧩 Animator AI: semua shot jadi, menyambung video...")

    names = []
    for i, sh in enumerate(shots):
        need = sh["total"]
        vdur = dur_of(raws[i])
        pad = max(0.0, need - vdur)
        vf = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d,format=yuv420p" % (W, H, W, H, FPS)
        if pad > 0:
            vf += ",tpad=stop_mode=clone:stop_duration=%.3f" % pad
        out = "tmp/ai_shot%02d.mp4" % i
        run(["ffmpeg", "-y", "-i", raws[i], "-t", "%.3f" % need, "-an", "-vf", vf, "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "20", out])
        names.append(out)
    with open("tmp/ai_list.txt", "w") as fh:
        for nme in names:
            fh.write("file '%s'\n" % os.path.abspath(nme))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tmp/ai_list.txt", "-c", "copy", "tmp/ai_silent.mp4"])

    # suara gabungan
    with open("tmp/ai_alist.txt", "w") as fh:
        for sh in shots:
            fh.write("file '%s'\n" % os.path.abspath(sh["wav"]))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tmp/ai_alist.txt", "-c:a", "pcm_s16le", "tmp/ai_voice.wav"])

    # subtitle per kata di atas video
    for f in os.listdir("frames"):
        os.remove(os.path.join("frames", f))
    run(["ffmpeg", "-y", "-i", "tmp/ai_silent.mp4", "-q:v", "2", "frames/%05d.jpg"])
    total_frames = len(os.listdir("frames"))
    starts, acc = [], 0.0
    for sh in shots:
        starts.append(acc)
        acc += sh["total"]
    for fi in range(total_frames):
        t = fi / FPS
        k = max(j for j in range(n) if starts[j] <= t + 1e-6)
        sh = shots[k]
        tl = t - starts[k]
        path = "frames/%05d.jpg" % (fi + 1)
        if tl < sh["speech"]:
            ch = chunks_of(sh["text"])
            tot = sum(len(c) for c in ch) or 1
            p = tl / sh["speech"] * tot
            accn, show = 0, ch[-1]
            for c in ch:
                accn += len(c)
                if p < accn:
                    show = c
                    break
            img = Image.open(path).convert("RGB")
            stroke_text(img, show.upper(), 1070, 76)
            img.save(path, quality=92)
    run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", "frames/%05d.jpg", "-i", "tmp/ai_voice.wav", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", "out.mp4"])
    notify("🖌 Animator AI selesai.")


# =============== PEKERJA 4: AUDIO ===============
def make_voice(text, lk, idx):
    mp3, wav = "tmp/l%02d.mp3" % idx, "tmp/l%02d.wav" % idx
    voice = lk["voice"] if lk else "id-ID-ArdiNeural"
    pitch = lk["pitch"] if lk else "-4Hz"
    try:
        run(["python", "-m", "edge_tts", "--voice", voice, "--pitch=" + pitch, "--text", text, "--write-media", mp3])
        speech = dur_of(mp3)
        run(["ffmpeg", "-y", "-i", mp3, "-ar", "44100", "-ac", "1", "-af", "apad=pad_dur=0.4", "-c:a", "pcm_s16le", wav])
    except Exception as e:
        print("tts gagal:", type(e).__name__)
        speech = 0.4 * len(text.split()) + 0.5
        silence(wav, speech + 0.4)
    return wav, speech, speech + 0.4


# =============== ORKESTRASI ===============
def cartoon_path(brief, scenes):
    looks = {c["nama"]: look_of(c) for c in brief["tokoh"]}
    segs, idx = [], 0
    if brief["judul"]:
        silence("tmp/title.wav", 2.0)
        segs.append({"kind": "title", "dur": 2.0, "scene": 0, "wav": "tmp/title.wav"})
    for si, scn in enumerate(scenes):
        names = []
        for ln in scn["lines"]:
            if ln["who"] != "Narator" and ln["who"] not in names:
                names.append(ln["who"])
        scn["names"] = names[:4]
        for ln in scn["lines"]:
            wav, speech, total = make_voice(ln["text"], looks.get(ln["who"]), idx)
            idx += 1
            segs.append({"kind": "line", "dur": total, "speech": speech, "scene": si, "who": ln["who"],
                         "text": ln["text"], "mood": ln["mood"], "wav": wav})
    silence("tmp/end.wav", 2.2)
    segs.append({"kind": "end", "dur": 2.2, "scene": len(scenes) - 1, "wav": "tmp/end.wav"})
    notify("🎧 Audio selesai (suara %d dialog)." % idx)

    scene_frames = {}
    for sg in segs:
        scene_frames[sg["scene"]] = scene_frames.get(sg["scene"], 0) + int(round(sg["dur"] * FPS))

    bgs = {}
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for i in range(14):
        vd.rectangle([i * 6, i * 6, W - i * 6, H - i * 6], outline=(0, 0, 0, 12 - i if 12 - i > 0 else 0), width=6)
    pose_state, scene_start, g = {}, {}, 0
    thumb_saved = False
    for sg in segs:
        scn = scenes[sg["scene"]]
        key = (scn["place"], scn["tod"])
        if key not in bgs:
            bgs[key] = make_bg(*key)
        bg, pal = bgs[key]
        frames = int(round(sg["dur"] * FPS))
        scene_start.setdefault(sg["scene"], g)
        ch = chunks_of(sg["text"]) if sg["kind"] == "line" else []
        tot = sum(len(c) for c in ch) or 1
        vis = scn["names"]
        k = max(1, len(vis))
        xs = {1: [0.5], 2: [0.3, 0.7], 3: [0.2, 0.5, 0.8], 4: [0.13, 0.38, 0.62, 0.87]}[k]
        cs = {1: 1.12, 2: 1.05, 3: 0.9, 4: 0.78}[k]
        for f in range(frames):
            t, tseg = g / FPS, f / FPS
            scene_t = (g - scene_start[sg["scene"]]) / FPS
            seed = g // 3
            hi = bg.copy()
            d = ImageDraw.Draw(hi)
            speaker_x, shake = W / 2, 0.0
            for i, nm in enumerate(vis):
                lk = looks.get(nm) or look_of({"nama": nm, "gender": "cowok"})
                speaking = sg["kind"] == "line" and nm == sg["who"] and tseg < sg["speech"]
                mood = sg["mood"] if (sg["kind"] == "line" and nm == sg["who"]) else "normal"
                tgt = pose_for(mood, speaking, t, lk["phase"], tseg)
                stt = pose_state.setdefault((sg["scene"], nm), dict(tgt))
                for kk in tgt:
                    stt[kk] += (tgt[kk] - stt[kk]) * 0.35
                x = xs[i] * W
                if sg["kind"] == "line" and nm == sg["who"]:
                    speaker_x = x
                    if mood in ("takut", "kaget"):
                        shake = 1.0
                ox = x
                slide = min(1.0, scene_t / 0.6)
                if slide < 1.0:
                    ox = x + (1 - eob(slide)) * (-280 if x < W / 2 + 1 else 280)
                    stt = dict(stt, bob=stt["bob"] - 10 * abs(math.sin(scene_t * 14)))
                if mood == "takut" and speaking or (mood == "takut" and nm == sg.get("who")):
                    ox += math.sin(t * 40) * 2.2
                if speaking:
                    mo = (0.25 + 0.75 * abs(math.sin(t * 10 + lk["phase"]))) * (0.75 + 0.25 * math.sin(t * 3.1 + lk["phase"]))
                else:
                    mo = 0.8 if mood == "kaget" else (0.22 if mood == "takut" else 0.0)
                lookx = 0.0
                if sg["kind"] == "line" and nm != sg["who"] and sg["who"] in vis:
                    lookx = 6.0 if xs[vis.index(sg["who"])] * W > x else -6.0
                draw_char(d, lk, ox, GROUND, cs, stt, t, seed, mo, lookx, pal["shadow"])
            # kamera
            prog = (g - scene_start[sg["scene"]]) / max(1, scene_frames[sg["scene"]])
            cam = scn["cam"]
            z = {"zoom_in": 1.0 + 0.07 * prog, "zoom_out": 1.07 - 0.07 * prog, "pan_kiri": 1.06,
                 "pan_kanan": 1.06, "diam": 1.0}[cam]
            camx = W / 2 + (speaker_x - W / 2) * 0.12
            if cam == "pan_kiri":
                camx += 28 - 56 * prog
            if cam == "pan_kanan":
                camx += -28 + 56 * prog
            camy = H / 2
            if shake:
                camx += math.sin(t * 37) * 3
                camy += math.cos(t * 41) * 3
            bw, bh = W * S / z, H * S / z
            left = min(max(camx * S - bw / 2, 0), W * S - bw)
            top = min(max(camy * S - bh / 2, 0), H * S - bh)
            img = hi.resize((W, H), Image.LANCZOS, box=(left, top, left + bw, top + bh))
            img = Image.alpha_composite(img.convert("RGBA"), vig)
            if sg["kind"] in ("title", "end"):
                img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (0, 0, 0, 140)))
            img = img.convert("RGB")
            if sg["kind"] == "line":
                if tseg < sg["speech"] and ch:
                    p = tseg / sg["speech"] * tot
                    acc, show = 0, ch[-1]
                    for c in ch:
                        acc += len(c)
                        if p < acc:
                            show = c
                            break
                    stroke_text(img, show.upper(), 1070, 76)
                if sg["who"] != "Narator":
                    nf = ImageFont.truetype(FONT, 32)
                    ImageDraw.Draw(img).text(((W - nf.getlength(sg["who"])) / 2, 1022), sg["who"], font=nf,
                                             fill=(255, 220, 120), stroke_width=4, stroke_fill=(0, 0, 0))
            elif sg["kind"] == "title":
                stroke_text(img, brief["judul"], 560, 80)
            else:
                stroke_text(img, "BERSAMBUNG...", 560, 74, (255, 150, 130))
            img.save("frames/%05d.jpg" % g, quality=88)
            g += 1
    notify("🖌 Animator selesai (%d frame)." % g)

    with open("tmp/list.txt", "w") as fh:
        for sg in segs:
            fh.write("file '%s'\n" % os.path.abspath(sg["wav"]))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tmp/list.txt", "-c:a", "pcm_s16le", "tmp/voice.wav"])
    total = dur_of("tmp/voice.wav")
    audio = "tmp/voice.wav"
    if "horor" in brief["genre"].lower() or "misteri" in brief["genre"].lower():
        run(["ffmpeg", "-y", "-i", "tmp/voice.wav", "-f", "lavfi", "-i", "anoisesrc=d=%.2f:c=brown:a=0.4" % total,
             "-filter_complex", "[1:a]lowpass=f=300,volume=0.22[a1];[0:a][a1]amix=inputs=2:duration=first,volume=2[a]",
             "-map", "[a]", "tmp/mix.wav"])
        audio = "tmp/mix.wav"
    run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", "frames/%05d.jpg", "-i", audio, "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", "out.mp4"])


def main():
    os.makedirs("tmp", exist_ok=True)
    os.makedirs("frames", exist_ok=True)
    notify("🎬 Archyierk: ide diterima, tim mulai bekerja.")

    brief = director(IDEA)
    if not brief["ai"]:
        notify("⚠️ Belum ada API key AI yang terbaca, jadi saya pakai naskah cadangan sederhana.")
    notify("🎯 Creative Director: judul \"%s\", genre %s, tokoh %s." % (
        brief["judul"], brief["genre"], ", ".join(c["nama"] for c in brief["tokoh"])))

    use_ai = bool(os.environ.get("FAL_KEY", "").strip()) and brief["ai"] and os.environ.get("USE_AI_VIDEO", "1") != "0"
    if os.environ.get("FAL_KEY", "").strip() and not brief["ai"]:
        notify("⚠️ FAL_KEY ada, tapi AI penulis belum jalan (butuh GEMINI_API_KEY). Pakai animasi 2D.")
    scenes = scriptwriter(brief, "", use_ai)
    notify("📝 Penulis Naskah selesai (%d dialog)." % sum(len(s["lines"]) for s in scenes))
    issues = qc_script(brief, scenes, SHOTS if use_ai else 6)
    if issues:
        notify("🔍 QC minta revisi naskah: " + "; ".join(issues)[:300])
        scenes = scriptwriter(brief, "; ".join(issues), use_ai)
    storyboard(brief, scenes)
    notify("🎞 Storyboard selesai: %d scene." % len(scenes))

    ai_done = False
    if use_ai:
        try:
            ai_path(brief, scenes)
            ai_done = True
        except Exception as e:
            notify("⚠️ Jalur video AI gagal (%s). Pindah ke animasi 2D." % type(e).__name__)
    if not ai_done:
        cartoon_path(brief, scenes)

    # QC video
    vd_ = dur_of("out.mp4")
    size_mb = os.path.getsize("out.mp4") / 1e6
    problems = []
    if vd_ < (min(20, SHOTS * 4) if ai_done else 20):
        problems.append("durasi pendek (%.0f dtk)" % vd_)
    if vd_ > 90:
        problems.append("durasi panjang (%.0f dtk)" % vd_)
    if size_mb > 49:
        problems.append("ukuran %.0f MB melebihi batas Telegram" % size_mb)
    notify("✅ QC: video %.0f detik, %.1f MB. %s" % (vd_, size_mb, ("Catatan: " + ", ".join(problems)) if problems else "Lolos."))

    # Publisher
    cap = ask("""Kamu Publisher TikTok. Buat caption untuk video animasi berjudul "%s" (genre %s). Alur: %s
Balas JSON: {"caption":"1-2 kalimat pancingan penasaran","hashtags":["#...","#...","#...","#...","#..."]}""" % (
        brief["judul"], brief["genre"], brief["alur"]), 500)
    try:
        text = str(cap["caption"]) + "\n\n" + " ".join(str(h) for h in cap["hashtags"][:6])
    except Exception:
        text = "Ikuti terus ceritanya!\n\n#animasi #cerita #fyp #bersambung"
    with open("caption.txt", "w") as fh:
        fh.write(brief["judul"] + "\n\n" + text)
    notify("📦 Publisher: video dan caption siap, dikirim sebentar lagi.")


if __name__ == "__main__":
    main()
