"""
thehub_scraper.py - Scrapes IT job listings from thehub.io using requests + BeautifulSoup.
No login required — public job board.

Confirmed from live HTML:
  - Job card element: <a href="/jobs/{24-char-hex-id}" class="card-job-find-list__link">
  - Search URL params: location="Aarhus, Denmark", countryCode="DK", sorting="mostPopular"
  - Keyword param: q={keyword}
"""

import logging
import re
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlencode

logger = logging.getLogger(__name__)

BASE_URL = "https://thehub.io"
HEX_ID_RE = re.compile(r'^/jobs/[0-9a-f]{24}$')


class TheHubScraper:
    def __init__(self, config: dict):
        self.max_pages = config.get('max_pages_per_search', 3)
        self.delay = config.get('request_delay', 1.5)
        self.country_code = config.get('country_code', 'DK')
        self.sorting = config.get('sorting', 'mostPopular')
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'da,en-US;q=0.7,en;q=0.3',
        })

    def search(self, keyword: str = None, location: str = None,
               existing_links: set = None) -> list[str]:
        """
        Search thehub.io for jobs. Paginates automatically up to max_pages.

        Args:
            keyword:  Search term, e.g. "cloud engineer"
            location: City + country string, e.g. "Aarhus, Denmark" or "Copenhagen, Denmark"
        """
        if existing_links is None:
            existing_links = set()

        job_links = []
        seen = set()

        for page in range(1, self.max_pages + 1):
            params = {}
            if keyword:
                params['q'] = keyword
            if location:
                params['location'] = location
            params['countryCode'] = self.country_code
            params['sorting'] = self.sorting
            if page > 1:
                params['page'] = page

            url = f"{BASE_URL}/jobs?{urlencode(params)}"
            logger.info(f"TheHub: page {page}" + (f" for '{keyword}'" if keyword else "") + f": {url}")

            try:
                response = self.session.get(url, timeout=15)
                if response.status_code != 200:
                    logger.warning(f"TheHub: HTTP {response.status_code} for {url}")
                    break

                links = self._extract_links(response.text)

                if not links:
                    logger.info(f"TheHub: No job links on page {page} — stopping")
                    break

                new_count = 0
                for link in links:
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in seen:
                        seen.add(normalized)
                        job_links.append(link)
                        new_count += 1

                logger.info(f"TheHub: page {page} — {new_count} new jobs (total: {len(job_links)})")

                if new_count == 0:
                    break

                if not self._has_next_page(response.text, page):
                    break

                time.sleep(self.delay)

            except Exception as e:
                logger.error(f"TheHub: Error on page {page} for '{keyword}': {e}")
                break

        return job_links

    def _extract_links(self, html: str) -> list[str]:
        """
        Extract job listing URLs from a TheHub search results page.

        Primary: targets <a class="card-job-find-list__link"> confirmed from live HTML.
        Fallback: any <a href> matching /jobs/{24-hex-char-id} pattern.
        """
        soup = BeautifulSoup(html, 'html.parser')
        links = set()

        # Primary — confirmed CSS class from live HTML
        for a in soup.find_all('a', class_='card-job-find-list__link', href=True):
            href = a['href'].split('?')[0]
            if HEX_ID_RE.match(href):
                links.add(urljoin(BASE_URL, href))

        # Fallback — in case class name changes
        if not links:
            for a in soup.find_all('a', href=True):
                href = a['href'].split('?')[0]
                if HEX_ID_RE.match(href):
                    links.add(urljoin(BASE_URL, href))

        return list(links)

    def _has_next_page(self, html: str, current_page: int) -> bool:
        """Check if there is a link to the next page of results."""
        soup = BeautifulSoup(html, 'html.parser')
        next_page = current_page + 1

        for a in soup.find_all('a', href=True):
            if f'page={next_page}' in a['href']:
                return True
            if a.get_text(strip=True).lower() in ('next', 'næste', '>'):
                return True

        return False

    def search_all(self, searches: list[dict], existing_links: set = None) -> list[str]:
        """
        Run all configured searches and return a deduplicated list of job URLs.

        Each search dict can contain:
          - "keyword":  search term (optional)
          - "location": city + country, e.g. "Aarhus, Denmark" (optional)
        """
        if existing_links is None:
            existing_links = set()

        all_links = []
        seen = set(existing_links)

        for search in searches:
            keyword = search.get('keyword')
            location = search.get('location')
            links = self.search(keyword, location, seen)

            for link in links:
                normalized = link.strip().lower()
                if normalized not in seen:
                    all_links.append(link)
                    seen.add(normalized)

        logger.info(f"TheHub: total unique links collected: {len(all_links)}")
        return all_links
