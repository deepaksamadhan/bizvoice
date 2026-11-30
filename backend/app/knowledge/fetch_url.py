"""Fetch a public URL and extract plain text for knowledge ingest."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "nav",
        "footer",
        "header",
        "aside",
    }
)
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "br",
        "li",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "blockquote",
        "pre",
    }
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0
        self.title: str | None = None
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if t == "title":
            self._in_title = True
        if t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if t == "title":
            self._in_title = False
        if t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = data.strip()
        if not text:
            return
        if self._in_title and not self.title:
            self.title = text
        self._parts.append(text + " ")

    def text(self) -> str:
        raw = "".join(self._parts)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def _validate_url(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be http(s) with a host")
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "::1"} or host.startswith("10."):
        raise ValueError("Private/local URLs are not allowed")
    if host.startswith("192.168.") or host.startswith("169.254."):
        raise ValueError("Private/local URLs are not allowed")
    return cleaned


async def fetch_url_document(url: str) -> dict[str, str]:
    """Return {url, title, text} extracted from a public page."""
    target = _validate_url(url)
    headers = {
        "User-Agent": "BizVoiceKnowledgeBot/1.0 (+https://bizvoice.ai)",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
    }
    async with httpx.AsyncClient(
        timeout=30.0, follow_redirects=True, headers=headers
    ) as client:
        resp = await client.get(target)
        resp.raise_for_status()
        content_type = (resp.headers.get("content-type") or "").lower()
        body = resp.text or ""

    if "text/plain" in content_type and "html" not in content_type:
        text = body.strip()
        title = target.rsplit("/", 1)[-1] or target
        if not text:
            raise ValueError("Page returned empty content")
        return {"url": str(resp.url), "title": title[:255], "text": text}

    parser = _TextExtractor()
    parser.feed(body)
    parser.close()
    text = parser.text()
    if len(text) < 40:
        raise ValueError("Could not extract enough text from that page")
    title = (parser.title or target).strip()[:255] or target
    return {"url": str(resp.url), "title": title, "text": text}
