"""Comment today's preview (links and caption) on the "Daily post preview" issue, so GitHub emails Giorgi.
Also warns there when the queue is almost empty."""
import json, os, subprocess
from post import BASE, ROOT, next_post, public_reel, wait_public
from sound import mean_volume

TITLE = "Daily post preview"
WARN_AT = 7  # warn when this many posts or fewer are left after today's


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout.strip()


def preview_text(post):
    folder, media = ROOT / "docs" / "media" / str(post["id"]), f"{BASE}/{post['id']}"
    if post["type"] == "reel":
        url = public_reel(f"{media}/reel.mp4", folder / "reel.mp4")
        body = f"**[Watch the Reel]({url})** (sound check passed: {mean_volume(folder / 'reel.mp4')} dB)"
    else:
        urls = [f"{media}/slide_{i + 1}.jpg" for i in range(len(post["slides"]))]
        for u in urls:
            wait_public(u)
        body = "\n".join(f'<img src="{u}" width="220">' for u in urls)
    return (f"@{os.environ['GH_REPO'].split('/')[0]} Post #{post['id']} for {post.get('post_on', 'today')}: "
            f"**{post['title']}**\n\n{body}\n\nCaption: {post['caption']}\n\n"
            f"It goes out at about {post.get('at', '21:00')} Tbilisi. If something is wrong, tell Claude before then.")


def queue_warning(posts, state, today_post):
    """A line for the daily comment when posts are running out, or None."""
    left = [p for p in posts if p["id"] not in state["posted"] and p is not today_post and not p.get("at")]
    if len(left) > WARN_AT:
        return None
    if not left:
        return ("⚠️ **The queue is empty.** " + ("This is the last post. " if today_post else "Nothing will be posted. ")
                + "Ask Claude for the next batch.")
    return (f"⚠️ **Only {len(left)} posts left after today's** (last one: {max(p.get('post_on', '') for p in left)}). "
            "Ask Claude for the next batch.")


def main():
    posts = json.loads((ROOT / "posts.json").read_text())
    state = json.loads((ROOT / "state.json").read_text())
    pid = os.environ.get("POST_ID", "").strip()
    post = next(p for p in posts if str(p["id"]) == pid) if pid else next_post(posts, state)
    warning = None if pid else queue_warning(posts, state, post)
    if not post and not warning:
        return
    text = preview_text(post) if post else f"@{os.environ['GH_REPO'].split('/')[0]} No post is planned for today."
    if warning:
        text += "\n\n" + warning
    issues = json.loads(gh("issue", "list", "--state", "open", "--json", "number,title", "--limit", "100"))
    num = next((str(i["number"]) for i in issues if i["title"] == TITLE), None)
    if not num:
        num = gh("issue", "create", "--title", TITLE, "--body", "Each morning's post preview arrives here as a comment.").rsplit("/", 1)[-1]
    print(gh("issue", "comment", num, "--body", text))


if __name__ == "__main__":
    main()
