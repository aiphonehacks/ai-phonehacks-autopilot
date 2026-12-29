"""Save engagement for every published post to insights.csv (read-only, never posts).

Uses the same IG_USER_ID / IG_ACCESS_TOKEN as post.py. Likes and comments always work;
reach, saves, shares and views need the token's instagram_business_manage_insights permission,
and are left empty if it is missing. post_id is "manual" for posts Giorgi made by hand.
insights_history.csv keeps one row per post and night. Claude and Duet read both files.
"""
import csv, datetime, json, os, sys
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
from ig import API, TOKEN, resolve_user
HISTORY = ROOT / "insights_history.csv"
METRICS = ["reach", "saved", "shares", "views", "total_interactions"]
REEL_METRICS = {"ig_reels_avg_watch_time": "avg_watch_sec", "reels_skip_rate": "skip_rate"}  # API name: column


def fail(msg):
    """Error as a GitHub annotation, with the token hidden."""
    print("::error::" + (str(msg).replace(TOKEN, "***") if TOKEN else str(msg))[:900])
    sys.exit(1)


def get(path, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"{API}/{path}", params=params, timeout=60)
    return r.json() if r.ok else {"error": r.text[:200]}


def insights(mid):
    for metrics in (METRICS, ["reach", "saved"]):
        d = get(f"{mid}/insights", metric=",".join(metrics))
        if "data" in d:
            return {m["name"]: m["values"][0]["value"] for m in d["data"]}
    print(f"no insights for {mid}: {d.get('error', '')}")
    return {}


def reel_insights(mid):
    """Average seconds watched and skip rate, one call each, so one missing metric never costs the other. Empty if not given."""
    out = {}
    for metric, col in REEL_METRICS.items():
        try:
            v = get(f"{mid}/insights", metric=metric)["data"][0]["values"][0]["value"]
            out[col] = round(v / 1000, 1) if col == "avg_watch_sec" else v  # the API gives milliseconds
        except (KeyError, IndexError, TypeError):
            pass
    return out


def save_history(rows, today):
    """Add today's numbers per post, so posts can be compared at the same age (a new post always has fewer)."""
    cols = ["stats_date", "age_days", "post_id", "type", "likes", "comments", *METRICS, *REEL_METRICS.values(), "followers", "permalink"]
    old = []
    if HISTORY.exists():
        with open(HISTORY, newline="") as f:
            old = [r for r in csv.DictReader(f) if r["stats_date"] != today.isoformat()]  # a rerun replaces its day
    new = [{**r, "stats_date": today.isoformat(), "age_days": (today - datetime.date.fromisoformat(r["date"])).days}
           for r in rows]
    with open(HISTORY, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(old + new)


def main():
    if not TOKEN:
        fail("IG_ACCESS_TOKEN missing")
    user, note = resolve_user()
    print(f"::notice::{note}")
    if not user:
        fail(note)
    posts = {p["title"]: p for p in json.loads((ROOT / "posts.json").read_text())}
    rows, url = [], f"{user}/media"
    params = {"fields": "id,caption,media_type,timestamp,permalink,like_count,comments_count", "limit": 50}
    d = get(url, **params)
    if "error" in d:
        odd = sum(1 for c in TOKEN if not c.isalnum())
        fail(f"Instagram API error: {d['error']} | token check: length {len(TOKEN)}, starts with {TOKEN[:4]!r}, "
             f"non-letter/digit chars {odd}")
    followers = get(user, fields="followers_count").get("followers_count", "")
    for m in d.get("data", []):
        cap = (m.get("caption") or "").split("\n")[0]
        pid = next((p["id"] for p in posts.values() if p["caption"].strip().split("\n")[0] == cap), "manual")
        rows.append({"date": m["timestamp"][:10], "post_id": pid, "type": m.get("media_type", ""),
                     "likes": m.get("like_count", ""), "comments": m.get("comments_count", ""),
                     **{k: "" for k in [*METRICS, *REEL_METRICS.values()]}, **insights(m["id"]),
                     **(reel_insights(m["id"]) if m.get("media_type") == "VIDEO" else {}), "followers": followers,
                     "caption": cap[:80], "permalink": m.get("permalink", "")})
    cols = ["date", "post_id", "type", "likes", "comments", *METRICS, *REEL_METRICS.values(), "caption", "permalink"]
    with open(ROOT / "insights.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        rows.sort(key=lambda r: r["date"])
        w.writerows(rows)
    save_history(rows, datetime.datetime.now(datetime.timezone.utc).date())
    print(f"saved {len(rows)} posts to insights.csv")


if __name__ == "__main__":
    main()
