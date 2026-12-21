"""Save engagement for every published post to insights.csv (read-only, never posts).

Uses the same IG_USER_ID / IG_ACCESS_TOKEN as post.py. Likes and comments always work;
reach, saves, shares and views need the token's instagram_business_manage_insights permission,
and are left empty if it is missing. Claude reads insights.csv to plan the next week.
"""
import csv, json, os, sys
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
API = "https://graph.instagram.com/" + os.environ.get("GRAPH_VERSION", "v24.0")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip().strip("\"'")
USER = os.environ.get("IG_USER_ID", "").strip().strip("\"'") or "me"
METRICS = ["reach", "saved", "shares", "views", "total_interactions"]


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


def main():
    if not TOKEN:
        fail("IG_ACCESS_TOKEN missing")
    posts = {p["title"]: p for p in json.loads((ROOT / "posts.json").read_text())}
    rows, url = [], f"{USER}/media"
    params = {"fields": "id,caption,media_type,timestamp,permalink,like_count,comments_count", "limit": 50}
    d = get(url, **params)
    if "error" in d:
        odd = sum(1 for c in TOKEN if not c.isalnum())
        fail(f"Instagram API error: {d['error']} | token check: length {len(TOKEN)}, starts with {TOKEN[:4]!r}, "
             f"non-letter/digit chars {odd}")
    for m in d.get("data", []):
        cap = (m.get("caption") or "").split("\n")[0]
        pid = next((p["id"] for p in posts.values() if p["caption"].strip().split("\n")[0] == cap), "")
        rows.append({"date": m["timestamp"][:10], "post_id": pid, "type": m.get("media_type", ""),
                     "likes": m.get("like_count", ""), "comments": m.get("comments_count", ""),
                     **{k: "" for k in METRICS}, **insights(m["id"]),
                     "caption": cap[:80], "permalink": m.get("permalink", "")})
    cols = ["date", "post_id", "type", "likes", "comments", *METRICS, "caption", "permalink"]
    with open(ROOT / "insights.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["date"]))
    print(f"saved {len(rows)} posts to insights.csv")


if __name__ == "__main__":
    main()
