# YouTube Monetization Watcher

Tracks a YouTube channel's progress toward the YouTube Partner Program (YPP) thresholds and writes a simple status report, by hand or every day through GitHub Actions.

**Status:** v0.1.0 · **License:** MIT · **Python:** 3.9+ (standard library only)

## What it checks

| Tier | Subscribers | Plus | And ONE of |
|---|---|---|---|
| Early YPP access (fan funding, Shopping) | 500 | 3 public uploads in 90 days | 3,000 watch hours (365 days) **or** 3M Shorts views (90 days) |
| Full YPP (ads, Premium), **until 31 Jan 2027** | 1,000 | — | 4,000 watch hours (365 days) **or** 10M Shorts views (90 days) |
| Full YPP (ads, Premium), **from 1 Feb 2027** | 1,000 | — | 8,000 watch hours (365 days) **or** 20M Shorts views (90 days) |

The rules live in [`thresholds.json`](thresholds.json) with an `effective_from` date, so the report switches to the new rules on the right day. When YouTube changes the rules, add a new entry there.

Watch hours and Shorts views only count if YouTube treats them as *qualified* (public long-form videos and archived live streams for watch hours, engaged views of public Shorts for Shorts views). YouTube makes the final decision; this tool only tracks your progress.

## Where the numbers come from

| Number | Source |
|---|---|
| Subscribers | YouTube Data API v3 (automatic), or entered by hand |
| Public uploads, last 90 days | YouTube Data API v3 (automatic), or entered by hand |
| Qualified watch hours, last 365 days | **YouTube Studio → Earn** (copy it in) |
| Qualified Shorts views, last 90 days | **YouTube Studio → Earn** (copy it in) |

The public Data API does not expose watch hours or engaged Shorts views. Reading those automatically needs the YouTube Analytics API with OAuth sign-in, which is on the roadmap.

## Run it on your computer

```bash
git clone https://github.com/geofelix90/youtube-monetization-watcher.git
cd youtube-monetization-watcher
cp config.example.json config.json   # then edit config.json
python ypp_watcher.py
```

Without an API key, pass everything by hand:

```bash
python ypp_watcher.py --no-api --subscribers 120 --uploads-90d 6 --watch-hours 85.5 --shorts-views 42000
```

To fetch subscribers and uploads automatically, set two environment variables first:

```bash
export YT_API_KEY="your-api-key"          # Windows PowerShell: $env:YT_API_KEY="..."
export YT_CHANNEL_ID="UCxxxxxxxxxxxxxxxxxxxxxx"
python ypp_watcher.py
```

Other options: `--date 2027-02-01` shows how you'd stand under a given date's rules, and `--output STATUS.md` saves the report.

## Run it daily on GitHub

The workflow in `.github/workflows/watch.yml` runs every day at 07:17 Doha time (and on demand from the **Actions** tab). It writes [`STATUS.md`](STATUS.md) and commits it when anything changes.

1. **Get an API key.** In Google Cloud Console, create a project, enable **YouTube Data API v3**, then create an API key under **Credentials**. Restrict it to that API.
2. **Find your channel ID.** YouTube Studio → Settings → Channel → Advanced settings, or the `UC…` part of your channel URL.
3. **Add secrets.** Repo → Settings → Secrets and variables → Actions → **Secrets**: `YT_API_KEY` and `YT_CHANNEL_ID`.
4. **Add variables** (update these from YouTube Studio as often as you like): **Variables** tab → `WATCH_HOURS_365D` and `SHORTS_VIEWS_90D`.
5. Go to **Actions → Monetization watch → Run workflow** to test it.

Never put your API key in `config.json` or any committed file. `config.json` is in `.gitignore`.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Roadmap

- Read watch hours and engaged Shorts views through the YouTube Analytics API (OAuth)
- Daily history file and a progress chart
- "On current pace you'll qualify around…" projection
- Optional email or Telegram alert when a tier is reached

## Disclaimer

Not affiliated with or endorsed by YouTube or Google. Thresholds are taken from YouTube's public help and blog pages and can change; check the [official YPP eligibility page](https://support.google.com/youtube/answer/72851) before relying on them.
