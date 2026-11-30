#!/usr/bin/env python3
"""Kucing vs Tikus: video Shorts 1080x1920 lengkap dengan dialog, suara, musik, dan subtitle.
Butuh: ffmpeg, pillow, numpy, edge-tts (opsional), espeak-ng (cadangan)."""
import asyncio, math, os, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

END, FPS, SR = 45.0, 30, 44100
S = 2                      # skala gambar internal (layar 360x640 dikali S)
W, H = 360 * S, 640 * S
OUT_W, OUT_H = 1080, 1920
TMP = "tmp"

# ---------------- NASKAH: (pembicara, mulai detik, jendela maks detik, teks) ----------------
VOICES = {
    "T": dict(edge="id-ID-GadisNeural", rate="+15%", pitch="+60Hz", esp_p=85, esp_s=190, color=(255, 214, 102)),
    "K": dict(edge="id-ID-ArdiNeural", rate="-5%", pitch="-25Hz", esp_p=20, esp_s=140, color=(255, 160, 70)),
}
LINES = [
    ("T", 1.0, 2.0, "Perutku keroncongan…"),
    ("T", 3.4, 2.6, "Wah, ada keju!"),
    ("T", 6.8, 2.2, "Hmm, enak sekali."),
    ("K", 9.2, 3.4, "Hehe, malam ini aku makan tikus."),
    ("T", 13.0, 1.4, "Hah? Kucing!"),
    ("K", 14.5, 1.1, "Rasakan ini!"),
    ("T", 16.3, 2.0, "Tidak kena!"),
    ("K", 18.6, 2.0, "Keluar kamu, tikus kecil!"),
    ("T", 21.2, 2.4, "Kucing lamban! Sini kalau berani!"),
    ("K", 23.7, 2.1, "Aku tunggu sampai kamu keluar."),
    ("T", 26.0, 1.9, "Terowongan rahasia, hehe."),
    ("T", 28.3, 1.9, "Keju ini milikku sekarang!"),
    ("K", 30.5, 1.5, "Hei! Itu kejuku!"),
    ("T", 32.2, 1.7, "Dadah, kucing!"),
    ("K", 35.9, 1.2, "Aduh, kepalaku…"),
    ("T", 37.3, 2.6, "Terima kasih kejunya, kucing!"),
    ("K", 40.3, 2.4, "Awas besok ya!"),
]

# ---------------- GERAKAN (keyframe: [detik, nilai]) ----------------
def tr(a, t):
    if t <= a[0][0]:
        return a[0][1]
    for i in range(1, len(a)):
        if t <= a[i][0]:
            p, q = a[i - 1], a[i]
            return p[1] + (q[1] - p[1]) * (t - p[0]) / (q[0] - p[0])
    return a[-1][1]

CX = [[0, -90], [8, -90], [13, 70], [14.5, 70], [15.5, 195], [16.6, 195], [20, 125], [31.2, 125], [34, 250], [35, 270], [35.3, 262], [44, 262]]
CY = [[0, 0], [14.5, 0], [14.75, -58], [15, -70], [15.25, -58], [15.5, 0]]
CS = [[0, 1], [13, 1], [13.5, .86], [14.5, .86], [14.7, 1]]
MX = [[0, 330], [3, 330], [6, 205], [14.6, 205], [16, 30], [24.2, 330], [27.8, 205], [28.6, 205], [34, 330]]

# ---------------- GAMBAR ----------------
def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

C_ORG, C_ORG_D, C_STRIPE = hexc("e8913a"), hexc("d27a22"), hexc("c9701f")
C_MOUSE, C_PINK, C_CHEESE, C_CHEESE_D = hexc("9aa0a6"), hexc("f0a6b8"), hexc("f4c542"), hexc("d9a421")

def font(size, bold=True):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(p, int(size))
        except OSError:
            pass
    return ImageFont.load_default(int(size))

class Tf:
    """Pemetaan koordinat lokal karakter -> piksel kanvas."""
    def __init__(s, ox, oy, sx, sy):
        s.ox, s.oy, s.sx, s.sy = ox, oy, sx, sy
    def p(s, x, y):
        return ((s.ox + s.sx * x) * S, (s.oy + s.sy * y) * S)

def ell(d, t, cx, cy, rx, ry, fill):
    (x0, y0), (x1, y1) = t.p(cx - rx, cy - ry), t.p(cx + rx, cy + ry)
    d.ellipse([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], fill=fill)

def poly(d, t, pts, fill):
    d.polygon([t.p(x, y) for x, y in pts], fill=fill)

def rrect(d, t, x, y, w, h, fill):
    (x0, y0), (x1, y1) = t.p(x, y), t.p(x + w, y + h)
    d.rounded_rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], radius=4 * S, fill=fill)

def bez(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        u = i / n
        a, b, c, e = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1]))
    return out

def thick(d, t, pts, width, fill):
    px = [t.p(x, y) for x, y in pts]
    w = width * abs(t.sy) * S
    d.line(px, fill=fill, width=max(1, int(w)), joint="curve")
    for x, y in (px[0], px[-1]):
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=fill)

def rot(pts, ang, pv):
    c, s = math.cos(ang), math.sin(ang)
    return [(pv[0] + (x - pv[0]) * c - (y - pv[1]) * s, pv[1] + (x - pv[0]) * s + (y - pv[1]) * c) for x, y in pts]

def draw_cat(d, t, tm):
    wag = math.radians(2 + 10 * math.sin(2 * math.pi * tm / 1.8))
    tail = rot(bez((-32, -30), (-60, -34), (-62, -64), (-48, -70)), wag, (-32, -30))
    thick(d, t, tail, 9, C_ORG)
    for x, c in ((-28, C_ORG_D), (-14, C_ORG_D), (10, C_ORG), (24, C_ORG)):
        rrect(d, t, x, -14, 9, 14, c)
    ell(d, t, 0, -27, 36, 18, C_ORG)
    for a, b in (((-12, -43), (-8, -33)), ((2, -44), (5, -34)), ((16, -43), (19, -34))):
        thick(d, t, [a, b], 3, C_STRIPE)
    poly(d, t, [(26, -54), (28, -74), (40, -56)], C_ORG)
    poly(d, t, [(40, -56), (52, -72), (52, -50)], C_ORG)
    ell(d, t, 37, -42, 16, 16, C_ORG)
    ell(d, t, 39, -45, 2.6, 2.6, (17, 17, 17)); ell(d, t, 49, -45, 2.6, 2.6, (17, 17, 17))
    ell(d, t, 53, -39, 2, 2, C_PINK)
    thick(d, t, [(50, -38), (66, -42)], 1, (235, 235, 235)); thick(d, t, [(50, -36), (66, -34)], 1, (235, 235, 235))

def draw_mouse(d, t, tm):
    tail = bez((-12, -8), (-28, -8), (-26, -22), (-36, -18))
    thick(d, t, tail, 2.5, C_PINK)
    ell(d, t, 0, -9, 14, 9, C_MOUSE); ell(d, t, 13, -10, 7, 7, C_MOUSE)
    ell(d, t, 9, -17, 4, 4, C_PINK); ell(d, t, 14, -9, 1.4, 1.4, (17, 17, 17)); ell(d, t, 20, -8, 1.8, 1.8, C_PINK)

def draw_peek(d, x, cheese):
    t = Tf(x, 440, 1.5, 1.5)
    ell(d, t, 0, -10, 9, 9, C_MOUSE); ell(d, t, -7, -18, 4, 4, C_PINK); ell(d, t, 7, -18, 4, 4, C_PINK)
    ell(d, t, -3, -11, 1.5, 1.5, (17, 17, 17)); ell(d, t, 4, -11, 1.5, 1.5, (17, 17, 17)); ell(d, t, 0, -6, 1.8, 1.8, C_PINK)
    if cheese:
        poly(d, t, [(-26, -2), (-8, -2), (-8, -12)], C_CHEESE)

def draw_cheese(d, x, y):
    t = Tf(x, y, 1.3, 1.3)
    poly(d, t, [(-12, 0), (12, 0), (12, -12)], C_CHEESE); ell(d, t, 7, -4, 2, 2, C_CHEESE_D)

def make_bg():
    img = Image.new("RGB", (W, H), hexc("2f3e5c")); d = ImageDraw.Draw(img)
    r = lambda x0, y0, x1, y1, c: d.rectangle([x0 * S, y0 * S, x1 * S, y1 * S], fill=c)
    r(0, 440, 360, 640, hexc("8a5a3b")); r(0, 430, 360, 444, hexc("5b3a27"))
    for y in (500, 560, 615):
        d.line([0, y * S, W, y * S], fill=hexc("6d4528"), width=2 * S)
    d.rectangle([100 * S, 110 * S, 260 * S, 300 * S], fill=hexc("1b2740"), outline=hexc("5b3a27"), width=8 * S)
    d.line([180 * S, 110 * S, 180 * S, 300 * S], fill=hexc("5b3a27"), width=5 * S)
    d.line([100 * S, 205 * S, 260 * S, 205 * S], fill=hexc("5b3a27"), width=5 * S)
    for cx, cy, rad, c in ((150, 170, 26, "f6efc8"), (160, 164, 23, "1b2740"), (210, 150, 2, "f6efc8"), (230, 235, 2, "f6efc8"), (125, 270, 2, "f6efc8")):
        d.ellipse([(cx - rad) * S, (cy - rad) * S, (cx + rad) * S, (cy + rad) * S], fill=hexc(c))
    for x in (30, 330):
        d.pieslice([(x - 22) * S, (440 - 26) * S, (x + 22) * S, (440 + 26) * S], 180, 360, fill=hexc("140d08"))
    return img

BG = make_bg()
F_MARK, F_STAR = font(40 * S), font(18 * S, False)

def render(t):
    img = BG.copy(); d = ImageDraw.Draw(img)
    cx, cy, cs = tr(CX, t), tr(CY, t), tr(CS, t)
    csx = -1 if 16.6 <= t < 31 else 1
    mx, msx = tr(MX, t), (-1 if t < 28.2 else 1)
    if t < 34:
        draw_cheese(d, 160 if t < 28.2 else mx + 42, 440 if t < 28.2 else 432)
    if 20 <= t < 23.8:
        draw_peek(d, 30, False)
    if 1 <= t < 3 or 23 <= t < 24.2 or 36 <= t < 43.5:
        draw_peek(d, 330, t >= 36)
    if 3 <= t < 16 or 24.2 <= t < 34:
        bob = -1.5 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 0.5))
        draw_mouse(d, Tf(mx, 440 + bob * 1.4, 1.4 * msx, 1.4), t)
    draw_cat(d, Tf(cx, 440 + cy, 1.5 * csx, 1.5 * cs), t)
    if 13 <= t < 14.4:
        d.text((205 * S, 360 * S), "!", font=F_MARK, fill=(255, 209, 102), anchor="mm")
    elif 30.4 <= t < 31.1:
        d.text(((cx - 56) * S, 305 * S), "!", font=F_MARK, fill=(255, 209, 102), anchor="mm")
    if 35.3 <= t < 41:
        for k in range(3):
            a = t * 5 + k * 2.09
            d.text(((cx + 56 + 24 * math.cos(a)) * S, (318 + 8 * math.sin(a)) * S), "★", font=F_STAR, fill=(255, 214, 102), anchor="mm")
    return img

# ---------------- SUARA ----------------
def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def load(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768

async def _edge(text, v, path):
    import edge_tts
    await edge_tts.Communicate(text, v["edge"], rate=v["rate"], pitch=v["pitch"]).save(path)

EDGE_OK = [True]

def synth(i, who, window, text):
    v, raw, wav = VOICES[who], f"{TMP}/v{i}.raw", f"{TMP}/v{i}.wav"
    done = False
    if EDGE_OK[0]:
        try:
            asyncio.run(_edge(text, v, raw)); run(["ffmpeg", "-y", "-i", raw, "-ar", str(SR), "-ac", "1", wav]); done = True
        except Exception as e:
            print("edge-tts gagal, pindah ke espeak-ng:", e); EDGE_OK[0] = False
    if not done:
        try:
            run(["espeak-ng", "-v", "id", "-p", str(v["esp_p"]), "-s", str(v["esp_s"]), "-w", raw, text])
            run(["ffmpeg", "-y", "-i", raw, "-ar", str(SR), "-ac", "1", wav]); done = True
        except Exception as e:
            print("espeak-ng juga gagal, suara dibuat hening:", e)
    if not done:
        return np.zeros(int(len(text) * 0.07 * SR), dtype=np.float32)
    y = load(wav); dur = len(y) / SR
    if dur > window:                                   # percepat agar muat di adegan
        x = min(dur / window, 1.6); fast = f"{TMP}/v{i}f.wav"
        run(["ffmpeg", "-y", "-i", wav, "-filter:a", f"atempo={x:.3f}", fast]); y = load(fast)
    return y / max(1e-6, np.abs(y).max()) * 0.9

def tone(f0, f1, dur, wave_="sine", vol=.3):
    n = int(dur * SR); f = np.geomspace(f0, f1, n); ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) if wave_ == "sine" else (np.sign(np.sin(ph)) * .6 if wave_ == "square" else 2 / np.pi * np.arcsin(np.sin(ph)))
    a = np.minimum(1, np.arange(n) / (SR * .005)); r = np.exp(-np.arange(n) / SR * (4 / dur))
    return (y * a * r * vol).astype(np.float32)

def noise(dur, fc, vol=.3):
    n = int(dur * SR); X = np.fft.rfft(np.random.randn(n)); fr = np.fft.rfftfreq(n, 1 / SR)
    y = np.fft.irfft(X * np.exp(-((fr - fc) / (fc * .5)) ** 2), n); y /= max(1e-9, np.abs(y).max())
    return (y * np.exp(-np.arange(n) / SR * (5 / dur)) * vol).astype(np.float32)

def put(buf, t, sig):
    i = int(t * SR)
    if 0 <= i < len(buf):
        j = min(len(buf), i + len(sig)); buf[i:j] += sig[:j - i]

def build_audio():
    n = int(END * SR); music, sfx, voice, mask = (np.zeros(n, dtype=np.float32) for _ in range(4))
    # musik latar sesuai adegan
    stealth, calm = [220, 0, 262, 0, 330, 262, 0, 247], [196, 0, 233, 0, 294, 233, 0, 220]
    chase, sad, happy = [220, 262, 330, 392, 330, 262, 220, 196], [330, 247, 196, 147], [392, 494, 587, 0, 784, 587, 494, 0]
    for a, b, st, pat in ((0, 14.4, .32, stealth), (14.4, 20, .14, chase), (20, 31, .32, calm), (31, 35, .14, chase), (35.5, 38, .4, sad), (38, END, .24, happy)):
        for k, t in enumerate(np.arange(a, b, st)):
            f = pat[k % len(pat)]
            if f:
                put(music, t, tone(f, f * .995, .2, "tri", .11))
    # efek suara
    rep = lambda a, b, st, fn: [fn(t) for t in np.arange(a, b, st)]
    tick = lambda t: put(sfx, t, noise(.04, 3000, .15))
    thump = lambda t: put(sfx, t, tone(110, 60, .1, "sine", .3))
    nib = lambda t: put(sfx, t, tone(900 + np.random.rand() * 300, 600, .05, "square", .06))
    def sting(t): put(sfx, t, tone(700, 500, .15, "square", .1)); put(sfx, t + .15, tone(500, 350, .25, "square", .1))
    rep(3, 6, .2, tick); rep(6.3, 13, .22, nib); rep(8.3, 13, .55, thump); sting(13)
    put(sfx, 14.5, noise(.7, 900, .3)); put(sfx, 14.5, tone(200, 900, .7, "sine", .1))
    rep(14.6, 16, .07, tick); put(sfx, 15.5, tone(110, 60, .15, "sine", .4)); rep(16.7, 20, .18, thump)
    put(sfx, 24.2, tone(300, 900, .08, "sine", .3)); rep(24.3, 27.8, .2, tick); rep(28.1, 28.5, .1, nib)
    sting(30.4); rep(31.3, 35, .14, thump); rep(28.6, 34, .07, tick)
    put(sfx, 35, tone(200, 50, .3, "sine", .6)); put(sfx, 35, noise(.15, 400, .4))
    for k, f in enumerate((880, 740, 620)):
        put(sfx, 35.5 + k * .25, tone(f, f, .4, "tri", .16))
    # dialog
    os.makedirs(TMP, exist_ok=True); subs = []
    for i, (who, st, win, text) in enumerate(LINES):
        y = synth(i, who, win, text); put(voice, st, y)
        i0, i1 = int(st * SR), min(n, int(st * SR) + len(y)); mask[i0:i1] = 1
        subs.append((who, st, st + len(y) / SR + .25, text))
        if i + 1 < len(LINES) and st + len(y) / SR > LINES[i + 1][1]:
            print(f"PERINGATAN: dialog {i + 1} bertabrakan dengan dialog berikutnya")
    k = np.ones(SR // 10) / (SR // 10); mask = np.convolve(mask, k, mode="same")[:n]
    mix = music * (1 - .55 * mask) + sfx * (1 - .3 * mask) + voice * 1.1
    mix /= max(1.0, np.abs(mix).max() / .95)
    with wave.open("audio.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return subs

# ---------------- SUBTITLE & VIDEO ----------------
F_SUB, F_TITLE = font(64), font(96)

def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f) <= maxw:
            cur = test
        else:
            lines.append(cur); cur = w
    return lines + [cur]

def overlay(img, t, subs):
    d = ImageDraw.Draw(img)
    if t < 2.5:
        d.text((OUT_W // 2, 230), "Kucing vs Tikus", font=F_TITLE, fill=(255, 255, 255), anchor="mm", stroke_width=8, stroke_fill=(0, 0, 0))
    for who, a, b, text in subs:
        if a <= t < b:
            lines = wrap(d, text, F_SUB, 900); y = 1420 - (len(lines) - 1) * 40
            for ln in lines:
                d.text((OUT_W // 2, y), ln, font=F_SUB, fill=VOICES[who]["color"], anchor="mm", stroke_width=7, stroke_fill=(0, 0, 0)); y += 82

def main():
    subs = build_audio()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-i", "audio.wav", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "kucing-tikus.mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(END * FPS)
    for f in range(total):
        t = f / FPS
        img = render(t).resize((OUT_W, OUT_H), Image.BICUBIC)
        overlay(img, t, subs)
        p.stdin.write(img.tobytes())
        if f % 150 == 0:
            print(f"frame {f}/{total}", flush=True)
    p.stdin.close(); p.wait()
    print("Selesai: kucing-tikus.mp4")

if __name__ == "__main__":
    main()
