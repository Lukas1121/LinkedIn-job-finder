"""
job_store.py - Manages persistent storage of job listings in JSON format.
Handles deduplication by URL and by company+title combination.
"""

import os
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def load_jobs(file_path: str) -> list[dict]:
    """Load existing jobs from JSON file."""
    if not os.path.exists(file_path):
        return []
    with open(file_path, 'r', encoding='utf-8') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            logger.warning(f"Could not parse {file_path}, starting fresh.")
            return []


def save_jobs(file_path: str, data: list[dict]):
    """Write jobs list to JSON file."""
    os.makedirs(os.path.dirname(file_path) or '.', exist_ok=True)
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def get_existing_links(file_path: str) -> set[str]:
    """Return set of lowercase job links already stored."""
    return {entry['job_link'].strip().lower() for entry in load_jobs(file_path)}


def is_duplicate(data: list[dict], job_link: str, company: str, job_title: str) -> bool:
    """Check if job already exists by link or by company+title."""
    link_lower = job_link.strip().lower()
    company_lower = company.strip().lower()
    title_lower = job_title.strip().lower()

    for entry in data:
        if entry['job_link'].strip().lower() == link_lower:
            return True
        if (entry['company'].strip().lower() == company_lower and
                entry['job_title'].strip().lower() == title_lower):
            return True
    return False


def add_job(file_path: str, job_link: str, company: str, job_title: str,
            contact_person: str, email: str, danish: bool, relevant: bool,
            relevance_reasoning: str = "") -> bool:
    """
    Add a job entry to the JSON store. Returns True if added, False if duplicate.
    """
    data = load_jobs(file_path)

    if is_duplicate(data, job_link, company, job_title):
        logger.info(f"Duplicate skipped: {company} - {job_title}")
        return False

    entry = {
        "job_link": job_link.strip(),
        "company": company,
        "job_title": job_title,
        "contact_person": contact_person,
        "email": email,
        "danish": danish,
        "relevant": relevant,
        "relevance_reasoning": relevance_reasoning,
        "date_found": datetime.now().strftime('%Y-%m-%d %H:%M'),
        "applied": False
    }

    data.append(entry)
    save_jobs(file_path, data)
    logger.info(f"Added: {company} - {job_title} (relevant={relevant})")
    return True


def get_stats(file_path: str) -> dict:
    """Return summary statistics about stored jobs."""
    data = load_jobs(file_path)
    relevant = [j for j in data if j.get('relevant', True)]
    applied = [j for j in data if j.get('applied', False)]
    return {
        "total": len(data),
        "relevant": len(relevant),
        "irrelevant": len(data) - len(relevant),
        "applied": len(applied),
        "unapplied_relevant": len([j for j in relevant if not j.get('applied', False)])
    }
