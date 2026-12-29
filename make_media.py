"""Build Reel videos and carousel images from posts.json (free tools only).

Usage: python make_media.py [post_id ...]   (no ids = the next unposted post)
Env:   HANDLE=@yourhandle (required)  AI_IMAGES=1  VOICE=1 (free edge-tts voice)
       GDRIVE_SA_JSON=... (service account key) uses your own images from Drive "02 Images" first,
       named YYYY-MM-DD_sN.png for slide N of the post planned that day, or YYYY-MM-DD.png for all its slides.
       GEMINI_API_KEY=... uses Nano Banana (Gemini image model, paid from Cloud credits); if it is
       missing or fails, one of your earlier Drive images is reused for free, then a plain gradient.
"""
import asyncio, base64, io, json, math, os, re, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps, ImageStat
import requests
from sound import check_sound

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "media"          # docs/ is served free by GitHub Pages
HANDLE = os.environ.get("HANDLE", "").strip()
DRIVE_SA = os.environ.get("GDRIVE_SA_JSON", "").strip()
DRIVE_FOLDER = os.environ.get("DRIVE_FOLDER_ID", "1eoZ5q41OeDe7UGtSSVU0zqkL7NNAIWfD")  # Ai Phonehacks > 02 Images
_drive = {}
PAID_IMAGES = os.environ.get("PAID_IMAGES", "true").strip().lower() != "false"  # repo variable switch
SOURCES = {}  # what each slide's background came from, saved as sources.json
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-lite-image")  # Google's replacement for gemini-2.5-flash-image
AI_IMAGES = os.environ.get("AI_IMAGES", "1") == "1"
VOICE = os.environ.get("VOICE", "0") == "1"
# Tried in this order; each one voices the whole Reel, so the voice never changes halfway.
# The outages are often one overloaded voice, and AndrewMultilingual is the same speaker on another model.
VOICE_NAMES = [os.environ.get("VOICE_NAME", "en-US-AndrewNeural"), "en-US-AndrewMultilingualNeural",
               "en-US-BrianMultilingualNeural", "en-US-GuyNeural"]
FONT_BOLD = next((p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"] if Path(p).exists()), None)
PALETTES = [((20, 24, 82), (128, 40, 180)), ((10, 60, 90), (20, 160, 140)), ((60, 10, 40), (220, 80, 60)),
            ((15, 15, 15), (60, 60, 160))]


def font(size):
    return ImageFont.truetype(FONT_BOLD, size) if FONT_BOLD else ImageFont.load_default()


def gradient(w, h, pid):
    a, b = PALETTES[pid % len(PALETTES)]
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / h
        c = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def drive_session():
    """Read-only Drive session from the service account, plus {file name without extension: id}."""
    if "s" not in _drive:
        _drive["s"], _drive["files"] = None, {}
        if DRIVE_SA:
            try:
                from google.oauth2 import service_account
                from google.auth.transport.requests import AuthorizedSession
                creds = service_account.Credentials.from_service_account_info(
                    json.loads(DRIVE_SA), scopes=["https://www.googleapis.com/auth/drive.readonly"])
                s = AuthorizedSession(creds)
                r = s.get("https://www.googleapis.com/drive/v3/files", timeout=60, params={
                    "q": f"'{DRIVE_FOLDER}' in parents and trashed=false and mimeType contains 'image/'",
                    "fields": "files(id,name)", "pageSize": 1000})
                if not r.ok:
                    try:
                        err = r.json()["error"]
                        why = f"{err.get('message', '')} | reason: {(err.get('errors') or [{}])[0].get('reason', '')}"
                    except Exception:
                        why = r.text[:200]
                    raise RuntimeError(f"{r.status_code} " + why.replace("{", "(").replace("}", ")"))
                _drive["s"] = s
                _drive["files"] = {f["name"].rsplit(".", 1)[0].lower(): f["id"] for f in r.json()["files"]}
                print(f"::notice::Drive: {len(_drive['files'])} images in 02 Images")
            except Exception as e:
                print("::warning::Drive not available, skipping: " + str(e)[:300])
    return _drive["s"], _drive["files"]


def drive_download(fid, w, h):
    r = _drive["s"].get(f"https://www.googleapis.com/drive/v3/files/{fid}", params={"alt": "media"}, timeout=120)
    r.raise_for_status()
    return ImageOps.fit(Image.open(io.BytesIO(r.content)).convert("RGB"), (w, h))


def used_images():
    """{name: id} of images in "02 Images/used" (empty if there is no such folder or it can't be read)."""
    if "used" not in _drive:
        _drive["used"] = {}
        url = "https://www.googleapis.com/drive/v3/files"
        try:
            r = _drive["s"].get(url, timeout=60, params={"fields": "files(id)", "q": f"'{DRIVE_FOLDER}' in parents and "
                                "trashed=false and name='used' and mimeType='application/vnd.google-apps.folder'"})
            r.raise_for_status()
            for folder in r.json()["files"]:
                r = _drive["s"].get(url, timeout=60, params={
                    "q": f"'{folder['id']}' in parents and trashed=false and mimeType contains 'image/'",
                    "fields": "files(id,name)", "pageSize": 1000})
                r.raise_for_status()
                _drive["used"].update({f["name"].rsplit(".", 1)[0].lower(): f["id"] for f in r.json()["files"]})
        except Exception as e:
            print("::warning::02 Images/used not readable: " + str(e)[:200])
    return _drive["used"]


def reused_background(post, w, h):
    """Free backup: an image from an earlier day, the same one for every slide. Never one kept for a coming post."""
    s, files = drive_session()
    day = post.get("image_on") or post.get("post_on") or ""
    if not s:
        return None
    pool = {n: f for n, f in {**used_images(), **files}.items()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}(_s\d+)?", n) and n[:10] < day}
    if not pool:
        return None
    names = sorted(pool)
    names = names[:-1] or names  # skip the newest, it was most likely on yesterday's post
    name = names[post["id"] % len(names)]
    try:
        img = drive_download(pool[name], w, h)
        print(f"No image for {day}: reusing {name}")
        SOURCES.setdefault("drive_reused", []).append(name)
        return img
    except Exception as e:
        print("Reused Drive image failed, using gradient:", str(e)[:200])
        return None


def drive_background(post, i, w, h):
    day = post.get("image_on") or post.get("post_on")  # image_on keeps old image names valid after a date shift
    s, files = drive_session()
    if not (s and day):
        return None
    fid = files.get(f"{day}_s{i + 1}") or files.get(day)
    if not fid:
        return None
    try:
        img = drive_download(fid, w, h)
        print(f"Drive image used for slide {i + 1}")
        SOURCES.setdefault("drive", []).append(next(n for n, v in files.items() if v == fid))
        return img
    except Exception as e:
        print("Drive image failed, falling back:", str(e)[:200])
        return None


def gemini_background(prompt, w, h):
    """One Nano Banana image per slide. Returns None on any failure so we can fall back."""
    if not GEMINI_KEY or not PAID_IMAGES:
        return None
    ratio = "9:16" if h > w * 1.5 else "4:5"
    body = {"contents": [{"parts": [{"text": prompt + ", vertical photo, no text, no letters, no logos"}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}}
    try:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
                          headers={"x-goog-api-key": GEMINI_KEY}, json=body, timeout=120)
        r.raise_for_status()
        for part in r.json()["candidates"][0]["content"]["parts"]:
            data = part.get("inlineData") or part.get("inline_data")
            if data:
                img = Image.open(io.BytesIO(base64.b64decode(data["data"]))).convert("RGB")
                print("Nano Banana image ok")
                SOURCES["nano_banana"] = SOURCES.get("nano_banana", 0) + 1
                return ImageOps.fit(img, (w, h))
        print("Nano Banana returned no image, falling back")
    except Exception as e:
        print("Nano Banana failed, falling back:", str(e)[:200])
    return None


def slide_image(post, i, slide, w, h):
    bg = drive_background(post, i, w, h)
    if bg is None and AI_IMAGES and slide.get("image_prompt"):
        bg = gemini_background(slide["image_prompt"], w, h)
    if bg is None:
        bg = reused_background(post, w, h)
    if bg is None:
        bg = gradient(w, h, post["id"])
    else:
        bg = brighten(reframe(bg, i))
    return Image.alpha_composite(bg.convert("RGBA"), slide_text(post, i, slide, w, h, 0)).convert("RGB")


def reframe(bg, i):
    """One image often serves every slide: show a different part of it each time, so the picture changes with the text."""
    zoom, cx, cy = [(1.0, .5, .5), (1.35, .5, .9), (1.35, .1, .5), (1.35, .9, .6), (1.2, .5, .1), (1.5, .5, .6)][i % 6]
    w, h = bg.size
    cw, ch = int(w / zoom), int(h / zoom)
    x, y = int((w - cw) * cx), int((h - ch) * cy)
    return bg.crop((x, y, x + cw, y + ch)).resize((w, h), Image.LANCZOS)


def brighten(bg, target=105):
    """Lift a dark night-style image so it stands out in the feed. Bright images stay as they are."""
    mean = ImageStat.Stat(bg.convert("L")).mean[0]
    if mean >= target:
        return bg
    gamma = max(0.5, math.log(target / 255) / math.log(max(mean, 1) / 255))
    return ImageEnhance.Color(bg.point([int(255 * (v / 255) ** gamma + 0.5) for v in range(256)] * 3)).enhance(1.2)


def slide_text(post, i, slide, w, h, shade):
    """See-through layer with a light shade, the text on a dark panel, the page name and the slide number."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, shade))
    d = ImageDraw.Draw(img)
    hook = i == 0
    size = 112 if hook else 84
    most = w - 190  # widest line: leaves room for the panel's own edge
    while True:  # shrink only when a long word or a long slide would not fit
        f = font(size)
        lines = []
        for para in slide["text"].split("\n"):
            line = ""
            for word in para.split():
                if line and d.textlength(f"{line} {word}", font=f) > most:
                    lines.append(line)
                    line = word
                else:
                    line = f"{line} {word}".strip()
            lines.append(line)
        lh = int(size * 1.25)
        if size <= 48 or (max(d.textlength(x, font=f) for x in lines) <= most and lh * len(lines) <= h * 0.55):
            break
        size -= 4
    y = (h - lh * len(lines)) // 2
    wide = max(d.textlength(x, font=f) for x in lines)
    d.rounded_rectangle(((w - wide) / 2 - 45, y - 40, (w + wide) / 2 + 45, y + lh * len(lines) + 30), radius=36,
                        fill=(255, 214, 40, 255) if hook else (12, 12, 24, 215))
    for line in lines:
        d.text(((w - d.textlength(line, font=f)) / 2, y), line, font=f, fill=(15, 15, 20) if hook else (255, 255, 255))
        y += lh
    small = font(40)
    d.text((60, h - 120), HANDLE, font=small, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    n = f"{i + 1}/{len(post['slides'])}"
    d.text((w - 60 - d.textlength(n, font=small), h - 120), n, font=small, fill=(255, 255, 255),
           stroke_width=3, stroke_fill=(0, 0, 0))
    return img


async def tts(text, path, voice):
    import edge_tts
    await edge_tts.Communicate(text, voice).save(str(path))


def make_voice(text, path, voice):
    """AI voice for one slide. The free service sometimes drops the connection, so retry."""
    waits = [5, 15, 30]
    for n in range(len(waits) + 1):
        try:
            asyncio.run(tts(text, path, voice))
            return duration_of(path)
        except Exception as e:
            print(f"{voice} attempt {n + 1} failed: {str(e)[:200]}")
            if n == len(waits):
                raise
            time.sleep(waits[n])


def make_voices(post, d):
    """[(file, seconds)] for every slide, all in one voice. Never continues without sound."""
    for voice in VOICE_NAMES:
        try:
            made = []
            for i, s in enumerate(post["slides"]):
                path = d / f"voice_{i + 1}.mp3"
                made.append((path, make_voice(s.get("say", s["text"]), path, voice) + 0.3))
            print(f"::notice::Voice used: {voice}")
            SOURCES["voice"] = voice
            return made
        except Exception:
            print(f"::warning::{voice} is not working, trying the next voice")
    print("::error::AI voice service failed with every voice, so nothing was posted. Run the workflow again later today.")
    raise RuntimeError("AI voice service failed with every voice")


def duration_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def build_reel(post, d):
    segs, voices = [], make_voices(post, d) if VOICE else []
    for i, s in enumerate(post["slides"]):
        img = d / f"slide_{i + 1}.jpg"
        slide_image(post, i, s, 1080, 1920).save(img, quality=92)
        dur = max(2.2, 0.38 * len(s["text"].split()) + 1.0)
        if VOICE:
            dur = voices[i][1]
        frames = int(dur * 30)
        seg = d / f"seg_{i + 1}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(img), "-vf",
                        f"scale=1188:2112,zoompan=z='min(zoom+0.0007,1.06)':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s=1080x1920:fps=30,format=yuv420p",
                        "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(seg)], check=True)
        segs.append(seg)
    lst = d / "segs.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
    video = d / "video_only.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video)], check=True)
    out = d / "reel.mp4"
    music = ROOT / "music.mp3"  # optional: drop a royalty-free track here
    if voices:
        vl = d / "voices.txt"
        vl.write_text("".join(f"file '{v.name}'\nduration {du}\n" for v, du in voices))
        audio = ["-f", "concat", "-safe", "0", "-i", str(vl)]
    elif music.exists():
        audio = ["-stream_loop", "-1", "-i", str(music)]
    else:
        raise RuntimeError("Reel would be silent: set VOICE=1 or add music.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), *audio, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    for p in segs + [lst, video]:
        p.unlink(missing_ok=True)
    check_sound(out)
    print("reel:", out, f"{duration_of(out):.1f}s")


def build_carousel(post, d):
    for i, s in enumerate(post["slides"]):
        slide_image(post, i, s, 1080, 1350).save(d / f"slide_{i + 1}.jpg", quality=92)  # JPEG only for the API
    print("carousel:", d, len(post["slides"]), "slides")


def main():
    if not HANDLE or HANDLE == "@yourhandle":
        sys.exit("HANDLE is empty: set the HANDLE repo variable (e.g. @ai.phonehacks) before building media.")
    from post import next_post
    plist = json.loads((ROOT / "posts.json").read_text())
    posts = {p["id"]: p for p in plist}
    state = json.loads((ROOT / "state.json").read_text()) if (ROOT / "state.json").exists() else {"posted": []}
    if sys.argv[1:]:
        ids = [int(x) for x in sys.argv[1:]]
    else:
        nxt = next_post(plist, state)
        ids = [nxt["id"]] if nxt else []
    for pid in ids:
        post = posts[pid]
        d = OUT / str(pid)
        if not sys.argv[1:] and (d / ".built").exists():
            print(f"post {pid} already built, reusing it (no new AI images)")
            continue
        d.mkdir(parents=True, exist_ok=True)
        day = post.get("image_on") or post.get("post_on")
        _, files = drive_session()
        have = sum(1 for i in range(len(post["slides"])) if files.get(f"{day}_s{i + 1}") or files.get(day))
        need = len(post["slides"]) - have
        print(f"::notice::Post {pid}: {have} slide images from Drive, AI images needed: {'true' if need else 'false'} ({need})"
              + ("" if PAID_IMAGES or not need else ", paid images off, reusing an earlier Drive image"))
        SOURCES.clear()
        (build_reel if post["type"] == "reel" else build_carousel)(post, d)
        (d / "sources.json").write_text(json.dumps(SOURCES, indent=1) + "\n")
        (d / ".built").write_text(post.get("post_on", "") + "\n")


if __name__ == "__main__":
    main()
