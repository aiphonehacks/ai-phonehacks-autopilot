"""Publish the next unposted post to Instagram through the official free Instagram API (Instagram Login).

Needs env: IG_USER_ID, IG_ACCESS_TOKEN, MEDIA_BASE_URL (e.g. https://<you>.github.io/<repo>/media)
Posting only happens when POSTING_ENABLED=true; otherwise it prints what it would post (dry run).
REPOST_ID=<id> posts that already-posted post again from its saved media, without touching the queue.
SLOT=13:00 posts only the finished Reels planned for that time ("at" in posts.json); the normal evening run never takes those.
"""
import datetime, hashlib, json, os, sys, time, urllib.request
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
from sound import check_sound
from ig import API, TOKEN, GIVEN_USER as USER, resolve_user
from status import note
BASE = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
REPOST_ID = os.environ.get("REPOST_ID", "").strip()
SLOT = os.environ.get("SLOT", "").strip()
LIVE = os.environ.get("POSTING_ENABLED", "false").lower() == "true"


def fail(msg):
    """Exit with an error that also shows as a GitHub annotation (readable without the log)."""
    msg = str(msg).replace(TOKEN, "***") if TOKEN else str(msg)
    note(error=msg[:300])
    print(f"::error::{msg[:900]}")
    sys.exit(1)


def call(method, path, **params):
    params["access_token"] = TOKEN
    r = requests.request(method, f"{API}/{path}", data=params if method == "POST" else None,
                         params=params if method == "GET" else None, timeout=60)
    if r.status_code >= 400:
        fail(f"Instagram API error {r.status_code}: {r.text}")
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
    fail(f"Media never became public: {url}")


def public_reel(url, local, minutes=10):
    """Wait until the public Reel is exactly the local file (not an older copy), and return its URL."""
    want = hashlib.sha256(local.read_bytes()).hexdigest()
    url = f"{url}?v={want[:12]}"  # a new address per version, so no cache serves the old video
    for _ in range(minutes * 6):
        try:
            if hashlib.sha256(urllib.request.urlopen(url, timeout=60).read()).hexdigest() == want:
                return url
        except Exception:
            pass
        time.sleep(10)
    fail(f"The current Reel never became public: {url}")


def has_ai_label(media_id):
    """True/False as Instagram reports it, or None if it can't be read. Never fails the job: the post is already out."""
    try:
        r = requests.get(f"{API}/{media_id}", params={"fields": "is_ai_generated", "access_token": TOKEN}, timeout=60)
        label = r.json().get("is_ai_generated") if r.ok else None
    except Exception:
        label = None
    if label is not True:
        print("::warning::AI label " + ("is missing, turn it on in the Instagram app" if label is False else "could not be checked"))
    return label


def wait_container(cid):
    for _ in range(60):
        st = call("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            fail(f"Container failed: {st}")
        time.sleep(10)
    fail("Container timed out")


def today():
    """Today's date in Tbilisi (UTC+4), so post_on dates match the local calendar."""
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=4)).date().isoformat()


def next_post(posts, state, slot=""):
    """First unposted post (by id) whose post_on date is today or earlier. Posts without post_on are always due.
    slot: "" = the daily evening queue; "13:00" = only extra Reels with that "at" time."""
    for p in sorted(posts, key=lambda p: p["id"]):
        if p.get("at", "") != slot:
            continue
        if p["id"] in state["posted"]:
            continue
        if p.get("post_on", "") > today():
            print(f"Next post #{p['id']} is planned for {p['post_on']}; nothing to post today.")
            return None
        return p
    print(f"No extra Reel left for {slot}." if slot else "Queue empty: ask Claude for the next batch of posts.")
    return None


def main():
    posts = json.loads((ROOT / "posts.json").read_text())
    state_path = ROOT / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"posted": []}
    if REPOST_ID:
        # Only something already posted, so a repost can never send a future post early.
        post = next((p for p in posts if str(p["id"]) == REPOST_ID and p["id"] in state["posted"]), None)
        if not post:
            fail(f"REPOST_ID {REPOST_ID} is not an already-posted post")
    else:
        post = next_post(posts, state, SLOT)
    if not post:
        return
    note(post_id=post["id"], title=post["title"])
    global USER
    if LIVE and TOKEN:
        USER, found = resolve_user()
        print(f"::notice::{found}")
    if LIVE and not (USER and TOKEN and BASE):
        missing = [n for n, v in (("IG_USER_ID", USER), ("IG_ACCESS_TOKEN", TOKEN), ("MEDIA_BASE_URL", BASE)) if not v]
        fail("Missing settings (names only): " + ", ".join(missing))
    caption = post["caption"].strip() + f"\n\n{post.get('made_with_ai', 'Visuals and voice')} made with AI. App names are for info only, not sponsored.\n\n" + " ".join("#" + h for h in post["hashtags"][:5])
    media = f"{BASE}/{post['id']}"
    print(f"Next post #{post['id']} ({post['type']}): {post['title']}\n{caption}\n")
    reel = ROOT / "docs" / "media" / str(post["id"]) / "reel.mp4"
    if post["type"] == "reel":
        try:
            check_sound(reel)
        except Exception as e:
            fail(e)
    if not LIVE:
        print("DRY RUN: set POSTING_ENABLED=true to publish.")
        return
    if post["type"] == "reel":
        cid = call("POST", f"{USER}/media", media_type="REELS", video_url=public_reel(f"{media}/reel.mp4", reel),
                   caption=caption, share_to_feed="true", is_ai_generated="true")["id"]
    else:
        kids = []
        for i in range(len(post["slides"])):
            url = f"{media}/slide_{i + 1}.jpg"
            wait_public(url)
            kids.append(call("POST", f"{USER}/media", image_url=url, is_carousel_item="true")["id"])
        for k in kids:
            wait_container(k)
        cid = call("POST", f"{USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption,
                   is_ai_generated="true")["id"]  # AI label: only on the carousel itself, slides reject it
    wait_container(cid)
    res = call("POST", f"{USER}/media_publish", creation_id=cid)
    print("Published media id:", res.get("id"))
    note(published=True)
    # Record it before anything else can fail, so an error below can never make the next run post it again.
    if post["id"] not in state["posted"]:
        state["posted"].append(post["id"])
    state_path.write_text(json.dumps(state, indent=2))
    # Check the post is really live; any error here fails the job and GitHub emails you.
    info = call("GET", res["id"], fields="permalink,media_type,timestamp")
    print("Live:", info.get("permalink"), info.get("media_type"), info.get("timestamp"))
    note(link=info.get("permalink"), ai_label=has_ai_label(res["id"]))


if __name__ == "__main__":
    main()
