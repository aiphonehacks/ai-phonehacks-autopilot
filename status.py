"""Write status.json: the result of the last daily runs, in one small public file.

Duet and Claude often can't open the GitHub Actions page, but they can read a file:
https://raw.githubusercontent.com/aiphonehacks/ai-phonehacks-autopilot/main/status.json
post.py leaves its details with note(); the workflow then runs this file, also after a failure.
"""
import datetime, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATUS = ROOT / "status.json"
RUN = ROOT / ".run.json"  # details of the current run only, never committed
KEEP = 14  # runs kept in status.json, newest first


def note(**details):
    """Remember details of this run for status.json."""
    old = json.loads(RUN.read_text()) if RUN.exists() else {}
    RUN.write_text(json.dumps({**old, **details}))


def result(run, job):
    if run.get("published"):
        return "posted" if job == "success" else "posted, but a later step failed"
    if job != "success":
        return "failed, nothing posted"
    if not run.get("post_id"):
        return "no post was due"
    return "test run, nothing posted"


def main():
    run = json.loads(RUN.read_text()) if RUN.exists() else {}
    job = os.environ.get("JOB_STATUS", "")
    if os.environ.get("SLOT") and job == "success" and not run.get("post_id"):
        return  # no extra Reel today: don't hide the evening result behind an empty entry
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=4)
    entry = {"time_tbilisi": now.strftime("%Y-%m-%d %H:%M"),
             "result": result(run, job),
             **{k: run[k] for k in ("post_id", "title", "link", "ai_label", "error") if k in run},
             "log": os.environ.get("RUN_URL", "")}
    if job != "success" and "error" not in entry:
        entry["error"] = "a step outside post.py failed, see the log"
    posts = json.loads((ROOT / "posts.json").read_text())
    posted = json.loads((ROOT / "state.json").read_text())["posted"]
    left = [p for p in posts if p["id"] not in posted and not p.get("at")]  # the daily queue only
    old = json.loads(STATUS.read_text())["runs"] if STATUS.exists() else []
    STATUS.write_text(json.dumps({
        "posts_left": len(left), "last_planned_post": max((p.get("post_on", "") for p in left), default=""),
        "runs": [entry, *old][:KEEP]}, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(entry, ensure_ascii=False))


if __name__ == "__main__":
    main()
