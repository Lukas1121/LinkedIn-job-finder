"""
linkedin_scraper.py - Scrapes job listings from LinkedIn using Selenium + Firefox.
Requires a logged-in Firefox profile for LinkedIn access.
"""

import logging
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.firefox_profile import FirefoxProfile
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    StaleElementReferenceException,
    NoSuchElementException,
    TimeoutException
)

logger = logging.getLogger(__name__)


class LinkedInScraper:
    def __init__(self, config: dict):
        self.firefox_binary = config['firefox_binary_path']
        self.geckodriver_path = config['geckodriver_path']
        self.profile_path = config['firefox_profile_path']
        self.max_pages = config.get('max_pages_per_search', 5)

    def _create_driver(self):
        options = Options()
        options.binary_location = self.firefox_binary
        profile = FirefoxProfile(self.profile_path)
        options.profile = profile
        service = Service(self.geckodriver_path)
        return webdriver.Firefox(service=service, options=options)

    def search(self, keyword: str, geo_id: str, existing_links: set[str] = None) -> list[str]:
        """
        Search LinkedIn for jobs matching keyword in geo area.
        Opens the search URL, auto-scrolls + lets user scroll manually.
        Press Enter in terminal when done browsing.
        """
        if existing_links is None:
            existing_links = set()

        driver = self._create_driver()
        job_links = []
        encoded_keyword = keyword.replace(' ', '%20')

        try:
            url = (f"https://www.linkedin.com/jobs/search/"
                   f"?keywords={encoded_keyword}&geoId={geo_id}&refresh=true")
            driver.get(url)
            logger.info(f"Searching: {keyword}")

            # Wait for page to load — look for any job link
            try:
                WebDriverWait(driver, 15).until(
                    lambda d: len(d.find_elements(By.CSS_SELECTOR,
                        "a.job-card-list__title--link, a.job-card-container__link, a[href*='/jobs/view/']")) > 0
                )
            except TimeoutException:
                # Check for login redirect
                if '/login' in driver.current_url or '/uas/' in driver.current_url:
                    logger.error("LinkedIn redirected to login — session expired.")
                    driver.quit()
                    return []
                logger.warning(f"No job cards found for '{keyword}' — page may still be loading")

            time.sleep(2)

            print(f"   Browser open with results for \"{keyword}\".")
            print(f"   Scroll to load more. Press Enter when done.\n")

            import threading
            user_done = threading.Event()

            def wait_for_enter():
                input()
                user_done.set()

            input_thread = threading.Thread(target=wait_for_enter, daemon=True)
            input_thread.start()

            collected = set()
            while not user_done.is_set():
                # Extract links
                page_links = self._extract_links(driver)
                new_this_round = 0
                for link in page_links:
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in collected:
                        collected.add(normalized)
                        job_links.append(link)
                        new_this_round += 1

                if new_this_round > 0:
                    logger.info(f"Found {new_this_round} new jobs (total: {len(job_links)})")

                # Auto-scroll
                try:
                    driver.execute_script("window.scrollBy(0, 600);")
                except Exception:
                    break

                for _ in range(6):
                    if user_done.is_set():
                        break
                    time.sleep(0.5)

            # Final extraction
            try:
                for link in self._extract_links(driver):
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in collected:
                        collected.add(normalized)
                        job_links.append(link)
            except Exception:
                pass

        except Exception as e:
            logger.error(f"Error during LinkedIn search for '{keyword}': {e}")
        finally:
            try:
                driver.quit()
            except Exception:
                pass

        return job_links

    def _extract_links(self, driver) -> list[str]:
        """Extract job URLs from the current search results page."""
        links = []
        # Primary selector confirmed from actual LinkedIn DOM
        selectors = [
            "a.job-card-list__title--link",
            "a.job-card-container__link",
        ]

        for selector in selectors:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    for el in elements:
                        for attempt in range(3):
                            try:
                                href = el.get_attribute("href")
                                if href and '/jobs/view/' in href:
                                    # Clean the URL - remove query params for dedup
                                    clean_url = href.split('?')[0]
                                    links.append(clean_url)
                                break
                            except StaleElementReferenceException:
                                if attempt < 2:
                                    time.sleep(0.5)
                    if links:
                        break
            except Exception as e:
                logger.debug(f"Selector {selector} failed: {e}")
                continue

        return list(set(links))  # Deduplicate

    def _is_end_of_results(self, driver) -> bool:
        """Check if we've reached the end of search results."""
        end_indicators = [
            "//h1[contains(text(), 'No matching jobs found')]",
            "//h1[contains(text(), 'Jobs you may be interested in')]",
            "//p[contains(text(), 'No more results')]",
        ]
        for xpath in end_indicators:
            try:
                driver.find_element(By.XPATH, xpath)
                return True
            except NoSuchElementException:
                continue
        return False

    def search_suggested(self, existing_links: set[str] = None, max_jobs: int = 50) -> list[str]:
        """
        Scrape LinkedIn's 'Jobs for you' / suggested jobs feed.
        These are pre-matched to your profile by LinkedIn's algorithm.
        Much cheaper to process since most will be relevant.
        """
        if existing_links is None:
            existing_links = set()

        driver = self._create_driver()
        job_links = []

        try:
            # Navigate to the main jobs page — shows personalized suggestions when logged in
            driver.get("https://www.linkedin.com/jobs/")
            logger.info("Navigating to LinkedIn suggested jobs...")

            # Wait for page to load, then click "Show all" to expand suggested jobs
            loaded = False
            try:
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "a[href*='/jobs/'], span"))
                )
                loaded = True
            except TimeoutException:
                pass

            if not loaded:
                if '/login' in driver.current_url or '/uas/' in driver.current_url:
                    logger.error("LinkedIn redirected to login — your Firefox profile session may have expired. "
                                 "Open Firefox manually, log into LinkedIn, then try again.")
                else:
                    logger.warning(f"Page did not load. Current URL: {driver.current_url}")
                driver.quit()
                return []

            time.sleep(3)

            # Click "Show all" to expand the suggested jobs section
            show_all_clicked = False
            show_all_selectors = [
                "//span[contains(text(), 'Show all')]/..",
                "//span[contains(text(), 'Show all')]/ancestor::a",
                "//span[contains(text(), 'Show all')]/ancestor::button",
                "//span[contains(text(), 'Vis alle')]/..",           # Danish
                "//span[contains(text(), 'Vis alle')]/ancestor::a",  # Danish
            ]
            for xpath in show_all_selectors:
                try:
                    el = driver.find_element(By.XPATH, xpath)
                    el.click()
                    show_all_clicked = True
                    logger.info("Clicked 'Show all' to expand suggested jobs")
                    time.sleep(3)
                    break
                except (NoSuchElementException, Exception) as e:
                    continue

            if not show_all_clicked:
                # Try a CSS approach — the span with arrow icon next to "Show all"
                try:
                    elements = driver.find_elements(By.CSS_SELECTOR, "span.eb7256ab")
                    for el in elements:
                        try:
                            if 'show all' in el.text.lower() or 'vis alle' in el.text.lower():
                                el.find_element(By.XPATH, "./ancestor::*[self::a or self::button or self::span[@role='button']]").click()
                                show_all_clicked = True
                                logger.info("Clicked 'Show all' via text match")
                                time.sleep(3)
                                break
                        except Exception:
                            continue
                except Exception:
                    pass

            if not show_all_clicked:
                logger.warning("Could not find 'Show all' button — will scrape what's visible on the page")

            # Wait for job cards to appear
            try:
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "a.job-card-list__title--link, a.job-card-container__link")
                    )
                )
            except TimeoutException:
                logger.warning("No job cards found after clicking Show all")
                # Still try to extract what we can

            time.sleep(2)

            # Collect jobs — poll periodically while user can also scroll manually
            collected = set()
            poll_round = 0
            no_new_count = 0

            print("   Browser is open. Scroll down to load more jobs.")
            print("   Press Enter in this terminal when you're done browsing.\n")

            import threading
            user_done = threading.Event()

            def wait_for_enter():
                input()
                user_done.set()

            input_thread = threading.Thread(target=wait_for_enter, daemon=True)
            input_thread.start()

            while not user_done.is_set() and len(job_links) < max_jobs:
                # Extract links from current page state
                page_links = self._extract_suggested_links(driver)
                new_this_round = 0
                for link in page_links:
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in collected:
                        collected.add(normalized)
                        job_links.append(link)
                        new_this_round += 1

                if new_this_round > 0:
                    logger.info(f"Found {new_this_round} new jobs (total: {len(job_links)})")
                    no_new_count = 0
                else:
                    no_new_count += 1

                # Auto-scroll to try loading more
                try:
                    driver.execute_script("window.scrollBy(0, 800);")
                except Exception:
                    break  # Browser was closed

                poll_round += 1
                # Wait before next poll — check user_done frequently
                for _ in range(6):  # 3 seconds total, check every 0.5s
                    if user_done.is_set():
                        break
                    time.sleep(0.5)

            # One final extraction after user pressed Enter
            try:
                page_links = self._extract_suggested_links(driver)
                for link in page_links:
                    normalized = link.strip().lower()
                    if normalized not in existing_links and normalized not in collected:
                        collected.add(normalized)
                        job_links.append(link)
            except Exception:
                pass

            logger.info(f"Total suggested jobs collected: {len(job_links)}")

        except Exception as e:
            logger.error(f"Error scraping suggested jobs: {e}")
        finally:
            try:
                driver.quit()
            except Exception:
                pass  # Driver may already be closed

        return job_links

    def _extract_suggested_links(self, driver) -> list[str]:
        """Extract job URLs from LinkedIn's suggested/recommended jobs feed."""
        links = []

        # Primary selector — confirmed from actual LinkedIn DOM
        selectors = [
            "a.job-card-list__title--link",
            "a.job-card-container__link",
        ]

        for selector in selectors:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                for el in elements:
                    try:
                        href = el.get_attribute("href")
                        if href and '/jobs/view/' in href:
                            clean_url = href.split('?')[0]
                            if not clean_url.startswith('http'):
                                clean_url = f"https://www.linkedin.com{clean_url}"
                            links.append(clean_url)
                    except StaleElementReferenceException:
                        continue
                if links:
                    break
            except Exception as e:
                logger.debug(f"Selector {selector} failed: {e}")
                continue

        return list(set(links))

    def search_all(self, searches: list[dict], existing_links: set[str] = None) -> list[str]:
        """
        Run multiple searches and return combined deduplicated list of job links.
        """
        if existing_links is None:
            existing_links = set()

        all_links = []
        seen = set(existing_links)

        for search in searches:
            keyword = search['keyword']
            geo_id = search.get('geo_id', '101286674')
            links = self.search(keyword, geo_id, seen)

            for link in links:
                normalized = link.strip().lower()
                if normalized not in seen:
                    all_links.append(link)
                    seen.add(normalized)

            logger.info(f"Total unique links so far: {len(all_links)}")

        return all_links
