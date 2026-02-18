"""
job_analyzer.py - Uses Claude API to extract job details and assess relevance.
Combines what previously took 2 separate GPT calls into 1 Claude call with structured output.

Prompt is loaded from prompt.md — edit that file to tweak Claude's behavior.
"""

import json
import logging
import os
import re
import requests
from bs4 import BeautifulSoup
from anthropic import Anthropic

logger = logging.getLogger(__name__)

PROMPT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt.md")


def load_prompt_template(path: str = PROMPT_FILE) -> str:
    """Load the analysis prompt template from prompt.md."""
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Prompt file not found: {path}\n"
            f"Create a prompt.md file — see README for format."
        )
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def load_cv_text(path: str) -> str:
    """
    Load CV content from a file. Supports .txt, .md, and .pdf.
    For PDF files, extracts text using PyMuPDF.
    """
    if not os.path.exists(path):
        logger.warning(f"CV file not found: {path}")
        return ""

    if path.lower().endswith('.pdf'):
        return _extract_pdf_text(path)

    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def _extract_pdf_text(pdf_path: str) -> str:
    """Extract readable text from a PDF file using PyMuPDF."""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.error("PyMuPDF not installed. Run: pip install pymupdf")
        return ""

    try:
        doc = fitz.open(pdf_path)
        pages = []
        for page in doc:
            pages.append(page.get_text())
        doc.close()

        text = '\n'.join(pages)

        # Clean up LaTeX artifacts that sometimes survive PDF extraction
        text = re.sub(r'\\fa\w+\s*:', '', text)  # Font Awesome icons like \faAt :
        text = re.sub(r'\\fa\w+', '', text)
        text = re.sub(r'[ï\uf0e1\uf0ac]', '', text)  # LinkedIn/globe icons
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'[ \t]+', ' ', text)

        return text.strip()
    except Exception as e:
        logger.error(f"Failed to read PDF {pdf_path}: {e}")
        return ""


class JobAnalyzer:
    def __init__(self, api_key: str, model: str, cv_texts: list[str], relevance_criteria: str):
        self.client = Anthropic(api_key=api_key)
        self.model = model
        self.cv_context = "\n\n---\n\n".join(cv_texts)
        self.relevance_criteria = relevance_criteria
        self.prompt_template = load_prompt_template()

    def fetch_job_page(self, url: str) -> str | None:
        """Fetch and clean HTML content from a job listing URL."""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0'
            }
            response = requests.get(url, headers=headers, timeout=15)
            if response.status_code != 200:
                logger.warning(f"HTTP {response.status_code} for {url}")
                return None
            return self._clean_html(response.text)
        except Exception as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

    def _clean_html(self, html: str) -> str:
        """Strip noise from HTML and extract text content."""
        soup = BeautifulSoup(html, 'html.parser')

        for tag in soup(['script', 'style', 'footer', 'nav', 'header', 'aside', 'noscript']):
            tag.decompose()

        relevant = soup.find_all(
            ['div', 'section', 'article'],
            class_=lambda x: x and any(
                kw in x.lower() for kw in ['job', 'listing', 'content', 'description', 'vacancy', 'posting']
            )
        )

        if relevant:
            text = ' '.join(section.get_text(separator=' ', strip=True) for section in relevant)
        else:
            text = soup.get_text(separator=' ', strip=True)

        return text[:30000]

    def _build_prompt(self, job_url: str, job_text: str) -> str:
        """Build the analysis prompt from the template + variables."""
        return self.prompt_template.format(
            cv_context=self.cv_context,
            relevance_criteria=self.relevance_criteria,
            job_url=job_url,
            job_text=job_text
        )

    def analyze_job(self, job_url: str, job_text: str) -> dict | None:
        """
        Send job text + CV context to Claude. Returns structured analysis.
        """
        prompt = self._build_prompt(job_url, job_text)

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )

            text = response.content[0].text.strip()

            # Clean potential markdown fences
            if text.startswith('```'):
                text = text.split('\n', 1)[1]
            if text.endswith('```'):
                text = text.rsplit('\n', 1)[0]
            text = text.strip()

            return json.loads(text)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Claude response for {job_url}: {e}")
            logger.debug(f"Raw response: {text}")
            return None
        except Exception as e:
            logger.error(f"Claude API error for {job_url}: {e}")
            return None

    def analyze_batch(self, jobs: list[tuple[str, str]],
                      progress_callback=None) -> list[tuple[str, dict | None]]:
        """
        Analyze multiple jobs. Each item is (url, cleaned_text).
        Returns list of (url, analysis_result) tuples.
        """
        results = []
        total = len(jobs)

        for i, (url, text) in enumerate(jobs, 1):
            if progress_callback:
                progress_callback(i, total, url)
            else:
                logger.info(f"Analyzing {i}/{total}: {url[:80]}...")

            analysis = self.analyze_job(url, text)
            results.append((url, analysis))

        return results
