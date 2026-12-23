# studio.py v3d-3
import os, re, json, math, random, array, wave, subprocess, time, urllib.request, urllib.parse
from PIL import Image, ImageDraw, ImageFont, ImageChops

VERSION = "3d-3"
W, H, FPS, S = 720, 1280, 24, 2
GY = 1010
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
INK = (38, 34, 52)

TOPIC = (os.environ.get("IDEA") or "").strip() or "Why do we dream?"
VLANG = "id" if (os.environ.get("VLANG") or "en").strip().lower() == "id" else "en"
VOICE_KEY = (os.environ.get("VOICE") or "guy").strip().lower()
STAGE = (os.environ.get("STAGE") or "studio").strip().lower()
if STAGE not in ("studio", "lab", "classroom", "space"):
    STAGE = "studio"
THEME_KEY = {"studio": "board", "lab": "board", "classroom": "chalk", "space": "neon"}[STAGE]
_h = ((os.environ.get("HOSTCFG") or "m,suit,2,2,default,1").split(",") + [""] * 6)[:6]
HOSTCFG = {"gender": "f" if _h[0].strip() == "f" else "m",
           "outfit": _h[1].strip() if _h[1].strip() in ("suit", "lab", "hoodie", "explorer") else "suit",
           "skin": int(_h[2]) if _h[2].strip().isdigit() and 1 <= int(_h[2]) <= 4 else 2,
           "hair": int(_h[3]) if _h[3].strip().isdigit() and 1 <= int(_h[3]) <= 4 else 2,
           "style": _h[4].strip() if _h[4].strip() in ("short", "long", "tied", "bob") else ("long" if _h[0].strip() == "f" else "short"),
           "glasses": _h[5].strip() != "0"}
USE_3D = (os.environ.get("USE_3D") or "1").strip() != "0"
try:
    LENGTH = int(os.environ.get("LENGTH") or 45)
except ValueError:
    LENGTH = 45
LENGTH = min(75, max(20, LENGTH))
NSEG = max(4, min(12, round(LENGTH / 5.5)))
MODE = (os.environ.get("MODE") or "full").strip().lower()
PRESET_TITLE = (os.environ.get("TITLE") or "").strip()
PRESET_SCRIPT = [l.strip() for l in (os.environ.get("SCRIPT") or "").split("\n") if l.strip()]
NOTE = (os.environ.get("NOTE") or "").strip().lower()
AVOID = (os.environ.get("AVOID") or "").strip()
NOTE_TEXT = {
    "angle": "Take a completely different angle and structure than any previous version%s." % ((" (previous title: %s)" % AVOID) if AVOID else ""),
    "funny": "Make it funnier and more playful with light humor and fun comparisons, while staying accurate.",
    "simple": "Explain it like the viewer is 12 years old: simpler words, shorter sentences, everyday examples.",
    "detail": "Go deeper with more specific details and concrete examples, but keep it easy to follow.",
}.get(NOTE, "")

VOICES = {
    "guy": ("en-US-GuyNeural", "-6Hz", "-3%"),
    "andrew": ("en-US-AndrewMultilingualNeural", "-4Hz", "-2%"),
    "ryan": ("en-GB-RyanNeural", "-4Hz", "-2%"),
    "ardi": ("id-ID-ArdiNeural", "-8Hz", "-3%"),
}
if VLANG == "id":
    VOICE_KEY = "ardi"
VOICE = VOICES.get(VOICE_KEY, VOICES["guy"])

THEMES = {
    "board": dict(top=(226, 236, 250), bot=(190, 210, 238), floor=(166, 188, 220), panel=(255, 255, 255), edge=(40, 52, 84),
                  text=(30, 40, 70), accent=(255, 128, 60), accent2=(52, 120, 246), shadow=(130, 150, 190), shirt=(52, 120, 246)),
    "chalk": dict(top=(44, 72, 62), bot=(26, 46, 40), floor=(20, 36, 31), panel=(34, 54, 48), edge=(214, 204, 174),
                  text=(246, 245, 232), accent=(255, 222, 110), accent2=(255, 140, 170), shadow=(10, 20, 16), shirt=(255, 140, 170)),
    "neon": dict(top=(24, 18, 56), bot=(46, 24, 82), floor=(18, 12, 42), panel=(32, 28, 70), edge=(90, 230, 255),
                 text=(240, 244, 255), accent=(255, 70, 200), accent2=(90, 230, 255), shadow=(8, 4, 24), shirt=(255, 70, 200)),
    "sunset": dict(top=(255, 208, 162), bot=(250, 150, 150), floor=(214, 124, 124), panel=(255, 248, 236), edge=(120, 60, 100),
                   text=(70, 40, 70), accent=(124, 58, 237), accent2=(236, 72, 153), shadow=(168, 90, 100), shirt=(124, 58, 237)),
}
T = THEMES.get(THEME_KEY, THEMES["board"])

ICONS = ("lightbulb", "brain", "globe", "clock", "atom", "book", "gear", "heart", "rocket", "magnifier",
         "chart", "question", "check", "star")
ACTIONS = ("point", "explain", "think", "surprised", "celebrate")
LNAME = "casual, natural spoken Indonesian" if VLANG == "id" else "natural, conversational English"
SYS = "You are part of an AI educational video studio called Archyierk. Reply ONLY with valid JSON and nothing else."


# =============== alat umum ===============
def notify(text):
    print(text, flush=True)
    tok, cid = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("CHAT_ID")
    if not tok or not cid:
        return
    try:
        data = urllib.parse.urlencode({"chat_id": cid, "text": text}).encode()
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % tok, data, timeout=20)
    except Exception as e:
        print("notify failed:", type(e).__name__)


def parse_json(txt):
    txt = re.sub(r"```(?:json)?", "", txt).strip()
    a, b = txt.find("{"), txt.rfind("}")
    return json.loads(txt[a:b + 1])


AI_ERRORS = []


def _http_err(e):
    code = getattr(e, "code", None)
    return "HTTP %s" % code if code else type(e).__name__


def ask(prompt, tokens=3000):
    """Otak AI: Claude kalau ada key, lalu Gemini (beberapa model, dengan percobaan ulang)."""
    ak = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    gk = os.environ.get("GEMINI_API_KEY", "").strip()
    if not ak and not gk:
        if "no API key is set" not in AI_ERRORS:
            AI_ERRORS.append("no API key is set")
        return None
    if ak:
        for model in ("claude-haiku-5-5", "claude-sonnet-5-5"):
            try:
                body = json.dumps({"model": model, "max_tokens": tokens, "system": SYS,
                                   "messages": [{"role": "user", "content": prompt}]}).encode()
                req = urllib.request.Request("https://api.anthropic.com/v1/messages", body,
                                             {"x-api-key": ak, "anthropic-version": "2023-06-01",
                                              "content-type": "application/json"})
                r = json.load(urllib.request.urlopen(req, timeout=120))
                return parse_json(r["content"][0]["text"])
            except Exception as e:
                AI_ERRORS.append("claude %s: %s" % (model, _http_err(e)))
    if gk:
        safety = [{"category": c, "threshold": "BLOCK_ONLY_HIGH"} for c in (
            "HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]
        for model in ("gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-lite-latest"):
            for attempt in range(3):
                try:
                    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (model, gk)
                    body = json.dumps({"contents": [{"parts": [{"text": SYS + "\n\n" + prompt}]}],
                                       "safetySettings": safety,
                                       "generationConfig": {"responseMimeType": "application/json"}}).encode()
                    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
                    r = json.load(urllib.request.urlopen(req, timeout=120))
                    cands = r.get("candidates") or []
                    if not cands:
                        AI_ERRORS.append("gemini %s: blocked (%s)" % (model, (r.get("promptFeedback") or {}).get("blockReason", "no answer")))
                        break
                    return parse_json(cands[0]["content"]["parts"][0]["text"])
                except Exception as e:
                    code = getattr(e, "code", None)
                    if code in (429, 500, 503) and attempt < 2:
                        time.sleep(6 * (attempt + 1))
                        continue
                    AI_ERRORS.append("gemini %s: %s" % (model, _http_err(e)))
                    break
    return None


def ai_error_text():
    seen, out = set(), []
    for x in AI_ERRORS:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return "; ".join(out[:5]) or "unknown error"


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, timeout=900)


def dur_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", path], capture_output=True, text=True)
    return float(r.stdout.strip())


def silence(path, secs):
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "%.3f" % secs,
         "-c:a", "pcm_s16le", path])


# =============== pelajaran contoh (cadangan) ===============
SAMPLE = {
    "title": "Why Do We Dream?",
    "caption": "Your brain is busier at night than you think. #science #dreams #learnontiktok #psychology #didyouknow",
    "segments": [
        {"text": "You spend roughly six years of your life dreaming, yet nobody fully knows why.", "action": "surprised",
         "aid": {"type": "stat", "number": "6 years", "label": "spent dreaming in a lifetime"}},
        {"text": "Most vivid dreams happen in REM sleep, when your brain is nearly as active as when you're awake.", "action": "explain",
         "aid": {"type": "icon", "icon": "brain", "label": "REM sleep"}},
        {"text": "Scientists have a few big ideas, and the most popular one is that dreams help sort your memories.", "action": "point",
         "aid": {"type": "bullets", "title": "Top theories", "items": ["Memory sorting", "Emotion processing", "Brain maintenance"]}},
        {"text": "While you sleep, your brain replays the day and decides what to keep and what to forget.", "action": "point",
         "aid": {"type": "steps", "items": ["Learn something", "Sleep and replay", "Memory gets stored"]}},
        {"text": "Dreams may also help you process emotions, which could be why stress shows up in them.", "action": "think",
         "aid": {"type": "icon", "icon": "heart", "label": "Emotions"}},
        {"text": "Another idea says dreaming is your brain's nightly cleanup crew at work.", "action": "explain",
         "aid": {"type": "compare", "left": {"title": "Awake", "text": "Brain collects new data"},
                 "right": {"title": "Asleep", "text": "Brain sorts and cleans up"}}},
        {"text": "So the next time you wake up from a strange dream, remember your brain was busy working for you.", "action": "celebrate",
         "aid": {"type": "icon", "icon": "lightbulb", "label": "A busy brain"}},
        {"text": "Follow for more quick science.", "action": "celebrate",
         "aid": {"type": "icon", "icon": "star", "label": "Follow for more"}},
    ],
}


# =============== PEKERJA 0: CREATIVE DIRECTOR ===============
def director(topic):
    p = """You are the Creative Director of an educational short-video studio.
Topic: %s
Audience: curious teens and adults on TikTok. Plan a clear, accurate explainer of about %d seconds in %s.
%s
Return JSON: {"title":"catchy title, max 6 words","hook":"one sentence that creates curiosity","key_points":["3 to 4 accurate key points"],"takeaway":"one sentence"}""" % (
        topic, LENGTH, LNAME, NOTE_TEXT)
    b = ask(p, 1200)
    try:
        return {"title": str(b["title"])[:48], "hook": str(b["hook"]), "key_points": [str(x) for x in b["key_points"]][:5],
                "takeaway": str(b.get("takeaway", "")), "ai": True}
    except Exception:
        return {"title": topic[:48], "hook": topic, "key_points": [], "takeaway": "", "ai": False}


# =============== PEKERJA 1: PENULIS NASKAH ===============
def writer(brief, feedback=""):
    p = """You are the Script Writer for a short educational video, narrated by ONE storyteller voice.
Title: %s
Hook idea: %s
Key points: %s
Takeaway: %s
%s
Write exactly %d narration segments in %s. Rules: each segment max 16 words, spoken style like a smart friend explaining something fascinating (not stiff, not formal, no jargon without explaining it), the first segment is the hook, the last segment is a short takeaway or friendly call to follow. Facts must be accurate and not exaggerated. No emojis, no hashtags, no stage directions.
%s
Return JSON: {"segments":[{"text":"..."}]}""" % (
        brief["title"], brief["hook"], "; ".join(brief["key_points"]), brief["takeaway"], NOTE_TEXT, NSEG, LNAME,
        ("Fix these issues from the QC review: " + feedback) if feedback else "")
    b = ask(p, 2500)
    try:
        segs = [str(s["text"]).strip()[:160] for s in b["segments"] if str(s.get("text", "")).strip()]
        if len(segs) >= 3:
            return segs[:12]
    except Exception:
        pass
    return None


# =============== PEKERJA 2: STORYBOARD ===============
def storyboard(brief, texts):
    listing = "\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(texts))
    p = """You are the Storyboard Artist. For each narration segment choose a visual aid shown on a presentation board and the host's action.
Segments:
%s
Aid types (vary them, do not repeat the same type more than twice in a row):
- {"type":"bullets","title":"max 3 words","items":["max 5 words","..."]} 2 to 4 items
- {"type":"icon","icon":"one of: %s","label":"max 3 words"}
- {"type":"stat","number":"e.g. 70%% or 8 hours or 3x","label":"max 6 words"}
- {"type":"steps","items":["max 5 words","..."]} 2 to 4 items
- {"type":"compare","left":{"title":"max 2 words","text":"max 6 words"},"right":{"title":"max 2 words","text":"max 6 words"}}
Host actions: %s. Write all board text in %s.
Return JSON: {"shots":[{"aid":{...},"action":"..."}]} with exactly %d items in order.""" % (
        listing, ", ".join(ICONS), ", ".join(ACTIONS), LNAME, len(texts))
    b = ask(p, 3000)
    shots = []
    for i, t in enumerate(texts):
        try:
            sh = b["shots"][i]
            aid = clean_aid(sh["aid"])
            act = sh.get("action") if sh.get("action") in ACTIONS else ACTIONS[i % len(ACTIONS)]
        except Exception:
            aid, act = None, ACTIONS[i % len(ACTIONS)]
        if aid is None:
            aid = {"type": "icon", "icon": ICONS[(i * 3) % len(ICONS)], "label": ""}
        shots.append({"text": t, "aid": aid, "action": act})
    return shots


def clean_aid(a):
    t = a.get("type")
    s = lambda v, n: str(v).strip()[:n]
    if t == "bullets":
        items = [s(x, 40) for x in a["items"] if str(x).strip()][:4]
        return {"type": t, "title": s(a.get("title", ""), 24), "items": items} if len(items) >= 2 else None
    if t == "icon":
        return {"type": t, "icon": a.get("icon") if a.get("icon") in ICONS else "star", "label": s(a.get("label", ""), 28)}
    if t == "stat":
        return {"type": t, "number": s(a["number"], 12), "label": s(a.get("label", ""), 44)}
    if t == "steps":
        items = [s(x, 40) for x in a["items"] if str(x).strip()][:4]
        return {"type": t, "items": items} if len(items) >= 2 else None
    if t == "compare":
        l, r = a["left"], a["right"]
        return {"type": t, "left": {"title": s(l["title"], 18), "text": s(l["text"], 48)},
                "right": {"title": s(r["title"], 18), "text": s(r["text"], 48)}}
    return None


# =============== QC (naskah) ===============
def qc_script(brief, texts):
    issues, verify = [], []
    words = sum(len(t.split()) for t in texts)
    if words > NSEG * 20:
        issues.append("script too long, shorten each segment")
    b = ask("""You are a strict fact-checker and quality controller for a short educational video script.
Title: %s
Script: %s
Check factual accuracy, exaggerations, safety for general audiences, and clarity. Return JSON: {"ok":true,"issues":["only real problems"],"verify":["up to 3 specific claims the creator should double-check before posting"]}""" % (
        brief["title"], json.dumps(texts, ensure_ascii=False)), 900)
    try:
        if b.get("ok") is False:
            issues += [str(x) for x in b.get("issues", [])][:3]
        verify = [str(x) for x in b.get("verify", [])][:3]
    except Exception:
        pass
    return issues, verify


# =============== PEKERJA 4: AUDIO ===============
def tts_segment(text, idx):
    mp3, raw, wav = "tmp/s%02d.mp3" % idx, "tmp/s%02d_raw.wav" % idx, "tmp/s%02d.wav" % idx
    voice, pitch, rate = VOICE
    for v, pi, ra in ((voice, pitch, rate), VOICES["guy"] if VLANG == "en" else VOICES["ardi"]):
        for _ in range(2):
            try:
                run(["python", "-m", "edge_tts", "--voice", v, "--pitch=" + pi, "--rate=" + ra,
                     "--text", text, "--write-media", mp3])
                speech = dur_of(mp3)
                total = max(speech + 0.30, 3.0)
                run(["ffmpeg", "-y", "-i", mp3, "-ar", "44100", "-ac", "1", "-af",
                     "adelay=60,apad=whole_dur=%.3f" % total, "-t", "%.3f" % total, "-c:a", "pcm_s16le", wav])
                return wav, speech + 0.06, total, True
            except Exception as e:
                print("tts failed:", v, type(e).__name__)
                time.sleep(2)
    speech = 0.4 * len(text.split()) + 0.4
    total = max(speech + 0.3, 3.0)
    silence(wav, total)
    return wav, speech, total, False


def envelope(wav_path, nframes):
    """Kenyaringan suara per frame video, untuk menggerakkan mulut sesuai suara asli."""
    try:
        with wave.open(wav_path, "rb") as w:
            raw = w.readframes(w.getnframes())
        data = array.array("h")
        data.frombytes(raw[: len(raw) // 2 * 2])
    except Exception:
        return [0.0] * nframes
    step = 44100 / FPS
    vals = []
    for i in range(nframes):
        a, b = int(i * step), int((i + 1) * step)
        seg = data[a:b]
        vals.append(math.sqrt(sum(x * x for x in seg) / len(seg)) if len(seg) else 0.0)
    ref = sorted(vals)[int(len(vals) * 0.92)] if vals else 0
    if ref < 200:
        return [0.0] * nframes
    out, cur = [], 0.0
    for v in vals:
        tgt = min(1.0, v / (ref * 0.9))
        cur += (tgt - cur) * (0.6 if tgt > cur else 0.35)
        out.append(cur)
    return out


# =============== gambar: dasar ===============
_fonts = {}


def F(size):
    k = int(size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(FONT, k)
    return _fonts[k]


def sh(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sc(pts):
    return [(x * S, y * S) for x, y in pts]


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


def eob(x):
    x = min(1.0, max(0.0, x))
    c1 = 1.5
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def eout(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def cel(d, pts, col, lw=3.4, outline=True):
    """Bentuk dengan arsiran: sisi gelap + sisi terang + garis tepi, supaya terasa 3D."""
    p = sc(pts)
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    ext = max(max(xs) - min(xs), max(ys) - min(ys))
    d.polygon(p, fill=sh(col, 0.76))
    cx, cy = sum(xs) / len(p), sum(ys) / len(p)
    k, sft = 0.93, ext * 0.035
    q = [(cx + (x - cx) * k - sft, cy + (y - cy) * k - sft) for x, y in p]
    d.polygon(q, fill=col)
    hl = [(cx + (x - cx) * 0.5 - sft * 3.2, cy + (y - cy) * 0.5 - sft * 3.2) for x, y in p]
    d.polygon(hl, fill=mix(col, (255, 255, 255), 0.16))
    if outline:
        d.line(p + [p[0]], fill=INK, width=max(1, int(lw * S)), joint="curve")


def flat(d, pts, col, lw=3.4):
    p = sc(pts)
    d.polygon(p, fill=col)
    d.line(p + [p[0]], fill=INK, width=max(1, int(lw * S)), joint="curve")


def limb(d, pts, w, col, lw=3.2):
    p = sc(pts)
    wo, wi = (w + 2 * lw) * S, w * S
    d.line(p, fill=INK, width=int(wo), joint="curve")
    for x, y in (p[0], p[-1]):
        d.ellipse([x - wo / 2, y - wo / 2, x + wo / 2, y + wo / 2], fill=INK)
    dk = sh(col, 0.76)
    d.line(p, fill=dk, width=int(wi), joint="curve")
    for x, y in (p[0], p[-1]):
        d.ellipse([x - wi / 2, y - wi / 2, x + wi / 2, y + wi / 2], fill=dk)
    q = [(x - wi * 0.12, y - wi * 0.12) for x, y in p]
    d.line(q, fill=col, width=int(wi * 0.62), joint="curve")
    for x, y in (q[0], q[-1]):
        r = wi * 0.31
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)


# =============== tokoh pembawa acara ===============
HOST = dict(skin=(240, 196, 160), hair=(54, 38, 34), pants=(58, 62, 96))


def pose_target(action, t, tseg, ph, side, hostx, board_c, s, wdir=1, wph=0.0):
    """Target pose. side=+1: tokoh di kiri layar, papan di kanannya."""
    p = {"yaw": 0.3 * side, "tilt": 0.0, "bob": 0.0, "sq": 0.012 * math.sin(t * 2.3 + ph), "hd": 0.0, "eye": 1.0,
         "brow": 0.0, "smile": 0.3, "lx": -66 + 4 * math.sin(t * 1.8 + ph), "ly": -128,
         "rx": 66 + 4 * math.sin(t * 1.8 + ph + 1), "ry": -128, "lp": 0.0, "rp": 0.0,
         "look": 0.4 * side, "lookup": 0.0, "chin": 0.0}
    if action == "explain":
        a = math.sin(t * 3.1 + ph)
        p.update(yaw=0.35 * side, lx=-80, ly=-204 + 16 * a, rx=80, ry=-204 - 16 * a, smile=0.55, look=0.2 * side)
        p["tilt"] = 0.5 * math.sin(t * 1.5 + ph)
    elif action == "point":
        p.update(yaw=0.85 * side, look=1.0 * side, smile=0.45)
        sx, sy = side * 42, -122 - 150 + 16
        tx, ty = (board_c[0] - hostx) / s, (board_c[1] - GY) / s
        vx, vy = tx - sx, ty - sy
        dist = math.hypot(vx, vy) or 1.0
        L = min(168.0, dist * 0.92)
        hx_, hy_ = sx + vx / dist * L, sy + vy / dist * L + 5 * math.sin(t * 4.5 + ph)
        if side > 0:
            p.update(rx=hx_, ry=hy_, rp=1.0, lx=-58, ly=-140)
        else:
            p.update(lx=hx_, ly=hy_, lp=1.0, rx=58, ry=-140)
    elif action == "think":
        p.update(yaw=0.25 * side, chin=1.0, brow=0.8, lookup=1.0, look=0.7 * side, smile=0.0, hd=4, tilt=-0.5)
        p.update(rx=side * 22 + 12, ry=-300, lx=-20, ly=-186)
        if side < 0:
            p.update(lx=side * 22 - 12, ly=-300, rx=20, ry=-186)
    elif action == "surprised":
        p.update(yaw=0.1 * side, lx=-96, ly=-322, rx=96, ry=-322, eye=1.4, brow=1.2, smile=0.0,
                 bob=-26 * max(0.0, math.sin(min(tseg * 7, 3.1416))))
    elif action == "celebrate":
        a = abs(math.sin(t * 7 + ph))
        p.update(yaw=0.0, lx=-92, ly=-300 - 20 * a, rx=92, ry=-300 - 20 * a, smile=1.0, bob=-8 * a, look=0.0)
    elif action == "wave":
        p.update(yaw=0.0, rx=84 + 22 * math.sin(t * 9), ry=-332, lx=-58, ly=-136, smile=1.0, look=0.0)
    elif action == "walk":
        p.update(yaw=0.85 * wdir, look=wdir * 1.0, smile=0.4, lx=-60 + 18 * math.sin(wph), ly=-132,
                 rx=60 - 18 * math.sin(wph), ry=-132, tilt=0.0)
    return p


def draw_host(d, ox, gy, s, P, t, mo, blink):
    yaw = P["yaw"]
    ay = abs(yaw)
    sg = 1 if yaw >= 0 else -1
    Wd = lambda pts: [(ox + x * s, gy + y * s) for x, y in pts]
    skin, hair, pants = HOST["skin"], HOST["hair"], HOST["pants"]
    shirt = T["shirt"]
    sq, bob = P["sq"], P["bob"]
    hip = -122 + bob
    shy = hip - 150 * (1 + sq)
    hy = shy - 80 + P["hd"]
    hx = P["tilt"] * 14 + yaw * 8
    sw = 1 - 0.16 * ay

    def arm(side, hand, pt):
        shoulder = (side * 46 * sw, shy + 16)
        elbow = ((shoulder[0] + hand[0]) / 2 + side * 14, (shoulder[1] + hand[1]) / 2 + 18)
        limb(d, Wd([shoulder, elbow, hand]), 21 * s, shirt)
        if pt > 0.5:
            dx, dy = hand[0] - shoulder[0], hand[1] - shoulder[1]
            n = math.hypot(dx, dy) or 1.0
            limb(d, Wd([hand, (hand[0] + dx / n * 24, hand[1] + dy / n * 24)]), 8 * s, skin, 2.4)
        cel(d, Wd(ell(hand[0], hand[1], 12, 12, 14)), skin, 3.0)

    L = (P["lx"], P["ly"], P["lp"])
    R = (P["rx"], P["ry"], P["rp"])
    far_side = -sg
    # lengan sisi jauh dulu (di belakang badan)
    if far_side < 0:
        arm(-1, (L[0], L[1]), L[2])
    else:
        arm(1, (R[0], R[1]), R[2])
    # kaki
    ph, m = P["walkph"], P["walkm"]
    for sx in (-1, 1):
        a = ph + (0 if sx < 0 else math.pi)
        fx = sx * 22 + math.sin(a) * 28 * m
        fy = -9 - max(0.0, math.cos(a)) * 12 * m
        hipx = sx * 22
        knee = ((hipx + fx) / 2 + sg * (8 * m + 3), (hip + fy) / 2)
        limb(d, Wd([(hipx, hip), knee, (fx, fy)]), 25 * s, pants)
        cel(d, Wd(ell(fx + sg * 9, fy + 3, 24, 11, 16)), (72, 62, 86), 3.0)
    # badan
    torso = smooth([(-52 * sw, shy + 6), (-30 * sw, shy - 4), (30 * sw, shy - 4), (52 * sw, shy + 6),
                    (46 * sw, hip), (0, hip + 8), (-46 * sw, hip)], 1)
    cel(d, Wd(torso), shirt)
    cx0 = yaw * 5
    flat(d, Wd([(cx0 - 15, shy - 3), (cx0, shy + 26), (cx0 + 15, shy - 3)]), (250, 250, 252), 2.6)
    flat(d, Wd([(cx0 - 6, shy + 22), (cx0 + 6, shy + 22), (cx0 + 9, shy + 90), (cx0, shy + 106), (cx0 - 9, shy + 90)]),
         T["accent"], 2.6)
    # lengan sisi dekat
    if far_side < 0:
        arm(1, (R[0], R[1]), R[2])
    else:
        arm(-1, (L[0], L[1]), L[2])
    # leher + telinga + kepala
    limb(d, Wd([(hx * 0.5, shy - 2), (hx * 0.8, hy + 50)]), 26 * s, skin, 3.0)
    hw = 64 * (1 - 0.05 * ay)
    for sx in (-1, 1):
        if sx == sg and ay >= 0.35:
            continue
        cel(d, Wd(ell(hx + sx * (hw + 1), hy + 6, 11, 15, 12)), skin, 3.0)
    cel(d, Wd(ell(hx, hy, hw, 72)), skin, 3.8)
    # rambut
    hs = yaw * 5
    cap = smooth([(hx + hs - 70, hy + 8), (hx + hs - 68, hy - 42), (hx + hs - 44, hy - 80), (hx + hs + 2, hy - 98),
                  (hx + hs + 50, hy - 82), (hx + hs + 70, hy - 40), (hx + hs + 72, hy + 8), (hx + hs + 58, hy - 26),
                  (hx + hs + 34, hy - 48), (hx + hs + 6, hy - 36), (hx + hs - 18, hy - 54), (hx + hs - 44, hy - 40),
                  (hx + hs - 58, hy - 20)], 1)
    cel(d, Wd(cap), hair, 3.4)
    # wajah
    fx = hx + yaw * 24
    ey = hy - 2
    eye = P["eye"]
    for side_, near in ((sg, True), (-sg, False)):
        ex = fx + side_ * (29 * (1 - 0.12 * ay) if near else (27 - 12 * ay))
        w = 15 * eye * (1.0 if near else (1 - 0.42 * ay))
        if blink:
            d.line(sc(Wd([(ex - w, ey), (ex + w, ey)])), fill=INK, width=int(4 * s * S))
        else:
            cel(d, Wd(ell(ex, ey, w, 17 * eye, 16)), (255, 255, 255), 2.4)
            px = ex + P["look"] * 5 * (1 if near else 0.7) + yaw * 3
            py = ey + 1 - P["lookup"] * 6
            d.polygon(sc(Wd(ell(px, py, w * 0.44, 7.6 * eye, 12))), fill=INK)
            d.polygon(sc(Wd(ell(px - 2.5, py - 3, 2.2, 2.2, 8))), fill=(255, 255, 255))
        dirc = 1 if fx > ex else -1
        by = ey - 27 * eye - 6
        d.line(sc(Wd([(ex - dirc * w * 0.9, by + 4 * P["brow"]), (ex + dirc * w * 0.9, by - 10 * P["brow"])])),
               fill=sh(hair, 0.9), width=int(5.5 * s * S))
        gx, gw = ex, w + 9
        pts = Wd(ell(gx, ey, gw, 17 * eye + 8, 22))
        d.line([(x * S, y * S) for x, y in pts] + [(pts[0][0] * S, pts[0][1] * S)],
               fill=INK, width=int(3.2 * s * S))
    nx = fx + sg * (6 + 8 * ay)
    d.line([(x * S, y * S) for x, y in Wd([(nx - 3, hy + 6), (nx + sg * (5 + 9 * ay), hy + 22), (nx - 2, hy + 24)])],
           fill=INK, width=int(2.8 * s * S), joint="curve")
    mx, mw = fx * 0.9 + hx * 0.1, 1 - 0.28 * ay
    my = hy + 42
    sm = P["smile"]
    o = min(1.0, mo)
    if o > 0.1:
        rx, ry = (12 + 5 * max(0.0, sm)) * mw, 3 + 16 * o
        cel(d, Wd(ell(mx, my + ry * 0.4, rx, ry, 18)), (130, 44, 60), 2.6)
        if o > 0.4:
            d.polygon([(x * S, y * S) for x, y in Wd(ell(mx, my + ry * 0.9, rx * 0.55, ry * 0.4, 12))], fill=(236, 120, 130))
    else:
        pts = [(mx + x * mw, my + sm * 9 * (1 - (x / 16.0) ** 2)) for x in range(-16, 17, 4)]
        d.line([(x * S, y * S) for x, y in Wd(pts)], fill=INK, width=int(3.6 * s * S), joint="curve")
    # tangan di dagu (pose berpikir) digambar ulang di depan wajah
    if P["chin"] > 0.5:
        hand = (P["rx"], P["ry"]) if P["rx"] > 0 and abs(P["ry"] + 300) < 40 else (P["lx"], P["ly"])
        cel(d, Wd(ell(hand[0], hand[1], 12, 12, 14)), skin, 3.0)


# =============== papan edukasi ===============
PW, PH = 648, 470
BOARD_C = (360, 160 + PH / 2)


def tx(d, xy, text, size, fill, anchor="la", stroke=0, stroke_fill=None):
    d.text((xy[0] * S, xy[1] * S), text, font=F(size * S), fill=fill, anchor=anchor,
           stroke_width=int(stroke * S), stroke_fill=stroke_fill)


def wrap(text, size, maxw):
    f = F(size * S)
    lines, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if f.getlength(test) <= maxw * S:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_font(text, size, maxw, minsize=22):
    while size > minsize and F(size * S).getlength(text) > maxw * S:
        size -= 3
    return size


def col(c, a):
    return (c[0], c[1], c[2], int(255 * max(0.0, min(1.0, a))))


def rrect(d, box, fill, outline=None, width=0, r=24):
    d.rounded_rectangle([box[0] * S, box[1] * S, box[2] * S, box[3] * S], radius=r * S, fill=fill,
                        outline=outline, width=int(width * S))


def icon(d, name, cx, cy, r, tt):
    u = r / 100.0
    X = lambda x: cx + x * u
    Y = lambda y: cy + y * u
    a, b = T["accent"], T["accent2"]
    ew = max(2.0, 4.2 * u)

    def circ(x, y, rad, fill, w=1):
        d.ellipse([X(x - rad) * S, Y(y - rad) * S, X(x + rad) * S, Y(y + rad) * S], fill=fill, outline=INK,
                  width=int(ew * S * w))

    def poly(pts, fill, w=1):
        p = [(X(x) * S, Y(y) * S) for x, y in pts]
        d.polygon(p, fill=fill)
        d.line(p + [p[0]], fill=INK, width=int(ew * S * w), joint="curve")

    def line(pts, w=5, colr=INK):
        d.line([(X(x) * S, Y(y) * S) for x, y in pts], fill=colr, width=int(w * u * S), joint="curve")

    if name == "lightbulb":
        for i in range(7):
            ang = -math.pi + i * math.pi / 6
            k = 1 + 0.12 * math.sin(tt * 6 + i)
            line([(math.cos(ang) * 78, -22 + math.sin(ang) * 78), (math.cos(ang) * 98 * k, -22 + math.sin(ang) * 98 * k)], 7, a)
        circ(0, -22, 54, (255, 216, 84))
        poly([(-24, 28), (24, 28), (22, 70), (-22, 70)], (170, 172, 196))
        line([(-22, 44), (22, 44)], 4)
        line([(-14, -10), (0, 24), (14, -10)], 5)
    elif name == "brain":
        circ(-28, -10, 46, (255, 170, 196))
        circ(28, -10, 46, (255, 170, 196))
        circ(0, 26, 40, (255, 170, 196))
        line([(-30, -40), (-10, -20), (-34, 0)], 5)
        line([(30, -44), (12, -22), (34, 2)], 5)
        line([(-14, 16), (0, 30), (16, 18)], 5)
    elif name == "globe":
        circ(0, 0, 74, (84, 160, 240))
        poly([(-40, -30), (-10, -48), (4, -20), (-20, 6), (-44, -2)], (96, 200, 120), 0.7)
        poly([(14, 4), (46, -6), (54, 30), (28, 50), (10, 30)], (96, 200, 120), 0.7)
        d.ellipse([X(-30) * S, Y(-74) * S, X(30) * S, Y(74) * S], outline=INK, width=int(ew * 0.8 * S))
        line([(-74, 0), (74, 0)], 4)
    elif name == "clock":
        circ(0, 0, 74, (255, 255, 255))
        for i in range(12):
            ang = i * math.pi / 6
            line([(math.cos(ang) * 58, math.sin(ang) * 58), (math.cos(ang) * 68, math.sin(ang) * 68)], 5)
        ma, ha = tt * 2.4 - math.pi / 2, tt * 0.2 - math.pi / 2
        line([(0, 0), (math.cos(ma) * 54, math.sin(ma) * 54)], 6, a)
        line([(0, 0), (math.cos(ha) * 34, math.sin(ha) * 34)], 8, INK)
        circ(0, 0, 7, INK)
    elif name == "atom":
        for k in range(3):
            ang = k * math.pi / 3
            pts = []
            for i in range(40):
                th = 6.2832 * i / 40
                x, y = 78 * math.cos(th), 28 * math.sin(th)
                pts.append((x * math.cos(ang) - y * math.sin(ang), x * math.sin(ang) + y * math.cos(ang)))
            line(pts + [pts[0]], 5, b)
            th = tt * 3 + k * 2
            x, y = 78 * math.cos(th), 28 * math.sin(th)
            circ(x * math.cos(ang) - y * math.sin(ang), x * math.sin(ang) + y * math.cos(ang), 9, a, 0.7)
        circ(0, 0, 16, a)
    elif name == "book":
        poly([(-84, -44), (-4, -34), (-4, 60), (-84, 50)], (255, 255, 255))
        poly([(84, -44), (4, -34), (4, 60), (84, 50)], (255, 255, 255))
        poly([(-90, 50), (0, 66), (90, 50), (90, 64), (0, 80), (-90, 64)], a)
        for i in range(3):
            line([(-70, -16 + i * 18), (-20, -10 + i * 18)], 4)
            line([(70, -16 + i * 18), (20, -10 + i * 18)], 4)
    elif name == "gear":
        pts = []
        for i in range(16):
            ang = i * math.pi / 8 + tt * 0.8
            rr_ = 78 if i % 2 == 0 else 58
            pts.append((rr_ * math.cos(ang), rr_ * math.sin(ang)))
        poly(pts, (150, 160, 190))
        circ(0, 0, 26, T["panel"])
    elif name == "heart":
        k = 1 + 0.07 * math.sin(tt * 7)
        pts = []
        for i in range(48):
            th = 6.2832 * i / 48
            pts.append((16 * math.sin(th) ** 3 * 4.8 * k, -(13 * math.cos(th) - 5 * math.cos(2 * th) - 2 * math.cos(3 * th) - math.cos(4 * th)) * 4.8 * k + 8))
        poly(pts, (255, 84, 110))
        line([(-34, -26), (-20, -40)], 7, (255, 255, 255))
    elif name == "rocket":
        fl = 18 * (1 + 0.3 * math.sin(tt * 22))
        poly([(-18, 56), (0, 56 + 40 + fl), (18, 56)], (255, 170, 60))
        poly([(0, -90), (30, -30), (30, 56), (-30, 56), (-30, -30)], (240, 244, 252))
        poly([(-30, 10), (-58, 56), (-30, 56)], a)
        poly([(30, 10), (58, 56), (30, 56)], a)
        circ(0, -20, 15, (130, 200, 255))
    elif name == "magnifier":
        line([(30, 30), (78, 78)], 20, (120, 80, 60))
        circ(-12, -12, 54, (200, 232, 255))
        line([(-40, -24), (-26, -40)], 7, (255, 255, 255))
    elif name == "chart":
        base = 70
        for i, hgt in enumerate((40, 80, 120, 160)):
            hh = hgt * min(1.0, tt * 2.2 - i * 0.25 + 0.1) if tt * 2.2 - i * 0.25 + 0.1 > 0 else 0
            poly([(-80 + i * 42, base), (-80 + i * 42, base - hh), (-46 + i * 42, base - hh), (-46 + i * 42, base)],
                 a if i % 2 == 0 else b)
        line([(-92, base), (92, base)], 6)
    elif name == "question":
        circ(0, 0, 76, b)
        d.text((X(0) * S, Y(6) * S), "?", font=F(int(150 * u) * S), fill=(255, 255, 255), anchor="mm",
               stroke_width=int(5 * u * S), stroke_fill=INK)
    elif name == "check":
        circ(0, 0, 76, (92, 200, 120))
        line([(-34, 2), (-8, 30), (38, -26)], 16, (255, 255, 255))
    else:  # star
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5 + math.sin(tt * 3) * 0.08
            rr_ = 84 if i % 2 == 0 else 38
            pts.append((rr_ * math.cos(ang), rr_ * math.sin(ang)))
        poly(pts, (255, 214, 70))


def panel(aid, tp, dur):
    img = Image.new("RGBA", (PW * S, PH * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rrect(d, [10, 14, PW - 2, PH - 2], col(T["shadow"], 0.45), r=34)
    rrect(d, [0, 0, PW - 14, PH - 14], T["panel"], T["edge"], 6, 34)
    W2, H2 = PW - 14, PH - 14
    ink, acc, acc2 = T["text"], T["accent"], T["accent2"]
    ty = aid["type"]
    if ty == "bullets":
        tx(d, (40, 30), aid["title"].upper(), fit_font(aid["title"].upper(), 44, W2 - 80), acc)
        d.rectangle([40 * S, 92 * S, 190 * S, 99 * S], fill=acc2)
        n = len(aid["items"])
        for i, it in enumerate(aid["items"]):
            r = eout((tp - (0.3 + i * dur * 0.55 / n)) / 0.35)
            if r <= 0:
                continue
            y = 124 + i * (300 / n)
            xo = (1 - r) * 40
            lines = wrap(it, 34, W2 - 130)[:2]
            sz = 34 if len(lines) == 1 else 28
            lines = wrap(it, sz, W2 - 130)[:2]
            d.ellipse([(48 + xo) * S, (y + 8) * S, (82 + xo) * S, (y + 42) * S], fill=col(acc2, r), outline=col(INK, r), width=3 * S)
            for j, ln in enumerate(lines):
                tx(d, (104 + xo, y + 4 + j * 38), ln, sz, col(ink, r))
    elif ty == "icon":
        k = eob(tp / 0.5)
        cy = 205
        d.ellipse([(W2 / 2 - 150 * k) * S, (cy - 150 * k) * S, (W2 / 2 + 150 * k) * S, (cy + 150 * k) * S],
                  fill=col(mix(T["panel"], acc, 0.18), 1))
        icon(d, aid["icon"], W2 / 2, cy, 112 * k, tp)
        if aid["label"]:
            lab = aid["label"].upper()
            tx(d, (W2 / 2, 392), lab, fit_font(lab, 50, W2 - 60), ink, "mm")
    elif ty == "stat":
        num = aid["number"]
        m = re.match(r"^([\d][\d,\.]*)(.*)$", num)
        shown = num
        if m:
            try:
                val = float(m.group(1).replace(",", ""))
                prog = eout(tp / 0.9)
                cur = val * prog
                txt = ("%d" % round(cur)) if val == int(val) else ("%.1f" % cur)
                shown = txt + m.group(2)
            except ValueError:
                pass
        k = eob(tp / 0.45)
        sz = fit_font(num, 170, W2 - 70, 60)
        tx(d, (W2 / 2, 170), shown, int(sz * (0.7 + 0.3 * k)), acc, "mm", 6, INK if T is not THEMES["chalk"] else (20, 30, 26))
        d.rectangle([(W2 / 2 - 120) * S, 262 * S, (W2 / 2 + 120) * S, 270 * S], fill=acc2)
        for j, ln in enumerate(wrap(aid["label"], 38, W2 - 80)[:3]):
            tx(d, (W2 / 2, 310 + j * 48), ln, 38, ink, "mm")
    elif ty == "steps":
        n = len(aid["items"])
        gap = 330 / n
        for i, it in enumerate(aid["items"]):
            r = eout((tp - (0.3 + i * dur * 0.55 / n)) / 0.35)
            y = 64 + i * gap + 30
            if i < n - 1:
                d.line([(70 * S, (y + 30) * S), (70 * S, (y + gap - 30) * S)], fill=col(acc2, min(1.0, r)), width=6 * S)
            if r <= 0:
                continue
            d.ellipse([40 * S, (y - 30) * S, 100 * S, (y + 30) * S], fill=col(acc, r), outline=col(INK, r), width=4 * S)
            tx(d, (70, y), str(i + 1), 36, col((255, 255, 255), r), "mm")
            lines = wrap(it, 34, W2 - 190)[:2]
            sz = 34 if len(lines) == 1 else 28
            lines = wrap(it, sz, W2 - 190)[:2]
            for j, ln in enumerate(lines):
                tx(d, (126 + (1 - r) * 40, y - (len(lines) * 17) + j * 36 + 6), ln, sz, col(ink, r))
    elif ty == "compare":
        cw = (W2 - 90) / 2
        for side_, key, cc in ((0, "left", acc2), (1, "right", acc)):
            x0 = 30 + side_ * (cw + 30)
            r = eout((tp - (0.25 + side_ * dur * 0.3)) / 0.4)
            if r <= 0:
                continue
            yo = (1 - r) * 30
            rrect(d, [x0, 50 + yo, x0 + cw, 400 + yo], col(mix(T["panel"], cc, 0.12), r), col(cc, r), 5, 26)
            rrect(d, [x0, 50 + yo, x0 + cw, 120 + yo], col(cc, r), None, 0, 26)
            t_ = aid[key]["title"].upper()
            tx(d, (x0 + cw / 2, 85 + yo), t_, fit_font(t_, 36, cw - 20), col((255, 255, 255), r), "mm")
            for j, ln in enumerate(wrap(aid[key]["text"], 30, cw - 36)[:5]):
                tx(d, (x0 + cw / 2, 170 + yo + j * 40), ln, 30, col(ink, r), "mm")
        d.ellipse([(W2 / 2 - 30) * S, 205 * S, (W2 / 2 + 30) * S, 265 * S], fill=T["panel"], outline=INK, width=4 * S)
        tx(d, (W2 / 2, 235), "VS", 26, INK, "mm")
    return img


# =============== latar ===============
def make_bg():
    img = Image.new("RGB", (W * S, H * S), T["top"])
    d = ImageDraw.Draw(img)
    fy = 940
    for i in range(fy * S):
        d.line([(0, i), (W * S, i)], fill=mix(T["top"], T["bot"], i / (fy * S)))
    rnd = random.Random(7)
    for _ in range(14):
        x, y, r = rnd.randint(0, W), rnd.randint(40, 900), rnd.randint(30, 110)
        c = mix(T["bot"], T["panel"], 0.25)
        d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=c)
    d.rectangle([0, fy * S, W * S, H * S], fill=T["floor"])
    for i in range(8):
        y = fy + 20 + i * i * 4 + i * 20
        d.line([(0, y * S), (W * S, y * S)], fill=sh(T["floor"], 0.9), width=2 * S)
    d.line([(0, fy * S), (W * S, fy * S)], fill=INK, width=4 * S)
    # rak buku kiri dan tanaman kanan
    for side_ in (0, 1):
        x0 = 6 if side_ == 0 else 584
        rrect(d, [x0, 690, x0 + 130, fy], sh(T["panel"], 0.96) if THEME_KEY != "neon" else (44, 38, 90), INK, 4, 10)
        for row in range(3):
            y0 = 700 + row * 78
            xx = x0 + 10
            for k in range(6):
                bw = rnd.randint(12, 20)
                bh = rnd.randint(40, 66)
                c = rnd.choice([T["accent"], T["accent2"], mix(T["accent"], T["accent2"], 0.5), sh(T["accent2"], 0.7)])
                d.rectangle([xx * S, (y0 + 70 - bh) * S, (xx + bw) * S, (y0 + 70) * S], fill=c, outline=INK, width=2 * S)
                xx += bw + 3
    noise = Image.effect_noise((W * S, H * S), 22).point(lambda v: min(255, 248 + (v - 128) // 12)).convert("RGB")
    return ImageChops.multiply(img, noise)


# =============== ANIMATOR 3D (Blender) ===============
import shutil

BLENDER_SCRIPT = r'''import bpy, bmesh, json, math, sys, os, random
from mathutils import Vector, Euler, Quaternion, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:]
CFG = json.load(open(ARGS[0]))
RW, RH = CFG.get("res", [720, 1280])
HOST = CFG.get("host", {})
SET = CFG.get("set", "studio")
R = math.radians


def lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c[:3])


def mat(name, color, rough=0.6, metal=0.0, emit=None, emit_strength=1.0, sss=0.0, alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]

    def setv(k, v):
        try:
            b.inputs[k].default_value = v
        except KeyError:
            pass
    setv("Base Color", (*lin(color), 1))
    setv("Roughness", rough)
    setv("Metallic", metal)
    if sss:
        setv("Subsurface Weight", sss)
        setv("Subsurface Radius", (0.8, 0.4, 0.3))
    if emit:
        setv("Emission Color", (*lin(emit), 1))
        setv("Emission Strength", emit_strength)
    if alpha is not None:
        setv("Alpha", alpha)
        m.blend_method = "BLEND"
        m.shadow_method = "NONE"
    return m


def link(obj, parent=None):
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def pivot(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.02
    link(o, parent)
    o.location = loc
    o.rotation_mode = "XYZ"
    return o


def smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def from_data(name, verts, faces, material, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    link(o, parent)
    o.location, o.rotation_euler, o.scale = loc, rot, scale
    o.data.materials.append(material)
    smooth(o)
    return o


def lathe(name, profile, material, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), sx=1.0, sy=1.0, seg=28, cap_top=True, cap_bot=True):
    """Bentuk putar dari profil (z, radius), dari atas ke bawah. Penampang bisa elips (sx, sy)."""
    verts, faces = [], []
    rings = []
    for (z, r) in profile:
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(len(verts))
            verts.append((math.cos(a) * r * sx, math.sin(a) * r * sy, z))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            k2 = (k + 1) % seg
            faces.append((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
    if cap_top:
        c = len(verts)
        verts.append((0, 0, profile[0][0]))
        for k in range(seg):
            faces.append((c, rings[0][(k + 1) % seg], rings[0][k]))
    if cap_bot:
        c = len(verts)
        verts.append((0, 0, profile[-1][0]))
        for k in range(seg):
            faces.append((c, rings[-1][k], rings[-1][(k + 1) % seg]))
    return from_data(name, verts, faces, material, parent, loc, rot)


def capsule_profile(length, r0, r1, n_cap=7, n_body=5):
    prof = []
    for i in range(n_cap):
        a = math.pi / 2 * (1 - i / n_cap)
        prof.append((r0 * math.sin(a), r0 * math.cos(a) if i else 0.0001))
    for i in range(n_body + 1):
        t = i / n_body
        bulge = 1 + 0.06 * math.sin(math.pi * t)
        prof.append((-length * t, (r0 + (r1 - r0) * t) * bulge))
    for i in range(1, n_cap + 1):
        a = -math.pi / 2 * i / n_cap
        prof.append((-length + r1 * math.sin(a), r1 * math.cos(a) if i < n_cap else 0.0001))
    return prof


def limb(name, length, r0, r1, material, parent, loc=(0, 0, 0), sx=1.0, sy=1.0):
    return lathe(name, capsule_profile(length, r0, r1), material, parent, loc, sx=sx, sy=sy, seg=20, cap_top=False, cap_bot=False)


def ellipsoid(name, loc, sc, material, parent=None, rot=(0, 0, 0), seg=24, rings=12):
    prof = [(math.sin(math.pi / 2 - math.pi * i / rings), max(0.0001, math.cos(math.pi / 2 - math.pi * i / rings))) for i in range(rings + 1)]
    o = lathe(name, prof, material, parent, loc, rot, seg=seg, cap_top=False, cap_bot=False)
    o.scale = sc
    return o


def box(name, loc, size, material, parent=None, rot=(0, 0, 0)):
    x, y, z = size[0] / 2, size[1] / 2, size[2] / 2
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    o = from_data(name, v, f, material, parent, loc, rot)
    for p in o.data.polygons:
        p.use_smooth = False
    return o


def cyl(name, loc, r, h, material, parent=None, rot=(0, 0, 0), seg=24):
    return lathe(name, [(h / 2, r), (-h / 2, r)], material, parent, loc, rot, seg=seg)


# =============== karakter ===============
SKINS = [(247, 214, 186), (233, 190, 150), (198, 145, 104), (141, 94, 66)]
HAIRC = [(30, 26, 28), (86, 56, 38), (214, 176, 98), (150, 64, 40)]
ACCENTS = {"studio": (244, 140, 66), "lab": (40, 150, 220), "classroom": (230, 190, 70), "space": (200, 80, 240)}

FEM = HOST.get("gender", "m") == "f"
OUTFIT = HOST.get("outfit", "suit")
SKIN = SKINS[(int(HOST.get("skin", 2)) - 1) % 4]
HAIR = HAIRC[(int(HOST.get("hair", 2)) - 1) % 4]
HSTYLE = HOST.get("style", "long" if FEM else "short")
GLASSES = bool(HOST.get("glasses", True))
ACC = ACCENTS.get(SET, ACCENTS["studio"])


def head_r(z):
    pts = [(0.125, 0.0), (0.118, 0.045), (0.105, 0.077), (0.085, 0.093), (0.05, 0.097), (0.0, 0.098),
           (-0.04, 0.090), (-0.075, 0.074), (-0.105, 0.052), (-0.122, 0.028), (-0.130, 0.0)]
    for (z0, r0), (z1, r1) in zip(pts, pts[1:]):
        if z1 <= z <= z0:
            t = (z0 - z) / (z0 - z1)
            return r0 + (r1 - r0) * t
    return 0.0


HEAD_SX, HEAD_SY = 0.94, 1.08


def face_y(x, z):
    r = head_r(z)
    inner = max(0.0, (r * HEAD_SX) ** 2 - x * x)
    return -HEAD_SY * math.sqrt(inner) / HEAD_SX


def build_character():
    skin = mat("skin", SKIN, 0.55, sss=0.15)
    hairm = mat("hair", HAIR, 0.45)
    white = mat("white", (245, 245, 247), 0.5)
    dark = mat("dark", (28, 26, 32), 0.4)
    iris = mat("iris", (70, 46, 30) if HOST.get("skin", 2) != 1 else (60, 90, 130), 0.2)
    lipm = mat("lip", (150, 62, 72) if FEM else (126, 56, 62), 0.4)
    mouthm = mat("mouth", (74, 22, 30), 0.5)
    shoe = mat("shoe", (40, 38, 48), 0.4)
    g = 0.94 if FEM else 1.0
    spec = {
        "suit": dict(top=(44, 52, 78) if not FEM else (92, 52, 84), pants=(52, 56, 70), inner=(244, 244, 248)),
        "lab": dict(top=(246, 246, 250), pants=(60, 66, 84), inner=ACC),
        "hoodie": dict(top=ACC, pants=(60, 90, 140), inner=(240, 240, 244)),
        "explorer": dict(top=(150, 130, 84), pants=(110, 96, 70), inner=(236, 232, 220)),
    }.get(OUTFIT, None) or dict(top=(44, 52, 78), pants=(52, 56, 70), inner=(244, 244, 248))
    topm = mat("top", spec["top"], 0.75)
    pantsm = mat("pants", spec["pants"], 0.8)
    innerm = mat("inner", spec["inner"], 0.7)
    accm = mat("accent", ACC, 0.5)

    root = pivot("root")
    P = {"root": root}
    pelvis_z = 0.86
    # pinggul + kaki
    wid = 0.165 if not FEM else 0.178
    lathe("pelvis", [(0.09, wid * 0.8), (0.04, wid), (-0.04, wid * 0.98), (-0.09, wid * 0.7)], pantsm, root, (0, 0, pelvis_z), sx=1.0, sy=0.66, seg=24)
    for s, side in ((-1, "L"), (1, "R")):
        hip = pivot("hip" + side, (s * 0.088, 0, pelvis_z - 0.04), root)
        limb("thigh" + side, 0.41, 0.08 * g, 0.06, pantsm, hip)
        knee = pivot("knee" + side, (0, 0, -0.41), hip)
        limb("shin" + side, 0.39, 0.058, 0.043, pantsm, knee)
        ankle = pivot("ankle" + side, (0, 0, -0.39), knee)
        lathe("shoe" + side, [(0.05, 0.0001), (0.035, 0.05), (-0.0, 0.058), (-0.04, 0.05), (-0.05, 0.03), (-0.052, 0.0001)], shoe, ankle,
              (0, -0.045, -0.045), sx=0.9, sy=2.0, seg=20)
        P["hip" + side], P["knee" + side], P["ankle" + side] = hip, knee, ankle
    # tulang belakang + dada
    spine = pivot("spine", (0, 0, pelvis_z + 0.07), root)
    P["spine"] = spine
    if FEM:
        prof = [(0.60, 0.07), (0.57, 0.14), (0.50, 0.178), (0.40, 0.18), (0.30, 0.14), (0.20, 0.125), (0.10, 0.148), (0.0, 0.17)]
    else:
        prof = [(0.60, 0.07), (0.57, 0.15), (0.50, 0.215), (0.40, 0.212), (0.30, 0.178), (0.20, 0.162), (0.10, 0.17), (0.0, 0.168)]
    chest_mat = topm if OUTFIT != "suit" or True else topm
    lathe("torso", prof, chest_mat, spine, (0, 0, -0.03), sx=1.0, sy=0.62 if not FEM else 0.6, seg=28, cap_top=False, cap_bot=False)
    k = 1.08 if OUTFIT in ("lab", "hoodie") else 1.0
    if OUTFIT == "lab":
        lathe("coat_skirt", [(0.02, 0.17 if not FEM else 0.15), (-0.12, 0.2 if not FEM else 0.18), (-0.34, 0.235 if not FEM else 0.22), (-0.52, 0.25 if not FEM else 0.235)], topm, spine, (0, 0, 0.0), sx=1.0, sy=0.7, seg=28, cap_top=False, cap_bot=False)
        box("lapelL", (-0.045, -0.118, 0.42), (0.05, 0.012, 0.2), topm, spine, rot=(0, R(8), R(0)))
        box("lapelR", (0.045, -0.118, 0.42), (0.05, 0.012, 0.2), topm, spine, rot=(0, R(-8), R(0)))
    if OUTFIT in ("suit", "explorer", "hoodie"):
        skirt_len = 0.24 if OUTFIT != "hoodie" else 0.18
        lathe("jacket_skirt", [(0.0, 0.176 if not FEM else 0.15), (-skirt_len * 0.5, 0.2 if not FEM else 0.185), (-skirt_len, 0.205 if not FEM else 0.19)], topm, spine, (0, 0, -0.03), sx=1.0, sy=0.66, seg=28, cap_top=False, cap_bot=False)
    if OUTFIT == "suit":
        flat = from_data("shirtV", [(-0.05, -0.121, 0.56), (0.05, -0.121, 0.56), (0.0, -0.131, 0.36)], [(0, 1, 2)], innerm, spine)
        tie = from_data("tie", [(-0.014, -0.134, 0.54), (0.014, -0.134, 0.54), (0.02, -0.139, 0.34), (0.0, -0.141, 0.28), (-0.02, -0.139, 0.34)],
                        [(0, 1, 2, 3, 4)], accm, spine)
    if OUTFIT == "hoodie":
        lathe("hood", [(0.07, 0.11), (0.03, 0.15), (-0.04, 0.17), (-0.1, 0.12)], topm, spine, (0, 0.06, 0.62), rot=(R(-20), 0, 0), sx=1.0, sy=0.8, seg=24, cap_top=False, cap_bot=False)
        box("pocket", (0, -0.118, 0.16), (0.24, 0.02, 0.1), topm, spine)
    if OUTFIT == "explorer":
        for sx in (-1, 1):
            box("pocketE", (sx * 0.085, -0.122, 0.34), (0.07, 0.018, 0.07), mat("pk", (120, 104, 64), 0.8), spine)
        box("strap", (0.0, -0.125, 0.40), (0.03, 0.012, 0.4), mat("strap", (90, 74, 46), 0.8), spine, rot=(0, R(25), 0))
    # leher + kepala
    neck = pivot("neck", (0, 0, 0.56), spine)
    limb("neckm", 0.09, 0.06, 0.058, skin, neck, (0, 0, 0.03))
    head = pivot("head", (0, 0, 0.07), neck)
    head.scale = (1.2, 1.2, 1.2)
    P["neck"], P["head"] = neck, head
    root.scale = (1.04, 1.04, 1.04) if not FEM else (0.98, 0.98, 0.98)
    hz = 0.115
    prof = [(0.125, 0.0001), (0.118, 0.045), (0.105, 0.077), (0.085, 0.093), (0.05, 0.097), (0.0, 0.098),
            (-0.04, 0.090), (-0.075, 0.074), (-0.105, 0.052), (-0.122, 0.028), (-0.130, 0.0001)]
    lathe("skull", prof, skin, head, (0, 0, hz), sx=HEAD_SX, sy=HEAD_SY, seg=32, cap_top=False, cap_bot=False)
    for s in (-1, 1):
        ellipsoid("ear", (s * 0.092, 0.004, hz + 0.0), (0.011, 0.02, 0.03), skin, head)
    # rambut
    hairp = [(0.142, 0.0001), (0.134, 0.05), (0.118, 0.085), (0.095, 0.1), (0.06, 0.108), (0.025, 0.108), (-0.005, 0.104)]
    lathe("hair_cap", hairp, hairm, head, (0, 0.006, hz), rot=(R(-14), 0, 0), sx=0.99, sy=1.1, seg=32, cap_top=False, cap_bot=False)
    if HSTYLE == "short" and not FEM:
        lathe("fringe", [(0.02, 0.0001), (0.0, 0.07), (-0.03, 0.09), (-0.05, 0.0001)], hairm, head, (0, -0.075, hz + 0.075), rot=(R(80), 0, 0), sx=1.3, sy=0.35, seg=20, cap_top=False, cap_bot=False)
    if HSTYLE in ("long", "bob") or (FEM and HSTYLE == "short"):
        ln = 0.34 if HSTYLE == "long" else 0.13
        lathe("hair_back", [(0.03, 0.098), (-ln * 0.4, 0.11), (-ln, 0.1), (-ln - 0.02, 0.06), (-ln - 0.03, 0.0001)], hairm, head, (0, 0.03, hz - 0.01), sx=1.05, sy=0.92, seg=28, cap_top=False, cap_bot=False)
        for s in (-1, 1):
            ellipsoid("bang", (s * 0.045, -0.088, hz + 0.088), (0.055, 0.03, 0.04), hairm, head, rot=(0, 0, R(s * 20)))
    if HSTYLE == "tied":
        ellipsoid("bun", (0, 0.1, hz + 0.1), (0.05, 0.05, 0.05), hairm, head)
        limb("tail", 0.22, 0.03, 0.012, hairm, head, (0, 0.11, hz + 0.02))
    if OUTFIT == "explorer":
        lathe("cap", [(0.15, 0.0001), (0.14, 0.06), (0.11, 0.105), (0.08, 0.112), (0.06, 0.112)], mat("cap", (96, 80, 50), 0.8), head, (0, 0.004, hz), rot=(R(-8), 0, 0), sx=1.0, sy=1.1, seg=28, cap_top=False, cap_bot=False)
        box("brim", (0, -0.12, hz + 0.065), (0.17, 0.09, 0.012), mat("brim", (80, 66, 42), 0.8), head, rot=(R(10), 0, 0))
    # wajah
    ex, ez = 0.038, hz + 0.012
    eyes = []
    for s in (-1, 1):
        ey = face_y(s * ex, ez - hz) * 1.0 + 0.004
        eb = pivot("eye%d" % s, (s * ex, ey, ez), head)
        ellipsoid("ball", (0, 0, 0), (0.0195, 0.0195, 0.0205), white, eb)
        ir = pivot("irisp%d" % s, (0, 0, 0), eb)
        ellipsoid("iris", (0, -0.0105, 0), (0.0108, 0.006, 0.0112), iris, ir)
        ellipsoid("pupil", (0, -0.0152, 0), (0.0056, 0.003, 0.0058), dark, ir)
        lid = ellipsoid("lid", (0, -0.002, 0), (0.0212, 0.0212, 0.0222), skin, eb)
        lid.hide_render = True
        brow = box("brow", (s * ex, ey - 0.0, ez + 0.036), (0.046, 0.008, 0.009), hairm, head)
        eyes.append((s, eb, ir, lid, brow))
        if GLASSES:
            rim = lathe("rim", [(0.0015, 0.0285), (-0.0015, 0.0285), (-0.0015, 0.0265), (0.0015, 0.0265)], dark, eb, (0, -0.016, 0), rot=(R(90), 0, 0), seg=24, cap_top=False, cap_bot=False)
    if GLASSES:
        box("bridge", (0, face_y(0, ez - hz) - 0.012, ez), (0.02, 0.004, 0.004), dark, head)
        for s in (-1, 1):
            box("temple", (s * 0.092, -0.04, ez), (0.004, 0.17, 0.004), dark, head)
    P["eyes"] = eyes
    ellipsoid("nose", (0, face_y(0, -0.03) - 0.006, hz - 0.03), (0.0115, 0.016, 0.02), skin, head)
    # mulut dengan shape key
    N = 18
    rx = 0.027
    verts = [(0, 0, 0)] + [(rx * math.cos(2 * math.pi * k / N), 0, 0.0025 * math.sin(2 * math.pi * k / N)) for k in range(N)]
    faces = [(0, 1 + k, 1 + (k + 1) % N) for k in range(N)]
    me = bpy.data.meshes.new("mouth")
    me.from_pydata(verts, [], faces)
    mo = bpy.data.objects.new("mouth", me)
    link(mo, head)
    mo.location = (0, face_y(0, -0.066) - 0.0035, hz - 0.066)
    mo.data.materials.append(mouthm if True else lipm)
    mo.shape_key_add(name="Basis")
    ko = mo.shape_key_add(name="open")
    ks = mo.shape_key_add(name="smile")
    for i, v in enumerate(verts):
        x, z = v[0], v[2]
        if i > 0 and z < 0:
            ko.data[i].co = (x, 0, z - 0.017 * (1 - (x / rx) ** 2) ** 0.5 * (1 if abs(x) < rx else 0))
        elif i > 0:
            ko.data[i].co = (x, 0, z + 0.003)
        else:
            ko.data[i].co = (0, 0, -0.004)
        ks.data[i].co = (x, 0, z + (0.012 * (abs(x) / rx) ** 2 - 0.004 * (1 - (x / rx) ** 2)) if i > 0 else -0.002)
    P["mouth"] = mo
    lipring = None
    # lengan
    for s, side in ((-1, "A"), (1, "B")):
        sh = pivot("sh" + side, (s * 0.205 * (0.9 if FEM else 1.0), 0, 0.52), spine)
        ellipsoid("shoulder", (0, 0, 0), (0.066, 0.066, 0.066), topm, sh)
        limb("uarm" + side, 0.3, 0.056 * g, 0.046, topm, sh)
        el = pivot("el" + side, (0, 0, -0.3), sh)
        limb("farm" + side, 0.27, 0.046, 0.036, topm, el)
        wr = pivot("wr" + side, (0, 0, -0.27), el)
        lathe("hand" + side, [(0.02, 0.0001), (0.0, 0.026), (-0.04, 0.03), (-0.085, 0.022), (-0.105, 0.0001)], skin, wr, (0, 0, 0), sx=0.7, sy=1.0, seg=16, cap_top=False, cap_bot=False)
        ellipsoid("thumb", (s * -0.02, -0.012, -0.04), (0.009, 0.012, 0.024), skin, wr, rot=(0, R(s * 15), 0))
        fing = limb("finger" + side, 0.07, 0.009, 0.007, skin, wr, (0, -0.0, -0.09))
        fing.hide_render = True
        P["sh" + side], P["el" + side], P["wr" + side], P["finger" + side] = sh, el, wr, fing
    return P


# =============== set latar ===============
def build_set(kind):
    A = ACC
    wall_c = {"studio": (44, 50, 64), "lab": (150, 176, 200), "classroom": (210, 196, 160), "space": (16, 18, 40)}[kind]
    floor_c = {"studio": (112, 94, 84), "lab": (96, 110, 130), "classroom": (150, 112, 78), "space": (34, 38, 70)}[kind]
    wallm = mat("wall", wall_c, 0.9)
    floorm = mat("floor", floor_c, 0.35 if kind != "classroom" else 0.6)
    box("floor", (0, 1.5, -0.05), (14, 12, 0.1), floorm)
    box("wall", (0, 3.05, 3.0), (14, 0.1, 8), wallm)
    box("wallL", (-3.0, 0.5, 3.0), (0.1, 8, 8), wallm)
    box("wallR", (3.0, 0.5, 3.0), (0.1, 8, 8), wallm)
    box("ceil", (0, 1.5, 6.6), (14, 12, 0.1), wallm)
    glow = mat("glow", A, 0.3, emit=A, emit_strength=6.0)
    if kind == "studio":
        for i in range(9):
            box("slat", (-1.2 + i * 0.3, 2.98, 1.9), (0.05, 0.04, 3.8), mat("slat", (70, 78, 96), 0.7))
        box("ledbase", (0, 2.96, 0.05), (6, 0.04, 0.05), glow)
        # rak buku
        sh = mat("shelf", (96, 70, 52), 0.7)
        box("shelfbody", (-1.62, 2.7, 0.7), (0.9, 0.5, 1.4), sh)
        rnd = random.Random(3)
        for r_ in range(3):
            x = -2.0
            for _ in range(7):
                w = rnd.uniform(0.04, 0.07)
                c = rnd.choice([(220, 90, 70), (70, 140, 220), (240, 200, 80), (110, 190, 130), ACC])
                box("book", (x + w / 2, 2.5, 0.3 + r_ * 0.42 + 0.14), (w, 0.2, rnd.uniform(0.22, 0.32)), mat("bk", c, 0.6))
                x += w + 0.01
        # tanaman + lampu
        cyl("pot", (1.55, 2.5, 0.2), 0.16, 0.4, mat("pot", (210, 120, 80), 0.6))
        for k in range(7):
            a = k * 0.9
            ellipsoid("leaf", (1.55 + 0.12 * math.cos(a), 2.5 + 0.1 * math.sin(a), 0.65 + 0.1 * k), (0.07, 0.04, 0.24), mat("leaf", (60, 150, 90), 0.6), rot=(0, R(25 * math.cos(a)), R(a * 50)))
        cyl("lampstem", (-2.2, 2.4, 0.9), 0.015, 1.8, mat("metal", (40, 40, 44), 0.3, 0.8))
        ellipsoid("lampshade", (-2.2, 2.4, 1.85), (0.16, 0.16, 0.12), mat("shade", (255, 230, 170), 0.5, emit=(255, 214, 140), emit_strength=3.0))
    elif kind == "lab":
        tile = bpy.data.materials.new("tiles")
        tile.use_nodes = True
        nt = tile.node_tree
        br = nt.nodes.new("ShaderNodeTexBrick")
        br.inputs["Color1"].default_value = (0.9, 0.93, 0.95, 1)
        br.inputs["Color2"].default_value = (0.82, 0.86, 0.9, 1)
        br.inputs["Mortar"].default_value = (0.6, 0.66, 0.72, 1)
        br.inputs["Scale"].default_value = 6.0
        br.inputs["Mortar Size"].default_value = 0.015
        br.inputs["Row Height"].default_value = 0.5
        nt.links.new(br.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
        nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.35
        tw = box("tilewall", (0, 2.99, 1.2), (14, 0.02, 2.4), tile)
        bm = bmesh.new()
        bm.from_mesh(tw.data)
        uv = bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            for l in f.loops:
                l[uv].uv = (l.vert.co.x * 0.3 + 0.5, l.vert.co.z * 0.3 + 0.5)
        bm.to_mesh(tw.data)
        bm.free()
        bench = mat("bench", (240, 242, 246), 0.3)
        box("bench", (1.2, 2.55, 0.46), (1.5, 0.7, 0.92), bench)
        box("benchtop", (1.2, 2.55, 0.94), (1.56, 0.76, 0.04), mat("top", (50, 60, 76), 0.3))
        glass = mat("glass", (180, 220, 240), 0.05, alpha=0.35)
        for i, c in enumerate(((220, 80, 80), (80, 200, 120), (80, 140, 240))):
            cyl("beaker", (0.8 + i * 0.28, 2.5, 1.06), 0.07, 0.2, glass)
            cyl("liquid", (0.8 + i * 0.28, 2.5, 1.03), 0.062, 0.12, mat("liq", c, 0.2, emit=c, emit_strength=0.6))
        ellipsoid("flask", (1.95, 2.5, 1.07), (0.09, 0.09, 0.09), glass)
        cyl("flaskneck", (1.95, 2.5, 1.2), 0.03, 0.14, glass)
        box("cab", (-1.8, 2.8, 1.6), (0.9, 0.3, 1.2), mat("cab", (200, 210, 224), 0.5))
        box("led", (0, 2.96, 2.4), (6, 0.04, 0.04), glow)
    elif kind == "classroom":
        box("chalkboard", (-1.55, 2.98, 1.5), (1.5, 0.04, 1.0), mat("cb", (44, 84, 66), 0.9))
        box("cbframe", (-1.55, 2.99, 1.5), (1.6, 0.03, 1.1), mat("cbf", (120, 84, 52), 0.6))
        cyl("clock", (1.6, 2.95, 3.5), 0.22, 0.04, mat("clk", (250, 250, 250), 0.4), rot=(R(90), 0, 0))
        for i in range(3):
            box("desk", (-1.2 + i * 1.2, 1.7, 0.4), (0.9, 0.5, 0.05), mat("dk", (190, 150, 100), 0.6))
            box("dleg", (-1.2 + i * 1.2, 1.7, 0.2), (0.7, 0.4, 0.38), mat("dl", (120, 120, 130), 0.5, 0.6))
        box("win", (2.9, 1.0, 2.2), (0.04, 1.8, 1.6), mat("win", (255, 244, 210), 0.3, emit=(255, 244, 210), emit_strength=2.2))
    else:
        for i in range(160):
            x, y, z = random.uniform(-6, 6), 3.0, random.uniform(0.3, 7)
            ellipsoid("star", (x, y - 0.02, z), (0.012, 0.012, 0.012), mat("st", (255, 255, 240), 0.2, emit=(255, 255, 240), emit_strength=8.0))
        ellipsoid("planet", (1.75, 3.02, 4.2), (0.75, 0.05, 0.75), mat("pl", (60, 90, 190), 0.6, emit=(40, 70, 160), emit_strength=0.9))
        ellipsoid("planet2", (-1.75, 3.02, 4.5), (0.3, 0.05, 0.3), mat("pl2", (230, 120, 90), 0.6, emit=(200, 90, 60), emit_strength=0.8))
        box("rail", (0, 2.9, 0.05), (6, 0.05, 0.05), glow)
        for i in range(5):
            box("panelbox", (-2.0 + i * 0.5, 2.6, 0.5), (0.4, 0.3, 1.0), mat("pb", (50, 56, 96), 0.4, 0.6))
            box("panelglow", (-2.0 + i * 0.5, 2.44, 0.8), (0.3, 0.02, 0.3), glow)
        box("led", (0, 2.96, 2.4), (6, 0.04, 0.04), glow)


def build_lights():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    amb = {"studio": (0.32, 0.30, 0.34), "lab": (0.32, 0.36, 0.42), "classroom": (0.36, 0.32, 0.26), "space": (0.05, 0.06, 0.12)}[SET]
    mult = {"studio": 1.0, "lab": 0.62, "classroom": 0.8, "space": 1.0}[SET]
    bg.inputs["Color"].default_value = (*amb, 1)
    bg.inputs["Strength"].default_value = 1.0

    def area(name, loc, target, energy, size, color, shadow=False):
        d = bpy.data.lights.new(name, "AREA")
        d.use_shadow = shadow
        d.energy, d.size, d.color = energy * mult, size, color
        d.shadow_soft_size = size
        o = bpy.data.objects.new(name, d)
        link(o)
        o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return o
    key = {"studio": (1.0, 0.92, 0.82), "lab": (0.95, 0.98, 1.0), "classroom": (1.0, 0.94, 0.8), "space": (0.7, 0.75, 1.0)}[SET]
    rim = tuple(v / 255.0 for v in ACC)
    area("key", (-2.2, -2.4, 3.3), (0, 0.9, 1.0), 560, 3.0, key, True)
    area("fill", (2.4, -2.2, 2.0), (0, 0.9, 1.0), 180, 3.0, (0.85, 0.9, 1.0))
    area("rim", (0.9, 2.2, 3.0), (0, 0.9, 1.3), 300, 1.5, (1.0, 1.0, 1.0) if SET != "space" else rim)
    area("rimL", (-2.0, 2.0, 2.4), (0, 0.9, 1.3), 160, 1.2, rim)
    area("screenfill", (0, 1.4, 4.2), (0, 3.0, 3.2), 70, 3.0, (1, 1, 1))


def build_screen():
    m = bpy.data.materials.new("screen")
    m.use_nodes = True
    m.blend_method = "BLEND"
    m.shadow_method = "NONE"
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    tex = nt.nodes.new("ShaderNodeTexImage")
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em.inputs["Strength"].default_value = 2.1
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mx.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
    nt.links.new(em.outputs["Emission"], mx.inputs[2])
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    PWm, PHm = 3.0, 3.0 * 470 / 648
    v = [(-PWm / 2, 0, -PHm / 2), (PWm / 2, 0, -PHm / 2), (PWm / 2, 0, PHm / 2), (-PWm / 2, 0, PHm / 2)]
    me = bpy.data.meshes.new("screen")
    me.from_pydata(v, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    o = bpy.data.objects.new("screen", me)
    link(o)
    o.data.materials.append(m)
    o.location = (0, 2.92, 3.0)
    o.rotation_euler = (0, 0, 0)
    # bingkai gelap di belakang layar
    box("bezel", (0, 2.99, 3.0), (PWm * 1.04, 0.05, PHm * 1.06), mat("bezel", (20, 22, 30), 0.4))
    return o, tex


def lookat(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup_render():
    sc = bpy.context.scene
    want = CFG.get("engine", "EEVEE")
    chain = {"EEVEE": ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"), "CYCLES": ("CYCLES",), "WORKBENCH": ("BLENDER_WORKBENCH",)}[want]
    for eng in chain:
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    print("B3D_ENGINE", sc.render.engine, flush=True)
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = max(4, CFG.get("samples", 8))
        sc.cycles.device = "CPU"
        try:
            sc.cycles.use_denoising = False
        except Exception:
            pass
        sc.cycles.max_bounces = 3
        sc.cycles.use_adaptive_sampling = True
    sc.render.resolution_x, sc.render.resolution_y = RW, RH
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 93
    ev = sc.eevee
    ev.taa_render_samples = CFG.get("samples", 8)
    for k, v in (("use_gtao", CFG.get("gtao", True)), ("gtao_distance", 0.6), ("use_bloom", CFG.get("bloom", True)), ("bloom_intensity", 0.06), ("bloom_threshold", 1.0),
                 ("use_soft_shadows", CFG.get("soft", True)), ("shadow_cube_size", CFG.get("shadow", "1024")), ("shadow_cascade_size", CFG.get("shadow", "1024")),
                 ("use_ssr", False)):
        try:
            setattr(ev, k, v)
        except Exception:
            pass
    try:
        sc.view_settings.view_transform = "Filmic"
        sc.view_settings.look = "Medium Contrast"
    except Exception:
        pass
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 36
    co = bpy.data.objects.new("cam", cam)
    link(co)
    sc.camera = co
    return co


# =============== pose ===============
def apply_pose(P, pose):
    r = P["root"]
    r.location = pose.get("root", [0, 0, 0])
    r.rotation_euler = (0, 0, R(pose.get("yaw", 0)))
    sp = pose.get("spine", [0, 0, 0])
    P["spine"].rotation_euler = (R(sp[0]), R(sp[1]), R(sp[2]))
    hd = pose.get("head", [0, 0, 0])
    P["neck"].rotation_euler = (R(hd[1] * 0.4), R(hd[2] * 0.4), R(hd[0] * 0.4))
    P["head"].rotation_euler = (R(hd[1] * 0.6), R(hd[2] * 0.6), R(hd[0] * 0.6))
    for side, s in (("A", -1), ("B", 1)):
        a = pose.get("arm" + side, {})
        sh, el, wr = P["sh" + side], P["el" + side], P["wr" + side]
        sh.rotation_mode = "XYZ"
        sh.rotation_euler = (R(-a.get("fw", 0)), R(-s * a.get("ab", 6)), R(a.get("tw", 0)))
        el.rotation_euler = (R(-a.get("el", 10)), 0, 0)
        wr.rotation_euler = (R(-a.get("wr", 0)), 0, R(a.get("wt", 0)))
        P["finger" + side].hide_render = not a.get("point", False)
    bpy.context.view_layer.update()
    aim = pose.get("aim")
    if aim:
        side = aim["arm"]
        sh = P["sh" + side]
        sw = sh.matrix_world.translation
        d = (Vector(aim["t"]) - sw).normalized()
        par = sh.parent.matrix_world.to_quaternion()
        dl = par.inverted() @ d
        q_aim = dl.to_track_quat("-Z", "Y")
        q_cur = sh.rotation_euler.to_quaternion()
        q = q_cur.slerp(q_aim, aim.get("w", 1.0))
        sh.rotation_mode = "QUATERNION"
        sh.rotation_quaternion = q
        P["el" + side].rotation_euler = (R(-aim.get("el", 8) * aim.get("w", 1.0) - (1 - aim.get("w", 1.0)) * pose.get("arm" + side, {}).get("el", 10)), 0, 0)
    for side, s in (("L", -1), ("R", 1)):
        lg = pose.get("leg" + side, {})
        P["hip" + side].rotation_euler = (R(-lg.get("hip", 0)), 0, R(s * lg.get("ab", 1.5)))
        P["knee" + side].rotation_euler = (R(lg.get("knee", 2)), 0, 0)
        P["ankle" + side].rotation_euler = (R(-lg.get("ank", 0)), 0, 0)
    ey = pose.get("eye", {})
    bl = ey.get("blink", 0.0)
    lx, lz = ey.get("look", [0, 0])
    for (s, eb, ir, lid, brow) in P["eyes"]:
        ir.location = (lx * 0.006, 0, lz * 0.005)
        lid.hide_render = bl < 0.15
        lid.scale = (0.0212, 0.0212, 0.0222 * max(0.05, bl))
        lid.location = (0, -0.002, 0.0195 * (1 - bl))
        br = ey.get("brow", [0, 0])
        brow.location.z = 0.115 + 0.012 + 0.036 + br[0] * 0.01
        brow.rotation_euler = (0, R(-s * br[1] * 14 * -1), 0)
    mo = pose.get("mouth", [0, 0])
    P["mouth"].data.shape_keys.key_blocks["open"].value = max(0.0, min(1.0, mo[0]))
    P["mouth"].data.shape_keys.key_blocks["smile"].value = max(-1.0, min(1.5, mo[1]))


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    cam = setup_render()
    build_set(SET)
    build_lights()
    screen, tex = build_screen()
    P = build_character()
    frames = json.load(open(CFG["frames"]))
    out = CFG["out"]
    os.makedirs(out, exist_ok=True)
    sc = bpy.context.scene
    last_img = None
    last_path = None
    for fr in frames:
        apply_pose(P, fr["pose"])
        c = fr["cam"]
        cam.location = c["pos"]
        cam.data.lens = c.get("lens", 36)
        lookat(cam, c["target"])
        pn = fr.get("panel")
        if pn and pn != last_path:
            img = bpy.data.images.load(pn, check_existing=False)
            tex.image = img
            if last_img is not None:
                bpy.data.images.remove(last_img)
            last_img, last_path = img, pn
        k = fr.get("panel_scale", 1.0)
        screen.scale = (k, 1, k)
        screen.hide_render = not pn
        sc.render.filepath = os.path.join(out, "r_%05d.jpg" % fr["i"])
        import time as _t
        t0 = _t.time()
        bpy.ops.render.render(write_still=True)
        print("FRAME_TIME", fr["i"], round(_t.time() - t0, 2), flush=True)
    print("B3D_DONE", len(frames))


main()
'''

HOST_Y = 0.9
XL, XR = -0.62, 0.62
AIM_T = (0.0, HOST_Y + 0.25, 3.0)


def _tri_blink(t, ph):
    p = (t + ph * 1.7) % 3.9
    return max(0.0, 1 - abs(p / 0.08 - 1)) if p < 0.16 else 0.0


def pose_targets(action, t, tseg, ph, s, wdir, wph, mo, speaking):
    sn = math.sin
    c = dict(yaw=8 * s + 2 * sn(t * 0.6 + ph), sp0=1.2 * sn(t * 1.7 + ph), sp2=0.0, h0=4 * s, h1=0.0, h2=0.0,
             A_fw=3 + 2 * sn(t * 1.3 + ph), A_ab=9, A_el=14, A_wr=0.0,
             B_fw=3 + 2 * sn(t * 1.2 + ph + 1), B_ab=9, B_el=14, B_wr=0.0, aimw=0.0,
             Lh=0.0, Lk=2.0, Rh=0.0, Rk=2.0, bz=0.0, lx=0.15 * sn(t * 0.9 + ph), lz=0.05 * sn(t * 1.1),
             b0=0.0, b1=0.0, smile=0.35)
    pa = "B" if s > 0 else "A"
    oa = "A" if s > 0 else "B"
    if action == "explain":
        a, b = sn(t * 2.7 + ph), sn(t * 2.7 + ph + 2.2)
        c.update(yaw=10 * s, A_fw=36 + 14 * a, A_ab=24, A_el=82 + 12 * a, B_fw=38 + 14 * b, B_ab=26, B_el=86 - 12 * b,
                 h1=4 * sn(t * 2.7 + ph), h0=-3 * s, smile=0.5)
    elif action == "point":
        c.update(yaw=30 * s, h0=24 * s, sp2=5 * s, aimw=1.0, smile=0.5, lx=0.8 * s, lz=0.5)
        c[oa + "_fw"], c[oa + "_ab"], c[oa + "_el"] = 8, 12, 48
    elif action == "think":
        c.update(yaw=8 * s, h2=6, h1=5, lx=0.6 * s, lz=0.75, b0=1.0, b1=0.6, smile=0.0)
        c[pa + "_fw"], c[pa + "_ab"], c[pa + "_el"], c[pa + "_wr"] = 55, 2, 126, 10
        c[oa + "_fw"], c[oa + "_ab"], c[oa + "_el"] = 36, -4, 108
    elif action == "surprised":
        j = max(0.0, sn(min(tseg * 7, 3.1416)))
        c.update(sp0=-4, b0=1.6, b1=1.0, smile=0.0, bz=0.05 * j, A_fw=10, A_ab=66, A_el=18, B_fw=10, B_ab=66, B_el=18, yaw=0)
    elif action == "celebrate":
        k = abs(sn(t * 7 + ph))
        c.update(yaw=0, bz=0.035 * k, smile=1.2, A_fw=10, A_ab=142, A_el=14, B_fw=10, B_ab=142, B_el=14, h1=-3)
    elif action == "wave":
        c.update(yaw=4 * s, smile=1.2, B_fw=0, B_ab=104, B_el=72 + 26 * sn(t * 9), A_fw=4, A_ab=8)
    elif action == "walk":
        c.update(yaw=68 * wdir, h0=-30 * wdir, Lh=30 * sn(wph), Rh=-30 * sn(wph), Lk=28 * max(0.0, math.cos(wph)),
                 Rk=28 * max(0.0, -math.cos(wph)), A_fw=-24 * sn(wph), B_fw=24 * sn(wph), A_el=24, B_el=24,
                 bz=0.018 * abs(math.cos(wph)), smile=0.4)
    if speaking:
        c["h1"] += 3 * sn(t * 9 + ph) * min(1.0, mo)
        c["sp0"] += 1.0 * sn(t * 9 + ph) * min(1.0, mo)
        c["bz"] += 0.008 * abs(sn(t * 8 + ph)) * min(1.0, mo)
    return c


class Rig3D:
    def __init__(self):
        self.st = None
        self.hostx = -2.4
        self.wph = 0.0
        self.last_t = None

    def step(self, t, seg, tseg, side, mo, speaking):
        dt = 1 / 24.0 if self.last_t is None else max(1e-3, t - self.last_t)
        self.last_t = t
        tx = XL if side > 0 else XR
        dx = tx - self.hostx
        moving = abs(dx) > 0.05
        if moving:
            self.hostx += max(-3.2 * dt, min(3.2 * dt, dx * 6 * dt))
            self.wph += 11.0 * dt
        wdir = 1 if dx > 0 else -1
        ph = 1.7
        action = "walk" if moving else seg["action"]
        tgt = pose_targets(action, t, tseg, ph, side, wdir, self.wph, mo, speaking)
        if self.st is None:
            self.st = dict(tgt)
        a = 1 - math.exp(-dt * 9.0)
        for k in tgt:
            self.st[k] += (tgt[k] - self.st[k]) * a
        c = self.st
        pa = "B" if side > 0 else "A"
        pose = {
            "root": [self.hostx, HOST_Y, c["bz"]], "yaw": c["yaw"], "spine": [c["sp0"], 0, c["sp2"]],
            "head": [c["h0"], c["h1"], c["h2"]],
            "armA": {"fw": c["A_fw"], "ab": c["A_ab"], "el": c["A_el"], "wr": c["A_wr"]},
            "armB": {"fw": c["B_fw"], "ab": c["B_ab"], "el": c["B_el"], "wr": c["B_wr"]},
            "legL": {"hip": c["Lh"], "knee": c["Lk"]}, "legR": {"hip": c["Rh"], "knee": c["Rk"]},
            "eye": {"look": [c["lx"], c["lz"]], "blink": _tri_blink(t, ph), "brow": [c["b0"], c["b1"]]},
            "mouth": [min(1.0, mo) * 0.95, c["smile"]],
        }
        if c["aimw"] > 0.02:
            pose["aim"] = {"arm": pa, "t": [AIM_T[0], AIM_T[1], AIM_T[2] + 0.04 * math.sin(t * 3)], "w": min(1.0, c["aimw"]), "el": 8}
            pose["arm" + pa]["point"] = c["aimw"] > 0.5
        return pose


def _frame_specs(segs, env, total_s, rfps, starts, t0=None, n=None):
    rig = Rig3D()
    nfr = int(round(total_s * rfps)) if n is None else n
    first = 0 if t0 is None else int(t0 * rfps)
    out = []
    os.makedirs("tmp/pn", exist_ok=True)
    for j in range(first, first + nfr):
        t = j / float(rfps)
        k = max(i for i in range(len(segs)) if starts[i] <= t + 1e-9)
        sg = segs[k]
        tseg = t - starts[k]
        side = 1 if (k // 2) % 2 == 0 else -1
        if sg["kind"] == "outro":
            side = 1
        speaking = sg["kind"] == "seg" and tseg < sg["speech"]
        ei = min(len(env) - 1, int(t * 24))
        mo = env[ei] if speaking else 0.0
        if speaking and mo == 0.0:
            mo = 0.5 + 0.5 * math.sin(t * 11)
        pose = rig.step(t, sg, tseg, side, mo, speaking)
        pn = panel(sg["aid"], tseg, sg["dur"])
        ppath = os.path.abspath("tmp/pn/%05d.png" % j)
        pn.save(ppath)
        cam = {"pos": [0.08 * math.sin(t * 0.4) , -3.0 + 0.3 * min(1.0, tseg / max(1.0, sg["dur"])), 1.4],
               "target": [0.2 * rig.hostx, 3.0, 1.4], "lens": 30}
        out.append({"i": j, "pose": pose, "cam": cam, "panel": ppath, "panel_scale": max(0.35, eob(tseg / 0.4))})
    return out


B3D_BACKEND = {"engine": "EEVEE", "launcher": "direct"}
B3D_LOG = []


def _launcher_cmd(name, cfg_path):
    exe = shutil.which("blender")
    base = [exe, "-b", "-P", "tmp/blender_scene.py", "--", cfg_path]
    env = dict(os.environ)
    if name == "xvfb":
        return ["xvfb-run", "-a"] + base, env
    if name == "software-gl":
        env.update({"LIBGL_ALWAYS_SOFTWARE": "1", "GALLIUM_DRIVER": "llvmpipe", "MESA_GL_VERSION_OVERRIDE": "4.5"})
    return base, env


def _run_blender(cfg_path, launcher=None, timeout=14400):
    if not shutil.which("blender"):
        raise RuntimeError("blender is not installed")
    launcher = launcher or B3D_BACKEND["launcher"]
    cmd, env = _launcher_cmd(launcher, cfg_path)
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    out = p.stdout
    if p.returncode != 0 or "B3D_DONE" not in out:
        tail = (out[-700:] + " " + p.stderr[-500:]).replace("\n", " | ")
        raise RuntimeError("blender exit %s: %s" % (p.returncode, tail[-420:]))
    return [float(x.split()[2]) for x in out.splitlines() if x.startswith("FRAME_TIME")]


def pick_3d_backend():
    """Coba kombinasi (mesin render, cara menyalakan Blender) pada 1 frame uji sampai ada yang berhasil."""
    os.makedirs("tmp/probe", exist_ok=True)
    with open("tmp/blender_scene.py", "w") as fh:
        fh.write(BLENDER_SCRIPT)
    pose = Rig3D().step(1.0, {"action": "explain"}, 1.0, 1, 0.0, False)
    cam = {"pos": [0.0, -3.0, 1.4], "target": [0.0, 3.0, 1.4], "lens": 30}
    json.dump([{"i": 0, "pose": pose, "cam": cam, "panel": None, "panel_scale": 1.0}], open("tmp/frames_probe.json", "w"))
    engines = [x for x in (os.environ.get("B3D_ENGINES") or "EEVEE,CYCLES").split(",") if x]
    launchers = ["direct"] + (["xvfb"] if shutil.which("xvfb-run") else []) + ["software-gl"]
    B3D_LOG.clear()
    for eng in engines:
        for lau in launchers:
            cfg = {"set": STAGE, "res": [270, 480], "samples": 4, "engine": eng, "soft": False, "gtao": False, "bloom": False,
                   "shadow": "512", "host": HOSTCFG, "frames": os.path.abspath("tmp/frames_probe.json"),
                   "out": os.path.abspath("tmp/probe")}
            json.dump(cfg, open("tmp/cfg_probe.json", "w"))
            try:
                for f in os.listdir("tmp/probe"):
                    os.remove(os.path.join("tmp/probe", f))
                _run_blender("tmp/cfg_probe.json", lau, timeout=300)
                im = Image.open("tmp/probe/r_00000.jpg").convert("L")
                ext = im.getextrema()
                if ext[1] - ext[0] < 12:
                    raise RuntimeError("blank image")
                B3D_BACKEND.update({"engine": eng, "launcher": lau})
                B3D_LOG.append("%s via %s: OK" % (eng, lau))
                return B3D_BACKEND
            except Exception as e:
                B3D_LOG.append("%s via %s: %s" % (eng, lau, str(e)[:160]))
                print("probe failed:", eng, lau, str(e)[:300], flush=True)
    raise RuntimeError("no 3D backend works here. Tried: " + " || ".join(B3D_LOG)[-600:])


def render_3d(segs, env, total_s, title):
    if not shutil.which("blender"):
        raise RuntimeError("blender is not installed")
    for dname in ("tmp/r3d", "tmp/pn"):
        os.makedirs(dname, exist_ok=True)
    with open("tmp/blender_scene.py", "w") as fh:
        fh.write(BLENDER_SCRIPT)
    starts, acc = [], 0.0
    for sg in segs:
        starts.append(acc)
        acc += sg["dur"]
        if sg["kind"] == "seg":
            sg["words"], sg["chunks"] = word_timing(sg["text"], sg["speech"])
    backend = pick_3d_backend()
    notify("🧊 3D engine ready: %s (started via %s)." % (backend["engine"], backend["launcher"]))
    base_cfg = {"set": STAGE, "res": [540, 960], "samples": 4 if backend["engine"] != "CYCLES" else 6, "soft": True, "gtao": False,
                "bloom": False, "shadow": "1024", "host": HOSTCFG, "engine": backend["engine"]}
    # uji kecepatan 3 frame
    bench = _frame_specs(segs, env, total_s, 24, starts, t0=min(8.0, total_s * 0.3), n=3)
    json.dump(bench, open("tmp/frames_bench.json", "w"))
    json.dump(dict(base_cfg, frames=os.path.abspath("tmp/frames_bench.json"), out=os.path.abspath("tmp/r_bench")), open("tmp/cfg_bench.json", "w"))
    times = _run_blender("tmp/cfg_bench.json")
    per = max(0.2, sum(times[1:] or times) / len(times[1:] or times))
    budget = float(os.environ.get("RENDER_BUDGET_MIN") or 60) * 60
    est24 = per * total_s * 24
    rfps = 24 if est24 <= budget else (12 if est24 / 2 <= budget else 8)
    notify("🧊 3D Animator: %.1fs per frame here. Rendering at %d fps, about %d minutes." % (per, rfps, int(est24 * rfps / 24 / 60) + 1))
    frames = _frame_specs(segs, env, total_s, rfps, starts)
    json.dump(frames, open("tmp/frames.json", "w"))
    json.dump(dict(base_cfg, frames=os.path.abspath("tmp/frames.json"), out=os.path.abspath("tmp/r3d")), open("tmp/cfg.json", "w"))
    _run_blender("tmp/cfg.json")
    for f in os.listdir("frames"):
        os.remove(os.path.join("frames", f))
    n = len(frames)
    for j in range(n):
        t = j / float(rfps)
        k = max(i for i in range(len(segs)) if starts[i] <= t + 1e-9)
        sg = segs[k]
        tseg = t - starts[k]
        img = Image.open("tmp/r3d/r_%05d.jpg" % j).convert("RGB").resize((W, H), Image.LANCZOS)
        draw_top(img, title, t / total_s)
        if sg["kind"] == "seg" and tseg < sg["speech"]:
            for ch in sg["chunks"]:
                a0, b0 = sg["words"][ch[0]][1], sg["words"][ch[-1]][2]
                if a0 - 0.02 <= tseg <= b0 + 0.25:
                    draw_caption(img, [(sg["words"][i][0], sg["words"][i][1] <= tseg < sg["words"][i][2]) for i in ch])
                    break
        img.save("frames/%05d.jpg" % (j + 1), quality=92)
    vf = [] if rfps == 24 else ["-vf", "framerate=fps=24"]
    run(["ffmpeg", "-y", "-framerate", str(rfps), "-start_number", "1", "-i", "frames/%05d.jpg", "-i", "tmp/voice.wav"] + vf +
        ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", "out.mp4"])
    notify("🖌 3D Animator: %d frames rendered in Blender." % n)


def render_preview(title="Your host"):
    """Satu gambar 3D karakter + set yang dipilih, dikirim ke Telegram sebagai pratinjau."""
    if not shutil.which("blender"):
        raise RuntimeError("blender is not installed")
    os.makedirs("tmp/pn", exist_ok=True)
    rig = Rig3D()
    rig.hostx = XL
    sg = {"action": "explain"}
    pose = None
    for k in range(30):
        pose = rig.step(2.0 + k / 24.0, sg, 1.0, 1, 0.0, False)
    pn = panel({"type": "icon", "icon": "star", "label": "Meet your host"}, 1.2, 6.0)
    ppath = os.path.abspath("tmp/pn/preview.png")
    pn.save(ppath)
    cam = {"pos": [0.0, -3.0, 1.4], "target": [0.0, 3.0, 1.4], "lens": 30}
    json.dump([{"i": 0, "pose": pose, "cam": cam, "panel": ppath, "panel_scale": 1.0}], open("tmp/frames_pv.json", "w"))
    backend = pick_3d_backend()
    json.dump({"set": STAGE, "res": [540, 960], "samples": 12 if backend["engine"] != "CYCLES" else 16, "soft": True, "gtao": True,
               "bloom": False, "shadow": "1024", "host": HOSTCFG, "engine": backend["engine"],
               "frames": os.path.abspath("tmp/frames_pv.json"), "out": os.path.abspath("tmp/r_pv")}, open("tmp/cfg_pv.json", "w"))
    _run_blender("tmp/cfg_pv.json")
    img = Image.open("tmp/r_pv/r_00000.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    draw_top(img, title, 0.0)
    img.save("preview.jpg", quality=93)


# =============== caption & overlay ===============
def word_timing(text, speech):
    words = text.split()
    wts = [len(w) + 2 + (4 if w[-1] in ".,?!;:" else 0) for w in words]
    tot = float(sum(wts)) or 1.0
    t0, span = 0.06, max(0.5, speech - 0.06)
    out, acc = [], 0.0
    for w, wt in zip(words, wts):
        out.append((w, t0 + acc / tot * span, t0 + (acc + wt) / tot * span))
        acc += wt
    chunks, cur = [], []
    for i, (w, a, b) in enumerate(out):
        cur.append(i)
        if len(cur) == 3 or w[-1] in ".,?!;:":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return out, chunks


def draw_caption(img, words, size=64):
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, size)
    sp = f.getlength(" ")
    while sum(f.getlength(w) for w, _ in words) + sp * (len(words) - 1) > W - 60 and size > 34:
        size -= 4
        f = ImageFont.truetype(FONT, size)
        sp = f.getlength(" ")
    total = sum(f.getlength(w) for w, _ in words) + sp * (len(words) - 1)
    x, y = (W - total) / 2, 1090
    for w, active in words:
        d.text((x, y), w, font=f, fill=(255, 226, 90) if active else (255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
        x += f.getlength(w) + sp


def draw_top(img, title, prog):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([36, 46, W - 36, 110], radius=32, fill=T["accent"], outline=INK, width=4)
    lum = sum(T["accent"])
    tc = INK if lum > 520 else (255, 255, 255)
    size = 34
    f = ImageFont.truetype(FONT, size)
    while f.getlength(title) > W - 120 and size > 20:
        size -= 2
        f = ImageFont.truetype(FONT, size)
    d.text((W / 2, 78), title, font=f, fill=tc, anchor="mm")
    d.rounded_rectangle([36, 122, W - 36, 132], radius=5, fill=mix(T["bot"], (0, 0, 0), 0.18))
    if prog > 0.01:
        d.rounded_rectangle([36, 122, 36 + (W - 72) * prog, 132], radius=5, fill=T["accent2"])


def tg_send(text, kb=None):
    print(text, flush=True)
    tok, cid = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("CHAT_ID")
    if not tok or not cid:
        return
    try:
        body = {"chat_id": cid, "text": text}
        if kb:
            body["reply_markup"] = kb
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % tok, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:
        print("send failed:", type(e).__name__)


def host_line():
    h = HOSTCFG
    return "🧍 Host: %s, %s, skin %d, hair %d, %s style, glasses %s" % (
        "female" if h["gender"] == "f" else "male", h["outfit"], h["skin"], h["hair"], h["style"], "on" if h["glasses"] else "off")


def send_plan(title, texts, verify):
    lines = "\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(texts))
    msg = "📝 Story draft\n📌 Topic: %s\n🎞 Title: %s\n🌐 Language: %s\n🎙 Voice: %s\n🏙 Set: %s\n⏱ Length: %ds\n%s\n\nScript:\n%s\n" % (
        TOPIC, title, VLANG.upper(), VOICE_KEY, STAGE, LENGTH, host_line(), lines)
    if verify:
        msg += "\n🔎 Double-check: " + "; ".join(verify)[:300] + "\n"
    msg += "\nDo you approve this story?"
    kb = {"inline_keyboard": [
        [{"text": "✅ Approve & produce", "callback_data": "ap"}],
        [{"text": "🔄 New angle", "callback_data": "rw:angle"}, {"text": "😂 Funnier", "callback_data": "rw:funny"}],
        [{"text": "🧒 Simpler", "callback_data": "rw:simple"}, {"text": "🔬 More detail", "callback_data": "rw:detail"}],
        [{"text": "❌ Cancel", "callback_data": "x"}]]}
    tg_send(msg[:4000], kb)


IDEAS_FALLBACK = ["How does the immune system learn?", "Why do we get deja vu?", "How do airplanes stay in the air?",
                  "What really happens when you sleep?", "How does compound interest work?", "Why is the ocean salty?"]


def send_ideas():
    b = ask("""You are the Creative Director of an educational short-video studio. Suggest 6 fresh, specific video topics for: %s
Rules: each topic is a curiosity-sparking question or title in %s, max 12 words, accurate, explainable in under a minute, aimed at TikTok viewers, and clearly different from each other%s.
Return JSON: {"ideas":["..."]}""" % (TOPIC, LNAME, (" and different from these: " + AVOID) if AVOID else ""), 900)
    ideas = []
    try:
        ideas = [re.sub(r"\s+", " ", str(x)).strip()[:110] for x in b["ideas"] if str(x).strip()][:6]
    except Exception:
        pass
    note = ""
    if not ideas:
        ideas = IDEAS_FALLBACK
        note = "\n(AI unavailable: %s. Showing generic ideas.)" % ai_error_text()
    lines = "\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(ideas))
    msg = "💡 Fresh topic ideas\n🔎 Based on: %s\n\n%s%s\n\nTap one to build your video, or just type any topic you like." % (TOPIC[:100], lines, note)
    rows = [[{"text": "%d. %s" % (i + 1, t[:52]), "callback_data": "pk:%d" % i}] for i, t in enumerate(ideas)]
    rows.append([{"text": "🔄 More ideas", "callback_data": "mi"}, {"text": "⬅️ Menu", "callback_data": "home"}])
    tg_send(msg[:4000], {"inline_keyboard": rows})


# =============== ORKESTRASI ===============
def render_2d(segs, env, total_s, title, nframes):
    bg = make_bg()
    starts, acc = [], 0.0
    for sg in segs:
        starts.append(acc)
        acc += sg["dur"]
        if sg["kind"] == "seg":
            sg["words"], sg["chunks"] = word_timing(sg["text"], sg["speech"])
    s_host = 0.94
    LEFT, RIGHT = 190.0, 530.0
    hostx, walkph = -170.0, 0.0
    st = None
    vignette = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vignette)
    for i in range(14):
        vd.rectangle([i * 6, i * 6, W - i * 6, H - i * 6], outline=(0, 0, 0, max(0, 14 - i)), width=6)
    phase = 1.7
    for g in range(nframes):
        t = g / FPS
        k = max(j for j in range(len(segs)) if starts[j] <= t + 1e-9)
        sg = segs[k]
        tseg = t - starts[k]
        side = 1 if (k // 2) % 2 == 0 else -1
        if sg["kind"] == "outro":
            side = 1
        tx_ = LEFT if side > 0 else RIGHT
        dx = tx_ - hostx
        moving = abs(dx) > 8
        if moving:
            hostx += max(-15.0, min(15.0, dx * 0.13))
        action = "walk" if moving else sg["action"]
        tgt = pose_target(action, t, tseg, phase, side, hostx, BOARD_C, s_host, 1 if dx > 0 else -1, walkph)
        tgt["walkm"] = 1.0 if moving else 0.0
        if st is None:
            st = dict(tgt)
            st["walkph"] = 0.0
        for key in tgt:
            st[key] += (tgt[key] - st[key]) * 0.3
        if st["walkm"] > 0.05:
            walkph += 0.5 * st["walkm"]
        st["walkph"] = walkph
        speaking = sg["kind"] == "seg" and tseg < sg["speech"]
        mo = env[g] if speaking else 0.0
        if speaking and mo == 0.0:
            mo = 0.5 + 0.5 * math.sin(t * 11)
        if speaking:
            st["hd"] += 2.2 * math.sin(t * 9) * min(1.0, mo)
        if action == "surprised" and not moving:
            st["eye"] = max(st["eye"], 1.3)
        blink = ((t + 1.3) % 3.7) < 0.13

        hi = bg.copy()
        # papan
        pn = panel(sg["aid"], tseg, sg["dur"])
        kk = max(0.35, eob(tseg / 0.4))
        if kk < 0.999 or kk > 1.001:
            pn = pn.resize((int(PW * S * kk), int(PH * S * kk)), Image.BILINEAR)
        px = int((BOARD_C[0] * S - pn.width / 2))
        py = int((BOARD_C[1] * S - pn.height / 2))
        hi.paste(pn, (px, py), pn)
        d = ImageDraw.Draw(hi)
        # bayangan + tokoh
        sh_pts = [(x * S, y * S) for x, y in ell(hostx, GY + 6, 78 * s_host, 13, 24)]
        d.polygon(sh_pts, fill=T["shadow"])
        draw_host(d, hostx, GY, s_host, st, t, mo, blink)

        # kamera
        z = 1.02 + 0.035 * (tseg / sg["dur"]) + 0.012 * math.sin(t * 0.7)
        camx = W / 2 + (hostx - W / 2) * 0.05
        bw, bh = W * S / z, H * S / z
        left = min(max(camx * S - bw / 2, 0), W * S - bw)
        top = min(max(H * S / 2 - bh / 2, 0), H * S - bh)
        img = hi.resize((W, H), Image.LANCZOS, box=(left, top, left + bw, top + bh)).convert("RGBA")
        img = Image.alpha_composite(img, vignette).convert("RGB")
        draw_top(img, title, t / total_s)
        if speaking:
            for ch in sg["chunks"]:
                a0, b0 = sg["words"][ch[0]][1], sg["words"][ch[-1]][2]
                if a0 - 0.02 <= tseg <= b0 + 0.25:
                    draw_caption(img, [(sg["words"][i][0], sg["words"][i][1] <= tseg < sg["words"][i][2]) for i in ch])
                    break
        img.save("frames/%05d.jpg" % g, quality=90)
    notify("🖌 Animator: %d frames drawn (%.0f seconds)." % (nframes, total_s))

    run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", "frames/%05d.jpg", "-i", "tmp/voice.wav", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", "out.mp4"])


def main():
    for dname in ("tmp", "frames"):
        os.makedirs(dname, exist_ok=True)
        for f in os.listdir(dname):
            os.remove(os.path.join(dname, f))
    # pemeriksaan integritas: kalau skrip 3D tertanam rusak (mis. indentasi hilang karena salin-tempel), pakai 2D dan beri tahu
    global USE_3D
    integrity_ok = True
    try:
        compile(BLENDER_SCRIPT, "blender_scene", "exec")
    except SyntaxError as e:
        integrity_ok = False
        USE_3D = False
        notify("⚠️ studio.py looks corrupted: the embedded 3D script has a syntax error (%s, line %s). It was probably damaged while copying. Using the 2D renderer. Please re-upload the original studio.py." % (type(e).__name__, e.lineno))
    if MODE == "ideas":
        send_ideas()
        return
    if MODE == "preview":
        os.makedirs("tmp", exist_ok=True)
        try:
            render_preview("%s - %s set" % ("Female host" if HOSTCFG["gender"] == "f" else "Male host", STAGE.capitalize()))
            notify("👁 3D host preview ready (engine: %s). Change anything in the Character menu, or go back and draft your story." % B3D_BACKEND["engine"])
        except Exception as e:
            notify("❌ 3D preview could not be rendered on this server (studio %s).\nReason: %s" % (VERSION, str(e)[:900]))
        return
    notify("🎬 Archyierk (studio %s): topic received - \"%s\". The crew is on it." % (VERSION, TOPIC))

    verify, caption = [], None
    if MODE == "render" and PRESET_SCRIPT:
        title = PRESET_TITLE or TOPIC[:48]
        notify("✅ Story approved. Storyboard and animation are starting.")
        shots = storyboard({"title": title}, PRESET_SCRIPT)
        notify("🎞 Storyboard ready: board visuals and host actions chosen.")
    else:
        brief = director(TOPIC)
        texts = writer(brief) if brief["ai"] else None
        if texts is None and os.environ.get("ALLOW_SAMPLE") != "1":
            notify("❌ The AI writer could not run, so nothing was produced.\nReason: %s\n\nTry again in a minute. If it keeps failing, check the API key secrets or wait for the free quota to reset." % ai_error_text())
            return
        if texts is None:
            notify("⚠️ AI unavailable (%s). Using the built-in sample lesson." % ai_error_text())
            title = SAMPLE["title"]
            texts = [x["text"] for x in SAMPLE["segments"]]
            shots = [dict(x) for x in SAMPLE["segments"]]
            caption = SAMPLE["caption"]
        else:
            title = brief["title"]
            notify("🎯 Director: \"%s\". 📝 Writer: %d segments done." % (title, len(texts)))
            issues, verify = qc_script(brief, texts)
            if issues:
                notify("🔍 QC asked for a rewrite: " + "; ".join(issues)[:280])
                texts = writer(brief, "; ".join(issues)) or texts
            shots = None
        if MODE == "plan":
            send_plan(title, texts, verify)
            return
        if shots is None:
            shots = storyboard(brief, texts)
            notify("🎞 Storyboard ready: board visuals and host actions chosen.")

    # ----- audio -----
    segs = []
    for i, sh_ in enumerate(shots):
        wav, speech, total, ok = tts_segment(sh_["text"], i)
        segs.append(dict(sh_, wav=wav, speech=speech, dur=total, kind="seg"))
        if i == 0 and not ok:
            notify("⚠️ Voice engine unavailable, rendering without narration.")
    outro_label = "Follow untuk lainnya" if VLANG == "id" else "Follow for more"
    silence("tmp/outro.wav", 2.4)
    segs.append(dict(text="", aid={"type": "icon", "icon": "star", "label": outro_label}, action="wave",
                     wav="tmp/outro.wav", speech=0.0, dur=2.4, kind="outro"))
    notify("🎧 Audio: one narrator voice recorded (%s)." % VOICE[0])

    with open("tmp/list.txt", "w") as fh:
        for sg in segs:
            fh.write("file '%s'\n" % os.path.abspath(sg["wav"]))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tmp/list.txt", "-c:a", "pcm_s16le", "tmp/voice.wav"])
    total_s = sum(sg["dur"] for sg in segs)
    nframes = int(round(total_s * FPS))
    env = envelope("tmp/voice.wav", nframes + 2)

    # ----- animasi -----
    ok3d = False
    if USE_3D:
        try:
            render_3d(segs, env, total_s, title)
            ok3d = True
        except Exception as e:
            print("3D failed:", repr(e)[:600])
            notify("⚠️ 3D rendering failed, so this video falls back to flat 2D.\nReason: %s" % str(e)[:700])
    if not ok3d:
        render_2d(segs, env, total_s, title, nframes)

    # ----- QC video -----
    vdur = dur_of("out.mp4")
    mb = os.path.getsize("out.mp4") / 1e6
    probs = []
    if vdur < 15:
        probs.append("very short (%.0fs)" % vdur)
    if vdur > 90:
        probs.append("long (%.0fs)" % vdur)
    if mb > 49:
        probs.append("%.0f MB is over the Telegram limit" % mb)
    notify("✅ QC: %.0fs video, %.1f MB. %s" % (vdur, mb, ("Notes: " + ", ".join(probs)) if probs else "Passed."))
    if verify:
        notify("🔎 Fact-check before posting:\n- " + "\n- ".join(verify))

    # ----- publisher -----
    tags = None
    if caption is None:
        cp = ask("""You are the TikTok Publisher. Write a caption for an educational short video titled "%s" in %s.
Return JSON: {"caption":"one or two sentences that make people curious","hashtags":["#...","#...","#...","#...","#..."]}""" % (
            title, LNAME), 500)
        try:
            caption = str(cp["caption"]) + "\n\n" + " ".join(str(h) for h in cp["hashtags"][:6])
        except Exception:
            caption = "Follow for more quick lessons! #learnontiktok #education #fyp"
    with open("caption.txt", "w") as fh:
        fh.write(title + "\n\n" + caption)
    notify("📦 Publisher: video and caption ready, sending now.")


if __name__ == "__main__":
    main()


# END OF studio.py
