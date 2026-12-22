"""Sound check for Reels: a silent Reel must never be posted."""
import re, subprocess

SILENT_BELOW_DB = -50.0  # our voice Reels average about -20 dB; pure silence is -91 dB


def mean_volume(path):
    """Average volume in dB, or None if the file has no audio track."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
    return float(m.group(1)) if m else None


def check_sound(path):
    """Return the average volume, or raise if the Reel is silent."""
    db = mean_volume(path)
    if db is None or db < SILENT_BELOW_DB:
        raise RuntimeError(f"Reel has no sound ({'no audio track' if db is None else f'{db} dB'}): {path}")
    print(f"::notice::Sound check ok: {db} dB")
    return db
