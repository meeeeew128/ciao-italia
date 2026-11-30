"""Archive a daily selection from the publisher's public RSS distribution."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
import json
import re
import unicodedata
import xml.etree.ElementTree as ET

from news_sources import SOURCES, source_items
from translation import translation_issue, translator

DATA = Path(__file__).resolve().parents[1] / "public" / "articles.json"
TOPICS = {
    "art": r"mostr[ae]|muse[oi]|galleri[ae]|biennale|arte",
    "design": r"architettura|architett[ioae]|design|arredamento",
    "style": r"moda|beauty|cosmetic[ai]|sfilat[ae]",
    "travel": r"turismo|viaggi[oi]|gastronomia|ristorant[ei]|cucina",
    "cinema": r"cinema|cinematografic[oa]|filmmaker",
    "tech": r"startup|start-up|intelligenza artificiale|cybersicurezza",
}
CITIES = {
    "Roma": "ローマ", "Milano": "ミラノ", "Napoli": "ナポリ", "Torino": "トリノ",
    "Firenze": "フィレンツェ", "Venezia": "ヴェネツィア", "Bologna": "ボローニャ",
    "Palermo": "パレルモ", "Genova": "ジェノヴァ", "Bari": "バーリ", "Matera": "マテーラ",
    "Sicilia": "シチリア", "Sardegna": "サルデーニャ", "Dolomiti": "ドロミーティ",
}
ENTITIES = (
    "TorinoFilmLab", "Cosmetica Italia", "Ben van Berkel", "Non Una Di Meno",
    "Politecnico di Torino", "Fondazione Prada", "Museo Nazionale del Cinema", "Giorgia Meloni",
    "Sergio Mattarella", "Giorgio Armani", "Gucci", "Ferrari", "Lamborghini", "Stellantis",
    "Intesa Sanpaolo", "UniCredit", "Dolomiti Superski", "intelligenza artificiale",
    "sostenibilità", "cortometraggi", "Venezia", "diritti", "mobilità", "lavoro",
)


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, value):
        self.parts.append(value)


def plain(value):
    parser = PlainText()
    parser.feed(value or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def normalize(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def canonical(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        return ""
    return urlunsplit(("https", parts.hostname.lower(), parts.path.rstrip("/"), "", ""))


def contains(text, phrase):
    return bool(re.search(r"(?<!\w)" + re.escape(phrase.casefold()) + r"(?!\w)", text.casefold()))


def classify(text, default):
    if default in ("tech", "style", "cinema"):
        return default
    return next((kind for kind, pattern in TOPICS.items() if re.search(r"\b(?:" + pattern + r")\b", text, re.I)), default)


def keywords(text):
    tags = [value for city, japanese in CITIES.items() if contains(text, city) for value in (city, japanese)]
    tags.extend(entity for entity in ENTITIES if contains(text, entity) and entity not in tags)
    return tags


def excerpt(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0] + "…"


def article_copy(title, description):
    first = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ü])", description, maxsplit=1)[0]
    summary = excerpt(first, 185)
    detail = excerpt(description, 280)
    copy = {"title": title, "summary": summary}
    if len(detail) > len(summary):
        copy["detail"] = detail
    return copy


def parse_feed(payload, default, now, source=None):
    source = source or SOURCES["homepage"]
    domain = urlsplit(source.url).hostname.removeprefix("www.")
    for raw_title, raw_summary, raw_url, raw_section, published in source_items(payload, source):
        try:
            day_only = re.fullmatch(r"\d{4}-\d{2}-\d{2}", published)
            if day_only:
                date = datetime.fromisoformat(published).replace(tzinfo=ZoneInfo("Europe/Rome"))
            else:
                # Some publishers localize the weekday; the remaining timestamp is RFC 2822.
                date = parsedate_to_datetime(published.split(",", 1)[-1].strip())
            if date.tzinfo is None or not now - timedelta(hours=72) <= date <= now:
                continue
            url = canonical(raw_url)
        except (TypeError, ValueError, OverflowError):
            continue
        title = plain(raw_title)
        summary = plain(raw_summary)
        if not title or not url or (source.excerpts and not summary):
            continue
        host = urlsplit(url).hostname or ""
        if not (host == domain or host.endswith("." + domain)):
            continue
        section = plain(raw_section)
        if re.search(r"\b(?:sport|calcio|esteri|mondo|commenti|editoriali|opinioni|shopping|pubbliredazionale)\b",
                     section, re.I):
            continue
        if re.match(r"/(?:commenti|editoriali|opinioni|sport|esteri|mondo)/", urlsplit(url).path):
            continue
        text = f"{title} {summary} {section}"
        copy = article_copy(title, summary) if source.excerpts else {"title": title, "summary": ""}
        yield {
            "id": sha256(url.encode()).hexdigest()[:24], "date": published if day_only else date.isoformat(),
            "url": url, "source": source.name, "category": classify(text, default), "it": copy,
            "tags": keywords(text), "machine": True,
        }


def published_at(article):
    date = datetime.fromisoformat(article["date"])
    return date if date.tzinfo else date.replace(tzinfo=ZoneInfo("Europe/Rome"))


def source_ids(article):
    host = urlsplit(article["url"]).hostname or ""
    match = re.search(r"-(\d{7,})/?$", urlsplit(article["url"]).path)
    identifiers = {canonical(article["url"]), normalize(article["it"]["title"])}
    if match and (host == "repubblica.it" or host.endswith(".repubblica.it")):
        identifiers.add(f"repubblica:{match[1]}")
    return identifiers - {""}


def select(candidates, archive, limit, now=None):
    seen = set().union(*(source_ids(article) for article in archive))
    groups = defaultdict(list)
    source_counts = Counter()
    fresh_since = (now or datetime.now(UTC)) - timedelta(hours=24)
    for article in sorted(candidates, key=published_at, reverse=True):
        identifiers = source_ids(article)
        if seen.isdisjoint(identifiers):
            seen.update(identifiers)
            groups[(published_at(article) >= fresh_since, article["category"])].append(article)
    selected = []
    while groups and len(selected) < limit:
        fresh = any(key[0] for key in groups)
        for category in [key for key in groups if key[0] == fresh]:
            if len(selected) >= limit:
                return selected
            group = groups[category]
            index = min(range(len(group)), key=lambda i: source_counts[group[i].get("source")])
            article = group.pop(index)
            selected.append(article)
            source_counts[article.get("source")] += 1
            if not groups[category]:
                del groups[category]
    return selected


def translated(articles, translate):
    for article in articles:
        copy = article["it"]
        japanese = {key: translate(copy[key]).strip() if copy[key] else "" for key in ("title", "summary")}
        required_results = (translation_issue(copy[key], value) for key, value in japanese.items() if copy[key])
        issue = next(filter(None, required_results), "")
        if issue:
            print(f"Article skipped ({issue}): {article['id']}")
            continue
        if copy.get("detail"):
            detail = translate(copy["detail"]).strip()
            if detail != japanese["summary"] and not translation_issue(copy["detail"], detail):
                japanese["detail"] = detail
        yield {**article, "ja": japanese}


def collect(now, fixture_dir=None):
    def read_feed(entry):
        key, source = entry
        try:
            if fixture_dir:
                path = fixture_dir / (f"ciao-{key}.html" if key == "domus" else f"ciao-{key}.xml")
                if not path.exists():
                    return None
                payload = path.read_bytes()
            else:
                request = Request(source.url, headers={"User-Agent": "CiaoItaliaRSS/1.0"})
                with urlopen(request, timeout=20) as feed:
                    payload = feed.read(8_000_000)
            rows = list(parse_feed(payload, source.category, now, source))
            print(f"{source.name} ({key}): {len(rows)} recent candidates")
            return rows
        except (OSError, ET.ParseError, ValueError) as error:
            print(f"Feed skipped ({key}): {error}")
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = [result for result in pool.map(read_feed, SOURCES.items()) if result is not None]
    if not results:
        raise RuntimeError("All sources failed")
    return [article for rows in results for article in rows]


def main():
    daily_limit = 30
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA)
    parser.add_argument("--fixture-dir", type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, daily_limit + 1), default=daily_limit)
    parser.add_argument("--check", action="store_true", help="Select articles without translating or writing")
    args = parser.parse_args()
    archive = json.loads(args.output.read_text(encoding="utf-8"))["articles"]
    now = datetime.now(UTC)
    candidates = collect(now, args.fixture_dir)
    selected = select(candidates, archive, args.limit if args.check else args.limit * 3, now)
    print(f"{min(len(selected), args.limit)} new articles targeted from {len(candidates)} feed entries")
    if args.check or not selected:
        return
    new = list(islice(translated(selected, translator()), args.limit))
    if not new:
        raise RuntimeError("No article has a complete Japanese translation")
    print(f"Adding {len(new)} translated articles")
    articles = sorted(new + archive, key=published_at, reverse=True)
    temporary = args.output.with_suffix(".tmp")
    temporary.write_text(json.dumps({"articles": articles}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)


if __name__ == "__main__":
    main()
