"""
main.py - Job Finder: Scrapes LinkedIn, analyzes with Claude, stores relevant jobs.

Usage:
    python main.py                              # Run searches from config.json
    python main.py --suggested                   # Scrape your LinkedIn suggested jobs
    python main.py -k "IT consultant"            # Quick keyword search
    python main.py -k "Azure" -k "cloud engineer"  # Multiple keywords
    python main.py --stats                       # Show stored job statistics
    python main.py --list                        # List unapplied relevant jobs
    python main.py --search-only                 # Only scrape, don't analyze
    python main.py --suggested --search-only     # See what suggested links it finds
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime

from job_store import load_jobs, get_existing_links, add_job, get_stats
from linkedin_scraper import LinkedInScraper
from job_analyzer import JobAnalyzer, load_cv_text

# ─── Setup ────────────────────────────────────────────────────────────────────

def setup_logging(log_file: str = None):
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%H:%M:%S',
        handlers=handlers
    )


def load_config(config_path: str = "config.json") -> dict:
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_cvs(cv_paths: list[str]) -> list[str]:
    """Load CV files. Supports .txt, .md, and .tex (LaTeX). Skips missing files."""
    texts = []
    for path in cv_paths:
        text = load_cv_text(path)
        if text:
            logging.info(f"Loaded CV: {path} ({len(text)} chars)")
            texts.append(text)
        else:
            logging.warning(f"CV file not found or empty: {path} — skipping")
    return texts


# ─── Commands ─────────────────────────────────────────────────────────────────

def cmd_stats(config: dict):
    """Print statistics about stored jobs."""
    stats = get_stats(config['output']['jobs_file'])
    print(f"\n{'─' * 40}")
    print(f"  Job Finder Stats")
    print(f"{'─' * 40}")
    print(f"  Total jobs found:        {stats['total']}")
    print(f"  Relevant:                {stats['relevant']}")
    print(f"  Irrelevant:              {stats['irrelevant']}")
    print(f"  Applied:                 {stats['applied']}")
    print(f"  Ready to apply:          {stats['unapplied_relevant']}")
    print(f"{'─' * 40}\n")


def cmd_list(config: dict):
    """List all unapplied relevant jobs."""
    jobs = load_jobs(config['output']['jobs_file'])
    relevant = [j for j in jobs if j.get('relevant', True) and not j.get('applied', False)]

    if not relevant:
        print("\nNo unapplied relevant jobs found.\n")
        return

    print(f"\n{'─' * 70}")
    print(f"  Unapplied Relevant Jobs ({len(relevant)})")
    print(f"{'─' * 70}")
    for i, job in enumerate(relevant, 1):
        lang = "🇩🇰" if job.get('danish') else "🇬🇧"
        print(f"\n  {i}. {lang} {job['company']} — {job['job_title']}")
        print(f"     Link: {job['job_link']}")
        if job.get('contact_person', 'Unknown') != 'Unknown':
            print(f"     Contact: {job['contact_person']} ({job.get('email', 'N/A')})")
        if job.get('relevance_reasoning'):
            print(f"     Why: {job['relevance_reasoning']}")
        print(f"     Found: {job.get('date_found', 'N/A')}")
    print(f"\n{'─' * 70}\n")


def cmd_run(config: dict, search_only: bool = False, suggested: bool = False,
            max_suggested: int = 50, keywords: list[str] = None):
    """Main pipeline: scrape → fetch → analyze → store."""
    jobs_file = config['output']['jobs_file']
    existing_links = get_existing_links(jobs_file)
    logging.info(f"Existing jobs in store: {len(existing_links)}")

    # ── Step 1: Scrape LinkedIn ───────────────────────────────────────────
    scraper = LinkedInScraper(config['linkedin'])

    if suggested:
        print(f"\n🔍 Scraping LinkedIn suggested jobs (up to {max_suggested})...")
        print("   Scroll down in the browser to load more jobs. Press Ctrl+C in terminal when done.\n")
        new_links = scraper.search_suggested(existing_links, max_jobs=max_suggested)
    elif keywords:
        # Ad-hoc keyword search from CLI
        geo_id = config['linkedin'].get('geo_id', '101286674')
        searches = [{"keyword": kw, "geo_id": geo_id} for kw in keywords]
        kw_display = ", ".join(f'"{kw}"' for kw in keywords)
        print(f"\n🔍 Searching LinkedIn for: {kw_display}...")
        new_links = scraper.search_all(searches, existing_links)
    else:
        print("\n🔍 Scraping LinkedIn for job listings (from config.json searches)...")
        new_links = scraper.search_all(
            config['linkedin']['searches'],
            existing_links
        )

    print(f"   Found {len(new_links)} new job links\n")

    if not new_links:
        print("No new jobs found. Try adding more search keywords to config.json")
        return

    if search_only:
        print("Search-only mode. Links found:")
        for link in new_links:
            print(f"  {link}")
        return

    # ── Step 2: Load CVs and initialize analyzer ─────────────────────────
    cv_texts = load_cvs(config['cv_paths'])
    if not cv_texts:
        print("⚠️  No CV files found. Claude will assess relevance based on criteria only.")
        print("   Add your CV text files to the 'cvs/' folder and update config.json\n")

    analyzer = JobAnalyzer(
        api_key=config['anthropic_api_key'],
        model=config['model'],
        cv_texts=cv_texts,
        relevance_criteria=config['relevance_criteria']
    )

    # ── Step 3: Fetch and analyze each job ────────────────────────────────
    print("📄 Fetching and analyzing job pages with Claude...\n")
    relevant_count = 0
    irrelevant_count = 0
    failed_count = 0

    for i, url in enumerate(new_links, 1):
        print(f"  [{i}/{len(new_links)}] Fetching: {url[:70]}...")

        # Fetch page content
        text = analyzer.fetch_job_page(url)
        if not text:
            print(f"    ⚠️  Could not fetch page, skipping")
            failed_count += 1
            continue

        # Analyze with Claude
        print(f"    🤖 Analyzing with Claude...")
        result = analyzer.analyze_job(url, text)

        if not result:
            print(f"    ⚠️  Analysis failed, skipping")
            failed_count += 1
            continue

        # Store result
        added = add_job(
            file_path=jobs_file,
            job_link=url,
            company=result.get('company', 'Unknown'),
            job_title=result.get('job_title', 'Unknown'),
            contact_person=result.get('contact_person', 'Unknown'),
            email=result.get('email', 'Unknown'),
            danish=result.get('danish', False),
            relevant=result.get('relevant', False),
            relevance_reasoning=result.get('relevance_reasoning', '')
        )

        if result.get('relevant'):
            relevant_count += 1
            print(f"    ✅ RELEVANT: {result['company']} — {result['job_title']}")
            print(f"       → {result.get('relevance_reasoning', '')}")
        else:
            irrelevant_count += 1
            print(f"    ❌ Not relevant: {result['company']} — {result['job_title']}")
            print(f"       → {result.get('relevance_reasoning', '')}")

        print()

    # ── Summary ───────────────────────────────────────────────────────────
    print(f"\n{'═' * 50}")
    print(f"  Run Complete — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'═' * 50}")
    print(f"  New links found:    {len(new_links)}")
    print(f"  Relevant:           {relevant_count}")
    print(f"  Not relevant:       {irrelevant_count}")
    print(f"  Failed to process:  {failed_count}")
    print(f"{'═' * 50}")

    if relevant_count > 0:
        print(f"\n  Run `python main.py --list` to see all unapplied relevant jobs\n")


# ─── Entry Point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Job Finder — LinkedIn + Claude")
    parser.add_argument('--config', default='config.json', help='Path to config file')
    parser.add_argument('--stats', action='store_true', help='Show job statistics')
    parser.add_argument('--list', action='store_true', help='List unapplied relevant jobs')
    parser.add_argument('--search-only', action='store_true', help='Only scrape, skip analysis')
    parser.add_argument('--suggested', action='store_true', help='Scrape LinkedIn suggested/recommended jobs instead of keyword search')
    parser.add_argument('--max-suggested', type=int, default=50, help='Max suggested jobs to scrape (default: 50)')
    parser.add_argument('--keyword', '-k', action='append', dest='keywords',
                        help='Search for specific keyword(s). Can be used multiple times: -k "IT consultant" -k "Azure"')
    args = parser.parse_args()

    config = load_config(args.config)
    setup_logging(config['output'].get('log_file'))

    if args.stats:
        cmd_stats(config)
    elif args.list:
        cmd_list(config)
    else:
        cmd_run(config, search_only=args.search_only, suggested=args.suggested,
                max_suggested=args.max_suggested, keywords=args.keywords)


if __name__ == '__main__':
    main()
