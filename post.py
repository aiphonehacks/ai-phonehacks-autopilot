"""Publish the next unposted post to Instagram through the official free Instagram API (Instagram Login).

Needs env: IG_USER_ID, IG_ACCESS_TOKEN, MEDIA_BASE_URL (e.g. https://<you>.github.io/<repo>/media)
Posting only happens when POSTING_ENABLED=true; otherwise it prints what it would post (dry run).
"""
import json, os, sys, time, urllib.request
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
API = "https://graph.instagram.com/" + os.environ.get("GRAPH_VERSION", "v24.0")
USER = os.environ.get("IG_USER_ID", "")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
BASE = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
LIVE = os.environ.get("POSTING_ENABLED", "false").lower() == "true"


def call(method, path, **params):
    params["access_token"] = TOKEN
    r = requests.request(method, f"{API}/{path}", data=params if method == "POST" else None,
                         params=params if method == "GET" else None, timeout=60)
    if r.status_code >= 400:
        sys.exit(f"Instagram API error {r.status_code}: {r.text}")
    return r.json()


def wait_public(url, minutes=10):
    """GitHub Pages needs a minute or two after a commit before the file is live."""
    for _ in range(minutes * 6):
        try:
            if urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20).status == 200:
                return
        except Exception:
            pass
        time.sleep(10)
    sys.exit(f"Media never became public: {url}")


def wait_container(cid):
    for _ in range(60):
        st = call("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Container failed: {st}")
        time.sleep(10)
    sys.exit("Container timed out")


def main():
    posts = json.loads((ROOT / "posts.json").read_text())
    state_path = ROOT / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"posted": []}
    post = next((p for p in sorted(posts, key=lambda p: p["id"]) if p["id"] not in state["posted"]), None)
    if not post:
        print("Queue empty: ask Claude for the next batch of posts.")
        return
    caption = post["caption"].strip() + "\n\nVisuals and voice made with AI. App names are for info only, not sponsored.\n\n" + " ".join("#" + h for h in post["hashtags"][:5])
    media = f"{BASE}/{post['id']}"
    print(f"Next post #{post['id']} ({post['type']}): {post['title']}\n{caption}\n")
    if not LIVE:
        print("DRY RUN: set POSTING_ENABLED=true to publish.")
        return
    if post["type"] == "reel":
        wait_public(f"{media}/reel.mp4")
        cid = call("POST", f"{USER}/media", media_type="REELS", video_url=f"{media}/reel.mp4",
                   caption=caption, share_to_feed="true")["id"]
    else:
        kids = []
        for i in range(len(post["slides"])):
            url = f"{media}/slide_{i + 1}.jpg"
            wait_public(url)
            kids.append(call("POST", f"{USER}/media", image_url=url, is_carousel_item="true")["id"])
        for k in kids:
            wait_container(k)
        cid = call("POST", f"{USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    wait_container(cid)
    res = call("POST", f"{USER}/media_publish", creation_id=cid)
    print("Published media id:", res.get("id"))
    state["posted"].append(post["id"])
    state_path.write_text(json.dumps(state, indent=2))


if __name__ == "__main__":
    main()
