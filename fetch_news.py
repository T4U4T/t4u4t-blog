#!/usr/bin/env python3
"""Coleta notícias e estudos para as seções 'opinioes' e 'hipoteses' do blog.

Uso:
  python3 fetch_news.py                  # Atualiza .daily_news.json com candidatos por área
  python3 fetch_news.py --article URL    # Extrai texto limpo de um artigo para leitura completa
"""

import argparse
import html
import json
import re
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "blog" / "content"
OUT_FILE = ROOT_DIR / ".daily_news.json"

# Fontes organizadas por área do blog (apenas 'opinioes' e 'hipoteses')
FEEDS: dict[str, list[tuple[str, str]]] = {
    "opinioes": [
        # Debates de tecnologia, segurança, privacidade, sociedade, história e filosofia
        ("Schneier on Security", "https://www.schneier.com/feed/atom/"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
        ("Lobsters", "https://lobste.rs/rss"),
        ("Aeon", "https://aeon.co/feed.rss"),
        ("EFF Deeplinks", "https://www.eff.org/rss/updates.xml"),
        ("LWN.net", "https://lwn.net/headlines/rss"),
    ],
    "hipoteses": [
        # Estudos, experimentos, método científico, descobertas e pesquisa em IA/ciência
        ("Quanta Magazine", "https://api.quantamagazine.org/feed/"),
        ("ScienceDaily", "https://www.sciencedaily.com/rss/top/science.xml"),
        ("Phys.org", "https://phys.org/rss-feed/breaking/"),
        ("Nature News", "https://www.nature.com/nature.rss"),
        ("MIT News - AI", "https://news.mit.edu/rss/topic/artificial-intelligence2"),
        ("Ars Technica Science", "https://feeds.arstechnica.com/arstechnica/science"),
    ],
}

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


class _TextExtractor(HTMLParser):
    """Extrai texto legível de HTML ignorando scripts, estilos e navegação."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside"}
    BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "pre", "br", "div", "section", "article"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
        elif t in self.BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in self.BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = html.unescape("".join(self._chunks))
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        cleaned = [line for line in lines if line]
        return "\n\n".join(cleaned)


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    return re.sub(r"\s+", " ", parser.get_text()).strip()


def http_get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/html, */*",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read()


def collect_existing_urls() -> set[str]:
    """Coleta URLs já citadas nos posts do blog para evitar repetição de pauta."""
    urls: set[str] = set()
    if not CONTENT_DIR.exists():
        return urls
    url_re = re.compile(r"https?://[^\s\)\]>\"']+")
    for md_file in CONTENT_DIR.rglob("*.md"):
        try:
            text = md_file.read_text(encoding="utf-8", errors="ignore")
            for match in url_re.findall(text):
                urls.add(match.rstrip(".,;:"))
        except OSError:
            continue
    return urls


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_child_text(elem: ET.Element, *names: str) -> str:
    for child in elem:
        if _local_name(child.tag) in names and child.text:
            return child.text.strip()
    return ""


def parse_feed(data: bytes, source: str, limit: int = 5) -> list[dict]:
    root = ET.fromstring(data)
    items: list[dict] = []

    # RSS 2.0 (<item>) ou RSS 1.0/RDF
    rss_items = [el for el in root.iter() if _local_name(el.tag) == "item"]
    if rss_items:
        for item in rss_items[:limit]:
            title = strip_html(_find_child_text(item, "title"))
            link = _find_child_text(item, "link")
            desc = _find_child_text(item, "encoded", "description", "summary")
            pub = _find_child_text(item, "pubDate", "date", "published")
            if title and link:
                items.append({
                    "source": source,
                    "title": title,
                    "link": link,
                    "summary": strip_html(desc)[:500],
                    "pubDate": pub,
                })
        return items

    # Atom (<entry>)
    atom_entries = [el for el in root.iter() if _local_name(el.tag) == "entry"]
    for entry in atom_entries[:limit]:
        title = strip_html(_find_child_text(entry, "title"))
        link = ""
        for child in entry:
            if _local_name(child.tag) == "link":
                rel = child.attrib.get("rel", "alternate")
                href = child.attrib.get("href", "").strip()
                if href and (rel == "alternate" or not link):
                    link = href
        desc = _find_child_text(entry, "content", "summary")
        pub = _find_child_text(entry, "published", "updated")
        if title and link:
            items.append({
                "source": source,
                "title": title,
                "link": link,
                "summary": strip_html(desc)[:500],
                "pubDate": pub,
            })

    return items


def fetch_feeds() -> dict:
    existing_urls = collect_existing_urls()
    result: dict = {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "areas": {},
        "errors": [],
    }

    for area, sources in FEEDS.items():
        area_items: list[dict] = []
        seen_links: set[str] = set()
        for source_name, url in sources:
            try:
                raw = http_get(url, timeout=15)
                parsed = parse_feed(raw, source_name, limit=5)
                for item in parsed:
                    link = item["link"].rstrip("/")
                    if link in seen_links or link in existing_urls or item["link"] in existing_urls:
                        continue
                    seen_links.add(link)
                    area_items.append(item)
            except Exception as exc:
                result["errors"].append({
                    "area": area,
                    "source": source_name,
                    "url": url,
                    "error": str(exc),
                })
        result["areas"][area] = area_items

    OUT_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(len(v) for v in result["areas"].values())
    print(f"Salvo em {OUT_FILE} ({total} itens válidos, {len(result['errors'])} erros)")
    return result


def fetch_article_text(url: str, max_chars: int = 12000) -> str:
    raw = http_get(url, timeout=20)
    text_html = raw.decode("utf-8", errors="replace")

    # Tenta isolar <article> ou <main> se existir
    for tag in ("article", "main"):
        match = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", text_html, re.IGNORECASE | re.DOTALL)
        if match and len(match.group(1)) > 500:
            text_html = match.group(1)
            break

    parser = _TextExtractor()
    parser.feed(text_html)
    parser.close()
    text = parser.get_text()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit("\n", 1)[0] + "\n\n[... truncado ...]"
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description="Coleta notícias para o blog T4U4T.")
    ap.add_argument("--article", metavar="URL", help="Baixa e imprime o texto limpo de um artigo.")
    args = ap.parse_args()

    if args.article:
        print(fetch_article_text(args.article))
    else:
        fetch_feeds()


if __name__ == "__main__":
    main()
