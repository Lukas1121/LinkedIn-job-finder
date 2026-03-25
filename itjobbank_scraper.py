"""
itjobbank_scraper.py - Scrapes IT job listings from it-jobbank.dk using requests + BeautifulSoup.
No login required — public job board (all listings are IT-focused by default).

Confirmed from live HTML:
  - Region URLs use path segments: /jobsoegning/region-midtjylland
  - Keyword filter appended as query param: /jobsoegning/region-midtjylland?q=cloud+engineer
  - Job card link: <a class="btn btn-primary btn-sm" href="/c?t={id}&ctx=w">
    This is a tracking redirect — requests follows it automatically to the real job page.
    The tracking URL is unique per listing (t= param) so deduplication works fine.

Region path values:
  - "region-midtjylland"  — Central Jutland
  - "region-hovedstaden"  — Copenhagen / Capital Region
  - "region-syddanmark"   — Southern Denmark
  - "region-nordjylland"  — North Jutland
  - "region-sjaelland"    — Zealand
  - (omit region)         — all of Denmark
"""

import logging
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlencode

logger = logging.getLogger(__name__)

BASE_URL = "https://www.it-jobbank.dk"


class ITJobbankScraper:
    def __init__(self, config: dict):
        self.max_pages = config.get('max_pages_per_search', 3)
        self.delay = config.get('request_delay', 1.5)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'da,en-US;q=0.7,en;q=0.3',
        })

    def search(self, keyword: str = None, region: str = None,
               existing_links: set = None) -> list[str]:
        """
        Search it-jobbank.dk for jobs.

        Args:
            keyword: Search term, e.g. "cloud engineer" (optional)
            region:  URL path segment, e.g. "region-midtjylland" (optional — omit for all Denmark)
        """
        if existing_links is None:
            existing_links = set()

        job_links = []
        seen = set()

        for page in range(1, self.max_pages + 1):
            # Build path: /jobsoegning or /jobsoegning/region-midtjylland
            path = "/jobsoegning"
            if region:
                path += f"/{region}"

            params = {}
            if keyword:
                params['q'] = keyword
            if page > 1:
                params['page'] = page

            url = BASE_URL + path
            if params:
                url += f"?{urlencode(params)}"

            logger.info(f"IT-Jobbank: page {page}" + (f" for '{keyword}'" if keyword else "") + f": {url}")

            try:
                response = self.session.get(url, timeout=15)
                if response.status_code != 200:
                    logger.warning(f"IT-Jobbank: HTTP {response.status_code} for {url}")
                    break

                links = self._extract_links(response.text)

                if not links:
                    logger.info(f"IT-Jobbank: No job links on page {page} — stopping")
                    break

                new_count = 0
                for link in links:
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in seen:
                        seen.add(normalized)
                        job_links.append(link)
                        new_count += 1

                logger.info(f"IT-Jobbank: page {page} — {new_count} new jobs (total: {len(job_links)})")

                if new_count == 0:
                    break

                if not self._has_next_page(response.text, page):
                    break

                time.sleep(self.delay)

            except Exception as e:
                logger.error(f"IT-Jobbank: Error on page {page} for '{keyword}': {e}")
                break

        return job_links

    def _extract_links(self, html: str) -> list[str]:
        """
        Extract job tracking URLs from an it-jobbank.dk search results page.

        Targets: <a class="btn btn-primary btn-sm" href="/c?t={id}&ctx=w">
        These are tracking redirects — requests.get() follows them to the real job page.
        """
        soup = BeautifulSoup(html, 'html.parser')
        links = set()

        for a in soup.find_all('a', class_='btn-primary', href=True):
            href = a['href']
            if href.startswith('/c?t='):
                links.add(BASE_URL + href)

        return list(links)

    def _has_next_page(self, html: str, current_page: int) -> bool:
        """Check if there is a link to the next page of results."""
        soup = BeautifulSoup(html, 'html.parser')
        next_page = current_page + 1

        for a in soup.find_all('a', href=True):
            if f'page={next_page}' in a['href']:
                return True
            if a.get_text(strip=True).lower() in ('næste', 'next', '>'):
                return True

        return False

    def search_all(self, searches: list[dict], existing_links: set = None) -> list[str]:
        """
        Run all configured searches and return a deduplicated list of job URLs.

        Each search dict can contain:
          - "keyword": search term (optional)
          - "region":  path segment e.g. "region-midtjylland" (optional)
        """
        if existing_links is None:
            existing_links = set()

        all_links = []
        seen = set(existing_links)

        for search in searches:
            keyword = search.get('keyword')
            region = search.get('region')
            links = self.search(keyword, region, seen)

            for link in links:
                normalized = link.strip().lower()
                if normalized not in seen:
                    all_links.append(link)
                    seen.add(normalized)

        logger.info(f"IT-Jobbank: total unique links collected: {len(all_links)}")
        return all_links
