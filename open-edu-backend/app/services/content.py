"""Turn HTML pages and PDFs into plain text."""

import io
import logging
import re

import pymupdf
from bs4 import BeautifulSoup
from newspaper import Article
from pdfminer.high_level import extract_text as pdfminer_extract
from readability import Document

logger = logging.getLogger(__name__)
MAX_TEXT_CHARS = 60_000
MAX_PDF_PAGES = 30


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\s*\n\s*(\n\s*)*", "\n", text).strip()[:MAX_TEXT_CHARS]


def html_to_text(html: str) -> str:
    return clean_text(BeautifulSoup(html, "lxml").get_text(" "))


def extract_article(html: str, url: str) -> str:
    """Main text of a page: readability first, then newspaper, then all visible text."""
    try:
        text = html_to_text(Document(html).summary())
        if len(text) >= 200:
            return text
    except Exception as exc:
        logger.info("readability failed for %s: %s", url, exc)
    try:
        article = Article(url)
        article.set_html(html)
        article.parse()
        if len(article.text) >= 200:
            return clean_text(article.text)
    except Exception as exc:
        logger.info("newspaper failed for %s: %s", url, exc)
    return html_to_text(html)


def extract_pdf(data: bytes) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            pages = range(min(MAX_PDF_PAGES, document.page_count))
            text = clean_text("\n".join(document[page].get_text() for page in pages))
        if text:
            return text
    except Exception as exc:
        logger.info("PyMuPDF failed, trying pdfminer: %s", exc)
    return clean_text(pdfminer_extract(io.BytesIO(data), maxpages=MAX_PDF_PAGES))
