# Instagram autopilot (@ai.phonehacks)

Posts one AI-made Reel or carousel a day to Instagram at 17:00 UTC (21:00 Tbilisi), using only free services:
GitHub Actions (runs the jobs), GitHub Pages (hosts the media from `docs/`), Giorgi's Gemini images from Drive,
free AI voice (edge-tts) and the official Instagram API.

Live since Dec 21, 2026. Claude writes the posts (`posts.json`) in batches, tests them in a PR and
merges posts, media and small fixes itself (Giorgi's choice, Dec 29). Access, secrets and paid tools still need Giorgi's yes. The daily routine for people (Giorgi, Duet) lives in the Drive doc
"How we work – guide" (folder "Ai Phonehacks"), not here.

## Files

| File | What it does |
|---|---|
| `posts.json` | Post queue. Each post has `id`, `type` (reel/carousel), `slides`, caption, `post_on`, optional `image_on`, `at` (extra Reel). |
| `state.json` | Ids already posted, so nothing posts twice. Written by the job. |
| `make_media.py` | Builds slides/Reel for the next post into `docs/media/<id>/`. |
| `sound.py` | Sound check: a silent Reel is never built or posted. |
| `post.py`, `ig.py` | Publishes via the Instagram API and checks the post is live. |
| `preview.py` | Comments the morning preview link on the "Daily post preview" issue. |
| `status.py` | Writes `status.json` after every daily run: posted or failed, link, AI label, error, posts left. |
| `insights.py` | Nightly stats into `insights.csv` (latest) and `insights_history.csv` (one row per post and night). |
| `flow_clips/` | Optional Flow clips added through a PR (see "Flow clips"). |
| `docs/media/` | Media served by GitHub Pages; Instagram downloads it from there. Written by the job. |

## Workflows

- **Daily Instagram post** (17:00 UTC; GitHub starts it about 30 minutes late, so posts go live around
  21:30–21:40 Tbilisi): builds the next unposted post, never before its `post_on` date
  (Tbilisi time), pushes the media, posts with Instagram's AI label
  (`is_ai_generated`), saves the id to `state.json` right away, then checks the post is live and has the AI label.
  The result of the last 14 runs is saved in `status.json`, also after a failure, so Duet and Claude can read it
  without the Actions page: https://raw.githubusercontent.com/aiphonehacks/ai-phonehacks-autopilot/main/status.json.
  Any failure fails the job and GitHub emails you.
  Manual run with `repost_id` = post an already-posted id again from its saved media (delete the old one in
  Instagram first). It never touches the queue.
- **Extra Reels at 13:00** (same workflow, second schedule at 08:45 UTC, so it lands around 13:00 to 13:30 Tbilisi): posts a
  finished video, such as a Flow Reel, next to the daily post. Add it in a PR: the video as `docs/media/<id>/reel.mp4` and an
  entry in `posts.json` with `"at": "13:00"`, `post_on`, no `slides`, and an id from 102 up (102 = Reel B, 103 = Reel C). It
  goes through the same sound check, AI label, `state.json` and `status.json` as the daily post. The evening run never
  takes these, and they don't count in `posts_left`. If the run fails, start the workflow by hand with `slot` = `13:00`;
  otherwise the next day's run tries again. Days without an extra Reel post nothing and leave `status.json` alone.
- **Save insights (read-only)** (00:00 Tbilisi): writes likes, comments, reach, saves, shares and views per
  post to `insights.csv`, with `manual` as post_id for posts made by hand (Reel A). `insights_history.csv` keeps every
  night's numbers with the post's age in days, so posts are compared at the same age. Reach, saves, shares and views need
  `instagram_manage_insights` on the token (there since Dec 26); without it they stay empty. Duet reads it for its daily and weekly emails.
  For Reels it also saves `avg_watch_sec` (average seconds watched) and `skip_rate`, and `insights_history.csv` has the page's `followers`
  that night. Instagram can take up to 48 hours to fill these in, and an empty cell means "not given", not zero.
- **Preview media (never posts)** (`test-media.yml`, scheduled 08:30, arrives around 09:20 Tbilisi): builds today's post, checks the
  Reel's sound, saves the media and comments the link on the "Daily post preview" issue, so GitHub emails Giorgi.
  The 21:00 job posts exactly that media; if the morning build failed, it builds again. Manual run with
  `post_id` = rebuild that post. It has no Instagram access.

## Settings (repo Settings > Secrets and variables > Actions)

- Secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY`, `GDRIVE_SA_JSON`. Never commit key files.
- Variables: `HANDLE` (job stops if empty), `MEDIA_BASE_URL`, `POSTING_ENABLED` (`false` = dry run),
  `VOICE` (`1` = AI voice), `PAID_IMAGES` (`false` = never call paid Nano Banana; current setting).
- `IG_ACCESS_TOKEN` is a Meta system-user token (`EAA…`, never expires, "Unified login" app, uses
  graph.facebook.com). `ig.py` also accepts an Instagram-login token (`IGAA…`, lasts ~60 days) and finds the
  account id itself.

## Images

Background order per slide:
1. Giorgi's image in Drive "Ai Phonehacks > 02 Images": `YYYY-MM-DD.png` (all slides of the post planned that
   day) or `YYYY-MM-DD_s2.png` (slide 2 only). Keep one file per date. `image_on` overrides the date
   (posts 1–8, after the start moved to Dec 21).
2. Nano Banana (`gemini-3.1-flash-lite-image`, ~$0.034/image from Cloud credits), only for slides with no Drive
   image and only if `PAID_IMAGES` is not `false`.
3. Backup, free: one of Giorgi's images from an earlier day (from `02 Images` or its `used` subfolder), the same
   for the whole post, never one kept for a coming post.
4. A plain gradient, only if there is no earlier image or Drive can't be read.

Slide look: the image is never blurred; a dark one is brightened (`brighten`) and each slide shows a different part of
it (`reframe`), so the picture changes with the text. The first slide's text is black on a yellow panel, the others white on a dark
panel, and long text shrinks to fit.

A daily post with `"finished": true` has a ready video in `docs/media/<id>/reel.mp4`, added in a PR, and is never rebuilt. #13 (Jan 2) is the
first: a test of an animated phone demo, to compare with the other Reels before making more.

Images are built once per post (a `.built` marker) and reused on reruns. Each post's `sources.json` lists the
Drive files used. Used files can stay in `02 Images`; the job also reads `02 Images/used` for the backup. The robot
account is read-only.

Reels zoom in slowly from the centre, so the page name and slide number at the bottom stay in view.

## Flow clips (Reels only)

A Flow (Veo) clip replaces the still image and the slow zoom as a moving background; the text, page name and slide
number go on top and stay still. Per slide, a clip comes before any image:

- Names are like the images: `YYYY-MM-DD.mp4` (the whole Reel) or `YYYY-MM-DD_s1.mp4` (slide 1 only). Vertical 9:16.
- Where: `flow_clips/` in this repo (added by Claude in a PR, wins over Drive) or Drive "01 Flow videos".
  Finished Reels there (`..._reelB_READY.mp4`) are never used as clips.
- One clip runs on across the slides and starts again at a slide change when it is used up. A clip shorter than one
  slide is slowed down. The clip's own sound is not used.
- No clip, or a clip that can't be read: the Reel is built with images as before. Carousels never use clips.
- Cost: Veo 3.1 Lite, 8 seconds, was 10 of the included Flow credits (Dec 29, 2026).

The robot account needs read access (Viewer) to "01 Flow videos" and "03 Music". Without it both are skipped.

## Audio

Flow Music from Drive "03 Music" plays quietly under the voice (average -34 dB, fade-out at the end). A post can name
its track (`"music": "clean-tech"`), otherwise the tracks take turns. Each voice file is checked for silence before
music is added. `sources.json` lists the clips and the track used.

AI voice (`VOICE=1`) or a royalty-free `music.mp3` in the repo root; a Reel needs one of them. The free voice
service sometimes drops the connection, so each slide is tried 4 times, and if that fails the whole Reel is voiced
again with the next of 4 voices (`VOICE_NAMES`; `sources.json` says which one was used). If all fail, or the Reel is quieter
than -50 dB, the job fails and nothing is posted: run the workflow again later that day. The API cannot add
Instagram's licensed music. Finished Flow Reels are posted by the 13:00 run (see "Workflows").

## Queue

Current queue: posts #1–26, Dec 21 to Jan 15 (all Reels from #10 on, because the
first two carousels, #3 and #6, reached nobody), plus Reels B (Dec 31) and C (Jan 6) at 13:00. The next batch (from Jan 16) is due by Jan 13.
Style since Dec 29: the problem or result in the first line, one trick per Reel in 4 to 6 short slides, a last slide that says who to
send it to, and a caption that starts with words people search for. `say` is the spoken version of a slide with menu arrows or numbers.
When the queue is empty the job stays
green and posts nothing; the morning comment warns once 7 or fewer posts are left after today's. Future-dated posts are safe to merge early.

## Known issues

- `GEMINI_IMAGE_MODEL` defaults to `gemini-3.1-flash-lite-image`, Google's replacement for `gemini-2.5-flash-image`
  (shutdown listed for Mar 15, 2027). It has not been called yet, because `PAID_IMAGES=false`: check one test image
  before turning paid images on.

## Security (free for a public repo)

Secret scanning and push protection, Dependabot alerts and CodeQL default setup are on. Paid extras
(AI scan, Copilot, larger runners) stay off.

## Rebuild from scratch (one-time setup, done Dec 2026)

1. Instagram professional (Creator) account.
2. Public GitHub repo with these files; Pages from `main` / `docs`.
3. Meta developer app with the Instagram API use case; system-user token with `instagram_basic`,
   `instagram_content_publish` and `instagram_manage_insights`. The app can stay in development mode.
4. Add the secrets and variables above, run the daily workflow with `POSTING_ENABLED=false`, check the log,
   then set it to `true`.
