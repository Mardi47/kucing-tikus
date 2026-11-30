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
