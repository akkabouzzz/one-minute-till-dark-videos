#!/usr/bin/env python3
"""Make a vertical scary-story Short (1080x1920) from a story JSON file.

Usage: python3 make_short.py story.json out.mp4

story.json:
{
  "title": "Don't Answer the Second Knock",
  "cards": [
    {"text": "My grandmother had one rule...", "dur": 4.5},
    {"text": "Three slow knocks.", "dur": 5, "knocks": 3, "accent": true}
  ]
}
"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/ofl/crimsontext/"
SERIF = FONT_DIR + "CrimsonText-Regular.ttf"
SERIF_BOLD = FONT_DIR + "CrimsonText-SemiBold.ttf"
SERIF_ITALIC = FONT_DIR + "CrimsonText-Italic.ttf"
CHANNEL = "ONE MINUTE TILL DARK"
TEXT = (236, 230, 218)
DIM = (150, 140, 130)
RED = (224, 71, 92)


def background():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / W) ** 2 + ((y - H * 0.47) / (H * 0.62)) ** 2)
    glow = np.clip(1 - d * 1.5, 0, 1) ** 2
    img = np.zeros((H, W, 3), np.float32)
    img[..., 0] = 4 + 30 * glow
    img[..., 1] = 2 + 10 * glow
    img[..., 2] = 3 + 13 * glow
    rng = np.random.default_rng(7)
    img += rng.normal(0, 3.0, (H, W, 1))
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def wrap(draw, text, font, maxw):
    lines, line = [], ""
    for word in text.split():
        test = (line + " " + word).strip()
        if draw.textlength(test, font=font) <= maxw:
            line = test
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def card(bg, text, size=80, font_path=SERIF, color=TEXT, sub=None):
    img = bg.copy()
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, size)
    lines = wrap(d, text, font, 880)
    lh = int(size * 1.3)
    total = lh * len(lines) + (int(size * 0.9) if sub else 0)
    y = int(H * 0.46 - total / 2)
    for ln in lines:
        d.text((W / 2, y), ln, font=font, fill=color, anchor="ma")
        y += lh
    if sub:
        sf = ImageFont.truetype(SERIF_ITALIC, 44)
        d.text((W / 2, y + 30), sub, font=sf, fill=DIM, anchor="ma")
    tf = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
    tag = "   ".join(CHANNEL)  # letter-spaced
    tag = CHANNEL
    d.text((W / 2, H - 230), " ".join(tag), font=tf, fill=(110, 100, 95), anchor="ma")
    return img


def audio(cards, total):
    n = int(total * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(3)
    brown = np.cumsum(rng.normal(0, 1, n))
    k = 4000
    brown -= np.convolve(brown, np.ones(k) / k, mode="same")
    brown /= np.max(np.abs(brown)) + 1e-9
    lfo = 0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t)
    drone = 0.35 * brown * lfo + 0.18 * np.sin(2 * np.pi * 55 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * t))
    drone += 0.08 * np.sin(2 * np.pi * 82.4 * t + 0.5 * np.sin(2 * np.pi * 0.3 * t))
    fade = np.minimum(1, np.minimum(t / 2.0, (total - t) / 2.5))
    out = drone * np.clip(fade, 0, 1) * 0.5
    start = 0.0
    for c in cards:
        for i in range(c.get("knocks", 0)):
            at = start + 0.9 + i * 0.85
            m = int(0.35 * SR)
            s = int(at * SR)
            if s + m > n:
                continue
            kt = np.arange(m) / SR
            thud = np.sin(2 * np.pi * 75 * kt) * np.exp(-kt * 28)
            click = rng.normal(0, 1, m) * np.exp(-kt * 90) * 0.5
            out[s:s + m] += 0.9 * (thud + click)
        start += c["dur"]
    out = np.clip(out / max(1.0, np.max(np.abs(out)) / 0.9), -1, 1)
    return (out * 32767).astype(np.int16)


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def main(story_path, out_path):
    story = json.load(open(story_path))
    cards = [{"text": story["title"], "dur": 3.5, "title": True}] + story["cards"] + [
        {"text": "A new story every night.", "dur": 3.5, "end": True}]
    total = sum(c["dur"] for c in cards)
    bg = background()
    tmp = tempfile.mkdtemp(prefix="short_")
    parts = []
    for i, c in enumerate(cards):
        if c.get("title"):
            img = card(bg, c["text"], 104, SERIF_BOLD, TEXT, sub="a one-minute story")
        elif c.get("end"):
            img = card(bg, c["text"], 72, SERIF_ITALIC, DIM, sub="Follow if you dare.")
        else:
            img = card(bg, c["text"], 84 if len(c["text"]) < 60 else 72, SERIF,
                       RED if c.get("accent") else TEXT)
        png = os.path.join(tmp, f"c{i:02d}.png")
        img.save(png)
        dur = c["dur"]
        part = os.path.join(tmp, f"p{i:02d}.mp4")
        tmpout = os.path.join(tmp, f"p{i:02d}.tmp.mp4")
        vf = (f"format=yuv420p,loop=-1:1,trim=duration={dur},"
              f"fade=t=in:st=0:d=0.45,fade=t=out:st={dur - 0.45}:d=0.45")
        run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", png, "-vf", vf,
             "-r", str(FPS), "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", tmpout])
        os.rename(tmpout, part)
        parts.append(part)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    video = os.path.join(tmp, "video.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video])
    wav = os.path.join(tmp, "audio.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(audio(cards, total).tobytes())
    final_tmp = out_path + ".tmp.mp4"
    run(["ffmpeg", "-y", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
         "-movflags", "+faststart", final_tmp])
    os.rename(final_tmp, out_path)
    print(out_path, f"{total:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
