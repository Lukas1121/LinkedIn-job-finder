# LinkedIn Job Finder

Scrapes LinkedIn for job listings, uses Claude to assess relevance against your CV and profile, and stores matching jobs in a JSON file for you to review and apply to manually.

No automated applications. No spam. Just a curated list of jobs that actually match your skills.

## How It Works

1. **Scrape** — Opens LinkedIn in your Firefox browser (using your logged-in session) and collects job listing URLs
2. **Fetch** — Downloads each job page and extracts the text content
3. **Analyze** — Sends each job description + your CV to Claude, which extracts details and judges relevance
4. **Store** — Saves relevant jobs to `jobs.json` with company, title, contact info, and reasoning

The browser stays open while scraping so you can scroll to load more jobs. Press Enter in the terminal when you're done browsing.

## Prerequisites

- **Python 3.10+**
- **Firefox** browser
- **geckodriver** — [download here](https://github.com/mozilla/geckodriver/releases) (must match your Firefox version)
- **Anthropic API key** — [get one here](https://console.anthropic.com)
- **A LinkedIn account** — you must be logged into LinkedIn in Firefox

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/YOUR_USERNAME/linkedin-job-finder.git
cd linkedin-job-finder
pip install -r requirements.txt
```

### 2. Download geckodriver

Download the geckodriver binary for your OS from the [releases page](https://github.com/mozilla/geckodriver/releases) and either:
- Place it in the project folder, or
- Add it to your system PATH

### 3. Find your Firefox profile path

The scraper uses your existing Firefox profile so it has access to your LinkedIn session.

**Windows:**
```
C:\Users\YOUR_NAME\AppData\Roaming\Mozilla\Firefox\Profiles\xxxxxxxx.default-release
```

**macOS:**
```
~/Library/Application Support/Firefox/Profiles/xxxxxxxx.default-release
```

**Linux:**
```
~/.mozilla/firefox/xxxxxxxx.default-release
```

To find the exact path: open Firefox, go to `about:profiles`, and look for the "Root Directory" of your default profile.

> **Important:** Close Firefox before running the scraper — Selenium can't use a profile that's already in use by another Firefox instance. Alternatively, you can create a dedicated profile for scraping.

### 4. Create your config file

```bash
cp config.template.json config.json
```

Edit `config.json`:

| Field | Description |
|---|---|
| `anthropic_api_key` | Your Anthropic API key (starts with `sk-ant-`) |
| `model` | Claude model to use. `claude-sonnet-4-20250514` is recommended (good balance of quality and cost) |
| `cv_paths` | Paths to your CV files (PDF, TXT, or MD) |
| `relevance_criteria` | Text description of what jobs you're looking for |
| `linkedin.firefox_profile_path` | Path to your Firefox profile (see above) |
| `linkedin.firefox_binary_path` | Path to the Firefox binary |
| `linkedin.geckodriver_path` | Path to geckodriver |
| `linkedin.geo_id` | LinkedIn geo ID for your area (see [finding your geo ID](#finding-your-linkedin-geo-id)) |
| `linkedin.searches` | Default keyword searches for the `python main.py` command |

### 5. Add your CVs

```bash
mkdir cvs
# Copy your CV PDFs into the cvs/ folder
```

The tool reads PDF, TXT, and MD files. For best results, include 1-2 CVs that cover the breadth of your skills.

### 6. Create your prompt

```bash
cp prompt.template.md prompt.md
```

Edit `prompt.md` with your personal profile. This is the most important file — it tells Claude who you are, what you're looking for, and what to filter out. The more specific you are, the better the results. The template has a fill-in-the-blanks structure to guide you.

**Placeholders you must keep** (they get filled at runtime):
- `{cv_context}` — your CV text gets inserted here
- `{relevance_criteria}` — from config.json
- `{job_url}` — the job listing URL
- `{job_text}` — the extracted job page text

## Usage

### Browse your LinkedIn suggested jobs (recommended)

```bash
python main.py --suggested
```

Opens LinkedIn's personalized job recommendations. These are pre-matched to your profile by LinkedIn's algorithm, so most will be somewhat relevant. Scroll in the browser to load more, then press Enter to analyze.

### Search by keyword

```bash
python main.py -k "cloud engineer"
python main.py -k "Azure administrator" -k "IT consultant"
```

Opens a LinkedIn search for the given keyword(s). Scroll to load results, press Enter when done.

### Run default searches from config

```bash
python main.py
```

Runs all keyword searches defined in `config.json`.

### Other commands

```bash
# Just scrape links, don't call Claude (free)
python main.py --suggested --search-only

# View statistics
python main.py --stats

# List all relevant jobs you haven't applied to yet
python main.py --list

# Combine flags
python main.py -k "DevOps" --search-only
python main.py --suggested --max-suggested 60
```

## Output

Jobs are stored in `jobs.json`:

```json
{
    "job_link": "https://www.linkedin.com/jobs/view/1234567890",
    "company": "Acme Corp",
    "job_title": "Cloud Engineer",
    "contact_person": "Jane Doe",
    "email": "jane@acme.dk",
    "danish": false,
    "relevant": true,
    "relevance_reasoning": "Strong match — Azure focus with Intune management, junior-friendly",
    "date_found": "2026-02-18 11:30",
    "applied": false
}
```

When you apply to a job, set `"applied": true` manually in the JSON file.

## Cost

Each job analysis uses roughly 2–4K input tokens and 0.5K output tokens with Sonnet. At current Anthropic pricing (~$3/M input, $15/M output):

| Jobs analyzed | Approximate cost |
|---|---|
| 10 | ~$0.15 |
| 50 | ~$0.75 |
| 100 | ~$1.50 |

Using `--suggested` is the most cost-effective since LinkedIn pre-filters for you, meaning fewer irrelevant jobs to analyze.

## Finding Your LinkedIn Geo ID

LinkedIn uses geo IDs to scope job searches to specific regions. Some common ones:

| Region | Geo ID |
|---|---|
| Denmark | `104514075` |
| Central Jutland, Denmark | `101286674` |
| Greater Copenhagen | `106027113` |
| United States | `103644278` |
| United Kingdom | `101165590` |
| Germany | `101282230` |

To find your region's geo ID:
1. Go to [LinkedIn Jobs](https://www.linkedin.com/jobs/)
2. Search for any job and select your desired location
3. Look at the URL — the `geoId` parameter is your geo ID

## Project Structure

```
linkedin-job-finder/
├── main.py                 # CLI entry point
├── linkedin_scraper.py     # Selenium-based LinkedIn scraper
├── job_analyzer.py         # Claude API integration
├── job_store.py            # JSON persistence with deduplication
├── config.template.json    # Template — copy to config.json
├── prompt.template.md      # Template — copy to prompt.md
├── requirements.txt        # Python dependencies
├── .gitignore
│
├── config.json             # Your config (gitignored)
├── prompt.md               # Your prompt (gitignored)
├── jobs.json               # Your job data (gitignored)
└── cvs/                    # Your CVs (gitignored)
    ├── cv_english.pdf
    └── cv_danish.pdf
```

## Troubleshooting

**"LinkedIn redirected to login"**
Your Firefox session expired. Open Firefox, log into LinkedIn manually, close Firefox, then try again.

**Timeout / no jobs found**
LinkedIn's page structure changes frequently. The scraper uses `a.job-card-list__title--link` as the primary selector. If this stops working, inspect a job card in DevTools and update the selectors in `linkedin_scraper.py`.

**"Could not find 'Show all' button"**
When using `--suggested`, this means the homepage layout changed. The scraper will still try to extract whatever jobs are visible. You can scroll manually.

**geckodriver errors**
Make sure your geckodriver version matches your Firefox version. Download the right one from the [releases page](https://github.com/mozilla/geckodriver/releases).

**"Could not parse jobs.json"**
The JSON file is corrupted. Delete it and start fresh — or fix the JSON manually.

## Disclaimer

This tool is for personal job-seeking use. It uses your own LinkedIn account via your browser session and respects LinkedIn's interface — it doesn't use undocumented APIs or bypass any authentication. Be responsible with scraping frequency to avoid account restrictions.

## License

MIT
