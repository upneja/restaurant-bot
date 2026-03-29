# Restaurant Bot

A multi-modal AI pipeline that turns TikTok food creator videos into structured restaurant intelligence. Search by restaurant name, cuisine, or free-form query — the bot scrapes TikTok via Apify, downloads the videos, and feeds them through Google Gemini's native video understanding to extract food scores, vibe tags, crowd demographics, and reviewer sentiment.

## How It Works

```
CLI (Typer)
    │
    ├── TikTok Scraper (Apify API)
    │       Runs the clockworks/tiktok-scraper actor
    │       Polls until results are ready
    │       Returns structured TikTokVideo objects
    │
    └── Video Analyzer (Gemini 2.0 Flash)
            Downloads video to a temp file
            Uploads to Gemini Files API
            Sends structured prompt requesting JSON analysis
            Parses response into VideoAnalysis dataclass
            Ranks results by food_appeal_score
            Renders rich terminal UI via Rich
```

Gemini processes both the visual track (food presentation, restaurant decor, crowd) and the audio track (what the creator says) in one pass. No transcription step required — Gemini handles the multi-modal input natively.

## Stack

| Layer | Technology |
|-------|-----------|
| CLI framework | [Typer](https://typer.tiangolo.com/) |
| Terminal UI | [Rich](https://rich.readthedocs.io/) |
| TikTok scraping | [Apify](https://apify.com/clockworks/tiktok-scraper) |
| HTTP client | [httpx](https://www.python-httpx.org/) (async) |
| AI video analysis | [Google Gemini 2.0 Flash](https://ai.google.dev/) |
| Config | python-dotenv |

## What Gets Extracted

Each video is analyzed for:

- **Food** — visual appeal score (1–10), dishes mentioned
- **Ambiance** — description, vibe keywords, noise level
- **Crowd** — demographic guess
- **Sentiment** — what the reviewer liked and disliked, overall positive/negative/mixed
- **Practical** — price impression (budget → splurge), wait time, reservation difficulty
- **Summary** — one-liner and confidence score

Results are ranked by food appeal score and displayed in color-coded Rich panels.

## Setup

### Prerequisites

- Python 3.11+
- [Apify API token](https://console.apify.com/account/integrations) (free tier available)
- [Gemini API key](https://aistudio.google.com/app/apikey) (free tier available)

### Install

```bash
git clone https://github.com/upneja/restaurant-bot.git
cd restaurant-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Configure

Run the interactive setup wizard:

```bash
python cli.py setup
```

Or create a `.env` file manually:

```
APIFY_API_TOKEN=your_apify_token_here
GEMINI_API_KEY=your_gemini_key_here
DEFAULT_CITY=NYC
```

## Usage

### Search by restaurant name

```bash
python cli.py restaurant "Carbone" --city NYC --max 5
python cli.py restaurant "Lilia" --skip-analysis   # just show video list
```

### Discover by cuisine and neighborhood

```bash
python cli.py cuisine "Japanese" --neighborhood "East Village"
python cli.py cuisine "Thai" --neighborhood "Williamsburg" --max 8
```

### Natural language search

```bash
python cli.py search "romantic Italian dinner West Village"
python cli.py search "best ramen in East Village"
python cli.py search "cheap eats Chinatown"
```

### All commands

```
restaurant   Search TikTok for a specific restaurant
cuisine      Discover restaurants by cuisine and neighborhood
search       Free-form natural language query
setup        Interactive API key configuration
```

## Example Output

```
Searching TikTok for Carbone in NYC...

 TikTok Videos Found
 #    Author           Description                               Views     Likes
 1    @foodie_nyc      Carbone is worth the hype...             1,200,000   89,400
 2    @eatwithme       The spicy rigatoni at Carbone...           890,000   71,200

Analyzing 2 videos with Gemini AI...

 #1 | Classic Italian-American done to perfection with impeccable service
 Food (9/10): Generous portions of perfectly cooked pasta, rich red sauce,
 cheese tableside presentation

 Dishes: Spicy Rigatoni, Veal Parmesan, Caesar Salad

 Vibe: upscale, retro, celebratory | Noise: moderate
 Old-school New York glamour, red leather banquettes, warm candlelight

 Crowd: Young professionals, date night couples, special occasions

 Price: Splurge
 Reservations: Very difficult — book 30 days in advance

 Liked: atmosphere, portion sizes, service, spicy rigatoni
 Disliked: price, reservation difficulty

 Watch: https://tiktok.com/@foodie_nyc/video/...
 @foodie_nyc • 1,200,000 views • Confidence: 92%

 RANKED RECOMMENDATIONS
 Rank    Score    Summary                                            Vibe              Price
 #1      9/10     Classic Italian-American done to perfection...    upscale, retro    Splurge
 #2      7/10     Solid neighborhood spot, great for groups...      casual, lively    Moderate
```

## Estimated API Costs

For roughly 20 searches per month:

| Service | Estimated Monthly Cost |
|---------|----------------------|
| Apify — TikTok scraping | $5–10 |
| Gemini API — video analysis | $2–5 |
| **Total** | **~$7–15** |

Both services offer free tiers that are sufficient to get started.

## Project Structure

```
restaurant-bot/
├── cli.py              # Typer CLI — commands, Rich rendering, orchestration
├── tiktok_scraper.py   # Apify wrapper — search, poll, parse TikTokVideo
├── video_analyzer.py   # Gemini wrapper — download, upload, prompt, parse VideoAnalysis
├── requirements.txt
└── .env.example
```

## Roadmap

- Google Places integration for cross-referencing ratings
- Resy / OpenTable availability checking
- Travel time optimization based on current location
- Telegram bot interface
- Preference learning over time (favorite cuisines, neighborhoods, price range)

## License

MIT
