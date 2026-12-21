# Instagram autopilot (free)

Posts one AI-made Reel or carousel a day to Instagram, using only free services:
GitHub Actions (runs the job), GitHub Pages (hosts the media), free AI images (Pollinations),
optional free AI voice (edge-tts), and the official Instagram API.

Claude writes the posts (posts.json) once a month. Everything else runs by itself.

## One-time setup (about 30-45 minutes, needs you)

1. **Instagram:** create the account, then Settings > Account type and tools > Switch to professional account (Creator).
2. **GitHub:** create a free account and a **public** repository (for example `aitricks-autopilot`).
   Upload every file from this folder, including the hidden `.github` folder.
3. **GitHub Pages:** repo Settings > Pages > Deploy from a branch > `main` / `docs`. Your media URL will be
   `https://<github-user>.github.io/<repo>/media`.
4. **Meta developer app (free):** at developers.facebook.com create an app with the Instagram API use case.
   New apps only offer "Unified login": create a system-user access token (starts with `EAA`, never expires) with
   `instagram_basic` and `instagram_content_publish` (plus insights if offered). Older apps may give an Instagram-login
   token (`IGAA...`). `ig.py` detects the type and uses the right API, and finds the Instagram account id itself.
   The app can stay in development mode because it only posts to your own account.
5. **Secrets:** repo Settings > Secrets and variables > Actions.
   - Secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`
   - Variables: `HANDLE` (e.g. `@aitricks.daily`), `MEDIA_BASE_URL` (from step 3), `POSTING_ENABLED` = `false`
6. **Test:** Actions > Daily Instagram post > Run workflow. With `POSTING_ENABLED=false` it builds the media and
   prints what it would post, without posting. Share the run log or media with Claude to check.
7. **Go live:** set `POSTING_ENABLED` to `true`. It then posts every day at 17:00 UTC (21:00 Tbilisi).

## Keep it running

- A system-user token (`EAA...`) does not expire. An Instagram-login token (`IGAA...`) lasts about 60 days: replace the `IG_ACCESS_TOKEN` secret before then.
- Errors show up as annotations on the failed run (tokens are always hidden).
- When the queue runs low, ask Claude for the next 30 posts and replace `posts.json`.
- Optional: put a royalty-free track at `music.mp3` for background audio, or set variable `VOICE` = `1` for an AI voice.

## Limits of the free setup

- The API cannot add Instagram's trending or licensed music; posts use silence, your `music.mp3`, or AI voice.
- Real text-to-video AI (Veo, Kling, Sora and similar) has no free automatable API, so videos are animated AI
  images with text. Their free apps can still be used by hand for an occasional special post.
- Instagram allows up to 100 API posts a day; this posts 1.

## Post schedule fields

Each post in `posts.json` has `post_on` (planned date, one a day at 21:00 Tbilisi) and `needs` (what must be done first).
The job posts the next unposted id, but never before its `post_on` date. Queue ends 2027-01-05: ask Claude
for the next batch around 2026-12-31. Optional `image_on` makes the Drive image lookup use another date
(used for posts 1–8 after the start moved to Dec 21).

## Images, dates and safety checks
- Backgrounds come first from your own images in Drive "Ai Phonehacks > 02 Images" (needs the `GDRIVE_SA_JSON` secret). Name them `YYYY-MM-DD.png` (all slides of the post planned that day) or `YYYY-MM-DD_s2.png` (only slide 2). Otherwise backgrounds use Nano Banana (`gemini-2.5-flash-image`, about $0.04 per image, paid from the Cloud credits) when the `GEMINI_API_KEY` secret is set. If it fails, free Pollinations is used, then a plain gradient.
- A post is only built and posted on or after its `post_on` date (Tbilisi time), so PRs with future posts can be merged early.
- The job stops if the `HANDLE` variable is empty, and after posting it checks the post is live. Any failure fails the job, and GitHub emails you.
- Before building, the job checks how many slides have a Drive image and notes `AI images needed: true/false`. Nano Banana is called only for the missing ones, and never if the repo variable `PAID_IMAGES` is `false` (then free Pollinations is used). Each post's `sources.json` lists the Drive files it used.
- Used images: Duet (or you) can move files listed in `sources.json` into `02 Images/used`. The job only reads files directly in 02 Images, so moved files are never reused.
- Only one image per date in 02 Images: if two files share a name, either one may be used.
- `Test media (never posts)` builds one carousel as a downloadable artifact, with no Instagram access.
- `Save insights (read-only)` runs nightly at 00:00 Tbilisi and writes likes, comments, reach, saves, shares and views per post to `insights.csv`. Duet reads it for a daily email (12:00) and a weekly report (Mondays 10:00), and Claude uses it to adjust the next week's topics and formats.

## Security (all free for a public repo)
- Secret scanning and push protection: on. Dependabot alerts and CodeQL default setup: on. Paid extras (AI scan, Copilot, larger runners) stay off.
- Keys live only in Actions secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY`, `GDRIVE_SA_JSON`. Never commit key files.
