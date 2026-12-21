import os, re, json, math, random, array, wave, subprocess, time, urllib.request, urllib.parse, shutil
from PIL import Image, ImageDraw, ImageFont, ImageChops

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
HOSTCFG = {
    "gender": "f" if _h[0].strip() == "f" else "m",
    "outfit": _h[1].strip() if _h[1].strip() in ("suit", "lab", "hoodie", "explorer") else "suit",
    "skin": int(_h[2]) if _h[2].strip().isdigit() and 1 <= int(_h[2]) <= 4 else 2,
    "hair": int(_h[3]) if _h[3].strip().isdigit() and 1 <= int(_h[3]) <= 4 else 2,
    "style": _h[4].strip() if _h[4].strip() in ("short", "long", "tied", "bob") else ("long" if _h[0].strip() == "f" else "short"),
    "glasses": _h[5].strip() != "0"
}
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
}
T = THEMES.get(THEME_KEY, THEMES["board"])

ICONS = ("lightbulb", "brain", "globe", "clock", "atom", "book", "gear", "heart", "rocket", "magnifier",
         "chart", "question", "check", "star")
ACTIONS = ("point", "explain", "think", "surprised", "celebrate")
CAM_SHOTS = ("wide", "closeup", "angle_left", "angle_right", "low_hero", "dramatic_zoom")
PROPS_3D = ("none", "coin", "planet", "atom", "heart", "rocket", "chart_bar", "cube", "question_3d")

LNAME = "casual, natural spoken Indonesian" if VLANG == "id" else "natural, conversational English"
SYS = "You are part of an AI educational video studio called Archyierk. Reply ONLY with valid JSON and nothing else."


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


def director(topic):
    p = """You are the Creative Director of an educational 3D short-video studio.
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


def writer(brief, feedback=""):
    p = """You are the Script Writer for a short 3D educational video, narrated by ONE storyteller voice.
Title: %s
Hook idea: %s
Key points: %s
Takeaway: %s
%s
Write exactly %d narration segments in %s. Rules: each segment max 16 words, spoken style like a smart friend explaining something fascinating, the first segment is the hook, the last segment is a short takeaway or friendly call to follow. Facts must be accurate. No emojis, no hashtags, no stage directions.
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


def storyboard(brief, texts):
    listing = "\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(texts))
    p = """You are the 3D Cinematographer & Storyboard Director. For each narration segment, direct:
A visual aid on the 3D presentation screen
The host's body action
Dynamic camera angle (vary camera angles every shot so the video feels interactive and cinematic, never static!)
A floating 3D holographic prop next to the host that matches the topic
Segments:
%s
Aid types (vary them):
{"type":"bullets","title":"max 3 words","items":["max 5 words","..."]} 2 to 4 items
{"type":"icon","icon":"one of: %s","label":"max 3 words"}
{"type":"stat","number":"e.g. 70%% or $1T or 3x","label":"max 6 words"}
{"type":"steps","items":["max 5 words","..."]} 2 to 4 items
{"type":"compare","left":{"title":"max 2 words","text":"max 6 words"},"right":{"title":"max 2 words","text":"max 6 words"}}
Host actions: %s
Camera angles: %s
3D floating props: %s
Write all board text in %s.
Return JSON: {"shots":[{"aid":{...},"action":"...","cam":"...","prop":"..."}]} with exactly %d items in order.""" % (
        listing, ", ".join(ICONS), ", ".join(ACTIONS), ", ".join(CAM_SHOTS), ", ".join(PROPS_3D), LNAME, len(texts))
    b = ask(p, 3200)
    shots = []
    for i, t in enumerate(texts):
        try:
            sh = b["shots"][i]
            aid = clean_aid(sh["aid"])
            act = sh.get("action") if sh.get("action") in ACTIONS else ACTIONS[i % len(ACTIONS)]
            cam = sh.get("cam") if sh.get("cam") in CAM_SHOTS else CAM_SHOTS[i % len(CAM_SHOTS)]
            prp = sh.get("prop") if sh.get("prop") in PROPS_3D else "none"
        except Exception:
            aid, act = None, ACTIONS[i % len(ACTIONS)]
            cam = CAM_SHOTS[i % len(CAM_SHOTS)]
            prp = "none"
        if aid is None:
            aid = {"type": "icon", "icon": ICONS[(i * 3) % len(ICONS)], "label": ""}
        shots.append({"text": t, "aid": aid, "action": act, "cam": cam, "prop": prp})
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


def tts_segment(text, idx):
    mp3, wav = "tmp/s%02d.mp3" % idx, "tmp/s%02d.wav" % idx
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


_fonts = {}


def F(size):
    k = int(size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(FONT, k)
    return _fonts[k]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def eob(x):
    x = min(1.0, max(0.0, x))
    c1 = 1.5
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def eout(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


PW, PH = 648, 470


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
    else:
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
        m = re.match(r"^([\d][\d,.]*)(.*)$", num)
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


# =============== 3D BLENDER ENGINE (INTERACTIVE MULTI-ANGLE + 3D PROPS) ===============
# =============== 3D BLENDER ENGINE (INTERACTIVE MULTI-ANGLE + 3D PROPS) ===============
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
def mat(name, color, rough=0.5, metal=0.0, emit=None, emit_strength=1.0, sss=0.0, alpha=None):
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
verts, faces, rings = [], [], []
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
    mouthm = mat("mouth", (74, 22, 30), 0.5)
    shoe = mat("shoe", (40, 38, 48), 0.4)
    g = 0.94 if FEM else 1.0
    spec = {
        "suit": dict(top=(44, 52, 78) if not FEM else (92, 52, 84), pants=(52, 56, 70), inner=(244, 244, 248)),
        "lab": dict(top=(246, 246, 250), pants=(60, 66, 84), inner=ACC),
        "hoodie": dict(top=ACC, pants=(60, 90, 140), inner=(240, 240, 244)),
        "explorer": dict(top=(150, 130, 84), pants=(110, 96, 70), inner=(236, 232, 220)),
    }.get(OUTFIT, dict(top=(44, 52, 78), pants=(52, 56, 70), inner=(244, 244, 248)))
    topm = mat("top", spec["top"], 0.75)
    pantsm = mat("pants", spec["pants"], 0.8)
    innerm = mat("inner", spec["inner"], 0.7)
    accm = mat("accent", ACC, 0.5)
    root = pivot("root")
    P = {"root": root}
    pelvis_z = 0.86
    wid = 0.165 if not FEM else 0.178
    lathe("pelvis", [(0.09, wid * 0.8), (0.04, wid), (-0.04, wid * 0.98), (-0.09, wid * 0.7)], pantsm, root, (0, 0, pelvis_z), sx=1.0, sy=0.66, seg=24)
    for s, side in ((-1, "L"), (1, "R")):
        hip = pivot("hip" + side, (s * 0.088, 0, pelvis_z - 0.04), root)
        limb("thigh" + side, 0.41, 0.08 * g, 0.06, pantsm, hip)
        knee = pivot("knee" + side, (0, 0, -0.41), hip)
        limb("shin" + side, 0.39, 0.058, 0.043, pantsm, knee)
        ankle = pivot("ankle" + side, (0, 0, -0.39), knee)
        lathe("shoe" + side, [(0.05, 0.0001), (0.035, 0.05), (-0.0, 0.058), (-0.04, 0.05), (-0.05, 0.03), (-0.052, 0.0001)], shoe, ankle, (0, -0.045, -0.045), sx=0.9, sy=2.0, seg=20)
        P["hip" + side], P["knee" + side], P["ankle" + side] = hip, knee, ankle
    spine = pivot("spine", (0, 0, pelvis_z + 0.07), root)
    P["spine"] = spine
    if FEM:
        prof = [(0.60, 0.07), (0.57, 0.14), (0.50, 0.178), (0.40, 0.18), (0.30, 0.14), (0.20, 0.125), (0.10, 0.148), (0.0, 0.17)]
    else:
        prof = [(0.60, 0.07), (0.57, 0.15), (0.50, 0.215), (0.40, 0.212), (0.30, 0.178), (0.20, 0.162), (0.10, 0.17), (0.0, 0.168)]
    lathe("torso", prof, topm, spine, (0, 0, -0.03), sx=1.0, sy=0.62 if not FEM else 0.6, seg=28, cap_top=False, cap_bot=False)
    # neck + head
    neck = pivot("neck", (0, 0, 0.58), spine)
    P["neck"] = neck
    lathe("neck_mesh", [(0.08, 0.055), (0.0, 0.06), (-0.08, 0.055)], skin, neck, (0, 0, 0), sx=1.0, sy=0.9, seg=20)
    head = pivot("head", (0, 0, 0.12), neck)
    P["head"] = head
    # head mesh via lathe profile
    hprof = []
    for i in range(16):
        z = 0.13 - i * 0.26 / 15
        hprof.append((z, max(0.001, head_r(z))))
    lathe("head_mesh", hprof, skin, head, (0, 0, 0), sx=HEAD_SX, sy=HEAD_SY, seg=28, cap_top=True, cap_bot=True)
    # eyes
    for s, side in ((-1, "L"), (1, "R")):
        eye = ellipsoid("eye" + side, (s * 0.038, -0.095, 0.02), (0.018, 0.012, 0.014), white, head)
        ellipsoid("iris" + side, (s * 0.038, -0.104, 0.02), (0.009, 0.006, 0.009), iris, head)
        ellipsoid("pupil" + side, (s * 0.038, -0.108, 0.02), (0.004, 0.003, 0.004), dark, head)
    # mouth (simple shape key target)
    mouth = ellipsoid("mouth", (0, -0.10, -0.04), (0.028, 0.008, 0.012), mouthm, head)
    # hair
    if HSTYLE in ("short", "bob"):
        lathe("hair", [(0.12, 0.0), (0.10, 0.11), (0.02, 0.125), (-0.06, 0.11), (-0.10, 0.06)], hairm, head, (0, 0.01, 0.02), sx=1.05, sy=1.1, seg=24)
    elif HSTYLE == "tied":
        lathe("hair", [(0.12, 0.0), (0.10, 0.12), (0.0, 0.13), (-0.08, 0.11)], hairm, head, (0, 0.01, 0.02), sx=1.05, sy=1.1, seg=24)
        lathe("ponytail", [(0.0, 0.03), (-0.15, 0.04), (-0.28, 0.025), (-0.32, 0.01)], hairm, head, (0, 0.08, -0.02), sx=1.0, sy=1.0, seg=16)
    else:  # long
        lathe("hair", [(0.12, 0.0), (0.10, 0.12), (0.0, 0.13), (-0.10, 0.12), (-0.18, 0.08), (-0.22, 0.04)], hairm, head, (0, 0.01, 0.02), sx=1.05, sy=1.15, seg=24)
    # glasses
    if GLASSES:
        gm = mat("glass_frame", (30, 30, 35), 0.3, metal=0.6)
        for s in (-1, 1):
            cyl("gframe" + str(s), (s * 0.04, -0.102, 0.02), 0.022, 0.006, gm, head, rot=(R(90), 0, 0), seg=16)
        box("gbridge", (0, -0.102, 0.02), (0.03, 0.004, 0.006), gm, head)
    # arms
    for s, side in ((-1, "L"), (1, "R")):
        sh = pivot("shoulder" + side, (s * 0.16, 0, 0.48), spine)
        limb("upperarm" + side, 0.30, 0.055 * g, 0.045, topm, sh)
        el = pivot("elbow" + side, (0, 0, -0.30), sh)
        limb("forearm" + side, 0.28, 0.042, 0.035, skin, el)
        wr = pivot("wrist" + side, (0, 0, -0.28), el)
        ellipsoid("hand" + side, (0, 0, -0.05), (0.035, 0.02, 0.055), skin, wr)
        P["shoulder" + side], P["elbow" + side], P["wrist" + side] = sh, el, wr
    # collar / inner
    lathe("collar", [(0.02, 0.12), (0.0, 0.13), (-0.02, 0.11)], innerm, spine, (0, 0, 0.55), sx=1.0, sy=0.7, seg=20)
    return P

def build_set():
    floor_c = {"studio": (180, 195, 220), "lab": (60, 70, 90), "classroom": (90, 80, 60), "space": (20, 15, 40)}.get(SET, (180, 195, 220))
    wall_c = {"studio": (220, 230, 245), "lab": (80, 95, 110), "classroom": (120, 140, 100), "space": (30, 20, 55)}.get(SET, (220, 230, 245))
    floor_m = mat("floor", floor_c, 0.7)
    wall_m = mat("wall", wall_c, 0.85)
    box("floor", (0, 0, -0.02), (6, 6, 0.04), floor_m)
    box("backwall", (0, 2.5, 1.5), (6, 0.1, 3.2), wall_m)
    # presentation screen
    screen_m = mat("screen", (20, 25, 40), 0.4, emit=(40, 60, 100), emit_strength=0.3)
    screen = box("screen", (0, 1.8, 1.35), (1.4, 0.05, 0.95), screen_m)
    # soft lights
    for name, loc, energy, color in (
        ("key", (1.5, -1.2, 2.2), 80, (1.0, 0.95, 0.9)),
        ("fill", (-1.8, -0.8, 1.6), 40, (0.85, 0.9, 1.0)),
        ("rim", (0.3, 1.5, 2.0), 30, (0.9, 0.85, 1.0)),
    ):
        l = bpy.data.lights.new(name, "AREA")
        l.energy = energy
        l.color = color
        l.size = 1.2
        o = bpy.data.objects.new(name, l)
        link(o)
        o.location = loc
        o.rotation_euler = (R(55), 0, R(-25) if "key" in name else 0)
    # camera
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 35
    cam = bpy.data.objects.new("Camera", cam_data)
    link(cam)
    bpy.context.scene.camera = cam
    cam.location = (0.0, -3.0, 1.4)
    cam.rotation_euler = (R(82), 0, 0)
    return screen, cam

def make_prop(kind, parent=None):
    if kind == "none" or not kind:
        return None
    pm = mat("prop_" + kind, ACC, 0.4, metal=0.3, emit=ACC, emit_strength=0.6)
    if kind == "coin":
        return cyl("prop_coin", (0.45, -0.2, 1.2), 0.18, 0.03, pm, parent, rot=(R(70), 0, R(20)))
    if kind == "planet":
        return ellipsoid("prop_planet", (0.5, -0.15, 1.25), (0.16, 0.16, 0.16), pm, parent)
    if kind == "atom":
        o = ellipsoid("prop_atom", (0.48, -0.2, 1.3), (0.08, 0.08, 0.08), pm, parent)
        return o
    if kind == "heart":
        return ellipsoid("prop_heart", (0.45, -0.2, 1.25), (0.12, 0.08, 0.12), pm, parent)
    if kind == "rocket":
        return lathe("prop_rocket", [(0.2, 0.01), (0.15, 0.06), (-0.1, 0.06), (-0.2, 0.01)], pm, parent, (0.45, -0.2, 1.2), seg=16)
    if kind == "chart_bar":
        return box("prop_chart", (0.45, -0.2, 1.15), (0.25, 0.08, 0.3), pm, parent)
    if kind == "cube":
        return box("prop_cube", (0.45, -0.2, 1.2), (0.18, 0.18, 0.18), pm, parent)
    if kind == "question_3d":
        return ellipsoid("prop_q", (0.45, -0.2, 1.25), (0.12, 0.08, 0.14), pm, parent)
    return box("prop_default", (0.45, -0.2, 1.2), (0.15, 0.15, 0.15), pm, parent)

def cam_for(shot, t=0.0):
    # return location, rotation_euler for given cam shot
    base_z = 1.35
    if shot == "wide":
        return (0.0, -3.6, 1.55), (R(78), 0, 0)
    if shot == "closeup":
        return (0.05, -1.6, 1.55), (R(88), 0, 0)
    if shot == "angle_left":
        return (-1.4, -2.4, 1.45), (R(82), 0, R(28))
    if shot == "angle_right":
        return (1.3, -2.5, 1.4), (R(82), 0, R(-25))
    if shot == "low_hero":
        return (0.1, -2.2, 0.55), (R(105), 0, 0)
    if shot == "dramatic_zoom":
        z = -2.8 + 0.6 * min(1.0, t)
        return (0.05 * math.sin(t * 2), z, 1.4), (R(84), 0, 0)
    return (0.0, -3.0, 1.4), (R(82), 0, 0)

def apply_pose(P, action, t, speech=0.0):
    # simple procedural poses
    head = P.get("head")
    spine = P.get("spine")
    if head:
        head.rotation_euler = (R(4 * math.sin(t * 1.5)), R(6 * math.sin(t * 0.8)), R(3 * math.sin(t * 1.1)))
    if spine:
        spine.rotation_euler = (R(2 * math.sin(t * 0.9)), 0, R(2 * math.sin(t * 0.7)))
    # arm gestures
    for s, side in ((-1, "L"), (1, "R")):
        sh = P.get("shoulder" + side)
        el = P.get("elbow" + side)
        if not sh or not el:
            continue
        if action == "point":
            sh.rotation_euler = (R(-40 if side == "R" else -10), R(s * 25), R(s * 40 if side == "R" else 10))
            el.rotation_euler = (R(-50 if side == "R" else -20), 0, 0)
        elif action == "explain":
            sh.rotation_euler = (R(-25), R(s * 20), R(s * 30))
            el.rotation_euler = (R(-40 - 10 * math.sin(t * 3)), 0, 0)
        elif action == "think":
            sh.rotation_euler = (R(-60 if side == "R" else -15), R(s * 15), R(s * 50 if side == "R" else 5))
            el.rotation_euler = (R(-90 if side == "R" else -25), 0, 0)
        elif action == "surprised":
            sh.rotation_euler = (R(-80), R(s * 30), R(s * 20))
            el.rotation_euler = (R(-30), 0, 0)
        elif action == "celebrate":
            sh.rotation_euler = (R(-100), R(s * 20), R(s * 10))
            el.rotation_euler = (R(-20), 0, 0)
        else:
            sh.rotation_euler = (R(-15), R(s * 10), R(s * 15))
            el.rotation_euler = (R(-25), 0, 0)

def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for b in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for x in list(b):
            b.remove(x)

def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = RW
    sc.render.resolution_y = RH
    sc.render.fps = 24
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.eevee.taa_render_samples = 16
        sc.eevee.use_soft_shadows = True
    except Exception:
        pass

def main():
    clear_scene()
    setup_render()
    P = build_character()
    screen, cam = build_set()
    shots = CFG.get("shots", [])
    mode = CFG.get("mode", "full")
    out_dir = CFG.get("out_dir", "frames")
    os.makedirs(out_dir, exist_ok=True)
    if mode == "preview":
        # single still
        apply_pose(P, "explain", 0.0)
        loc, rot = cam_for("closeup", 0)
        cam.location, cam.rotation_euler = loc, rot
        bpy.context.scene.render.filepath = os.path.join(out_dir, "preview.jpg")
        bpy.ops.render.render(write_still=True)
        return
    # animate
    frame = 1
    for si, sh in enumerate(shots):
        action = sh.get("action", "explain")
        cam_shot = sh.get("cam", "wide")
        prop_kind = sh.get("prop", "none")
        nframes = int(sh.get("frames", 48))
        prop_obj = make_prop(prop_kind)
        for f in range(nframes):
            t = f / max(1, nframes - 1)
            apply_pose(P, action, t + si)
            loc, rot = cam_for(cam_shot, t)
            cam.location, cam.rotation_euler = loc, rot
            if prop_obj:
                prop_obj.rotation_euler = (0, 0, R(t * 120 + si * 40))
                prop_obj.location.z = 1.2 + 0.05 * math.sin(t * 6)
            bpy.context.scene.frame_set(frame)
            bpy.context.scene.render.filepath = os.path.join(out_dir, "f%05d.png" % frame)
            bpy.ops.render.render(write_still=True)
            frame += 1
    print("RENDERED_FRAMES", frame - 1)

if __name__ == "__main__":
    main()
'''


def render_3d(shots, hostcfg, stage, mode="full", out_mp4="out.mp4"):
    """Write config, run Blender with BLENDER_SCRIPT, assemble frames with ffmpeg."""
    if not shutil.which("blender"):
        raise RuntimeError("blender is not installed")
    import tempfile
    os.makedirs("tmp", exist_ok=True)
    cfg = {
        "res": [W, H],
        "host": hostcfg,
        "set": stage,
        "mode": mode,
        "shots": shots,
        "out_dir": "tmp/frames3d",
    }
    cfg_path = "tmp/blender_cfg.json"
    with open(cfg_path, "w") as f:
        json.dump(cfg, f)
    script_path = "tmp/blender_run.py"
    with open(script_path, "w") as f:
        f.write(BLENDER_SCRIPT)
    if os.path.isdir("tmp/frames3d"):
        shutil.rmtree("tmp/frames3d")
    os.makedirs("tmp/frames3d", exist_ok=True)
    cmd = ["blender", "-b", "-P", script_path, "--", cfg_path]
    print("Running Blender:", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    print(r.stdout[-2000:] if r.stdout else "", flush=True)
    if r.returncode != 0:
        print("Blender stderr:", (r.stderr or "")[-2000:], flush=True)
        raise RuntimeError("3D failed: " + (r.stderr or r.stdout or "unknown")[-500:])
    if mode == "preview":
        src = "tmp/frames3d/preview.jpg"
        if os.path.isfile(src):
            shutil.copy(src, "preview.jpg")
            return "preview.jpg"
        raise RuntimeError("preview.jpg not produced")
    # assemble video
    frames = sorted([f for f in os.listdir("tmp/frames3d") if f.endswith(".png")])
    if not frames:
        raise RuntimeError("no frames produced")
    # build concat list with audio later; for now silent video at FPS
    list_path = "tmp/frames3d/list.txt"
    with open(list_path, "w") as f:
        for fr in frames:
            f.write("file '%s'\n" % os.path.abspath(os.path.join("tmp/frames3d", fr)))
            f.write("duration %s\n" % (1.0 / FPS))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
         "-vsync", "vfr", "-pix_fmt", "yuv420p", out_mp4])
    return out_mp4


def render_2d(shots, audio_paths, totals):
    """Fallback 2D panel renderer."""
    os.makedirs("tmp/frames2d", exist_ok=True)
    frame_idx = 0
    for i, sh in enumerate(shots):
        aid = sh.get("aid") or {"type": "icon", "icon": "star", "label": ""}
        dur = totals[i] if i < len(totals) else 3.0
        nframes = max(1, int(dur * FPS))
        for f in range(nframes):
            tp = f / FPS
            img = panel(aid, tp, dur)
            # simple background
            bg = Image.new("RGB", (W * S, H * S), T["top"])
            d = ImageDraw.Draw(bg)
            # gradient floor-ish
            for y in range(H * S // 2, H * S):
                t = (y - H * S // 2) / (H * S // 2)
                c = mix(T["bot"], T["floor"], t)
                d.line([(0, y), (W * S, y)], fill=c)
            # paste panel
            px = (W * S - img.width) // 2
            py = int(180 * S)
            bg.paste(img, (px, py), img)
            # caption
            txt = sh.get("text", "")
            lines = wrap(txt, 28, W - 80)
            for j, ln in enumerate(lines[:3]):
                tx(ImageDraw.Draw(bg), (W / 2, GY + j * 36), ln, 28, (255, 255, 255), "mm", 2, (0, 0, 0))
            path = "tmp/frames2d/f%05d.png" % frame_idx
            bg.resize((W, H), Image.LANCZOS).save(path)
            frame_idx += 1
    # assemble
    list_path = "tmp/frames2d/list.txt"
    with open(list_path, "w") as f:
        for i in range(frame_idx):
            f.write("file '%s'\n" % os.path.abspath("tmp/frames2d/f%05d.png" % i))
            f.write("duration %s\n" % (1.0 / FPS))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
         "-vsync", "vfr", "-pix_fmt", "yuv420p", "out.mp4"])
    return "out.mp4"


def mux_audio(video, wavs, out="out.mp4"):
    if not wavs:
        return video
    # concat wavs
    list_path = "tmp/audio_list.txt"
    with open(list_path, "w") as f:
        for w in wavs:
            f.write("file '%s'\n" % os.path.abspath(w))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", "tmp/all.wav"])
    run(["ffmpeg", "-y", "-i", video, "-i", "tmp/all.wav", "-c:v", "copy", "-c:a", "aac", "-shortest", out])
    return out


def main():
    os.makedirs("tmp", exist_ok=True)
    notify("🎯 Director: starting on \"%s\"" % TOPIC[:40])
    if MODE == "ideas":
        brief = director(TOPIC)
        notify("💡 Ideas: " + brief.get("title", TOPIC))
        return
    if MODE == "preview":
        notify("👁 Preview host...")
        try:
            render_3d([], HOSTCFG, STAGE, mode="preview")
            notify("✅ Host preview ready")
        except Exception as e:
            notify("Preview failed: %s" % e)
            print("3D failed:", e, flush=True)
        return
    # plan / full / render
    if PRESET_TITLE and PRESET_SCRIPT:
        brief = {"title": PRESET_TITLE, "hook": PRESET_SCRIPT[0], "key_points": [], "takeaway": "", "ai": False}
        texts = PRESET_SCRIPT[:NSEG]
    else:
        brief = director(TOPIC)
        texts = writer(brief)
        if not texts:
            notify("Writer failed: " + ai_error_text())
            return
        issues, verify = qc_script(brief, texts)
        if issues:
            texts2 = writer(brief, "; ".join(issues))
            if texts2:
                texts = texts2
    notify("📝 Writer: %d segments done. Title: %s" % (len(texts), brief.get("title", "")[:40]))
    if MODE == "plan":
        for i, t in enumerate(texts):
            notify("%d. %s" % (i + 1, t[:80]))
        return
    shots = storyboard(brief, texts)
    # TTS
    wavs, speechs, totals = [], [], []
    for i, t in enumerate(texts):
        w, sp, tot, ok = tts_segment(t, i)
        wavs.append(w)
        speechs.append(sp)
        totals.append(tot)
        shots[i]["frames"] = max(1, int(tot * FPS))
    notify("🎞 Storyboard ready · %d shots" % len(shots))
    # Render
    used_3d = False
    if USE_3D and MODE in ("full", "render", "preview"):
        try:
            notify("🧊 3D Animator: rendering...")
            render_3d(shots, HOSTCFG, STAGE, mode="full")
            used_3d = True
            notify("✅ 3D render done")
        except Exception as e:
            print("3D failed:", e, flush=True)
            notify("⚠️ Falling back to the 2D renderer (%s)" % e)
    if not used_3d:
        notify("🎨 2D renderer...")
        render_2d(shots, wavs, totals)
    mux_audio("out.mp4", wavs, "out.mp4")
    # caption
    with open("caption.txt", "w") as f:
        f.write(brief.get("title", TOPIC) + "\n\n" + "\n".join(texts))
    notify("🎬 Done: %s" % brief.get("title", TOPIC)[:40])


if __name__ == "__main__":
    main()
