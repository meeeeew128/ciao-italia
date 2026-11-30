"""Archive a daily selection from the publisher's public RSS distribution."""
import argparse
from collections import defaultdict, deque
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

from translation import translator

DATA = Path(__file__).resolve().parents[1] / "public" / "articles.json"
SOURCE = "la Repubblica"
FEEDS = {
    "tecnologia": "tech", "spettacoli": "cinema", "moda-e-beauty": "style", "ambiente": "life",
    "politica": "news", "economia": "news", "cronaca": "life", "homepage": "news",
}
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


def parse_feed(payload, default, now):
    root = ET.fromstring(payload)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Expected RSS channel")
    for item in root.findall("channel/item"):
        try:
            date = parsedate_to_datetime(item.findtext("pubDate") or "")
            if date.tzinfo is None or not now - timedelta(hours=72) <= date <= now:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        title = plain(item.findtext("title"))
        summary = plain(item.findtext("description"))
        url = canonical(item.findtext("link") or "")
        if not title or not summary or not url:
            continue
        host = urlsplit(url).hostname or ""
        if not (host == "repubblica.it" or host.endswith(".repubblica.it")):
            continue
        section = plain(item.findtext("category"))
        if urlsplit(url).path.split("/")[1:2] in (["commenti"], ["editoriali"], ["opinioni"]):
            continue
        if re.search(r"\b(?:sport|calcio|esteri|mondo|commenti|editoriali|opinioni)\b", section, re.I):
            continue
        text = f"{title} {summary} {section}"
        yield {
            "id": sha256(url.encode()).hexdigest()[:24], "date": date.isoformat(), "url": url,
            "source": SOURCE, "category": classify(text, default), "it": article_copy(title, summary),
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


def select(candidates, archive, limit):
    seen = set().union(*(source_ids(article) for article in archive))
    groups = defaultdict(deque)
    for article in sorted(candidates, key=published_at, reverse=True):
        identifiers = source_ids(article)
        if seen.isdisjoint(identifiers):
            seen.update(identifiers)
            groups[article["category"]].append(article)
    selected = []
    while groups and len(selected) < limit:
        for category in list(groups):
            if len(selected) >= limit:
                return selected
            selected.append(groups[category].popleft())
            if not groups[category]:
                del groups[category]
    return selected


def translated(articles, translate):
    for article in articles:
        copy = article["it"]
        japanese = {key: translate(copy[key]).strip() for key in ("title", "summary")}
        has_japanese = r"[ぁ-ゟァ-ヿ一-鿿]"
        if not all(re.search(has_japanese, value) for value in japanese.values()):
            print(f"Article skipped (incomplete Japanese translation): {article['id']}")
            continue
        if copy.get("detail"):
            detail = translate(copy["detail"]).strip()
            if re.search(has_japanese, detail) and detail != japanese["summary"]:
                japanese["detail"] = detail
        yield {**article, "ja": japanese}


def collect(now, fixture_dir=None):
    candidates = []
    successful = 0
    for section, category in FEEDS.items():
        try:
            if fixture_dir:
                path = fixture_dir / f"ciao-{section}.xml"
                if not path.exists():
                    continue
                payload = path.read_bytes()
            else:
                request = Request(f"https://www.repubblica.it/rss/{section}/rss2.0.xml",
                                  headers={"User-Agent": "CiaoItaliaRSS/1.0"})
                with urlopen(request, timeout=20) as feed:
                    payload = feed.read(2_000_000)
            candidates.extend(list(parse_feed(payload, category, now)))
            successful += 1
        except (OSError, ET.ParseError, ValueError) as error:
            print(f"Feed skipped ({section}): {error}")
    if not successful:
        raise RuntimeError("All RSS feeds failed")
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA)
    parser.add_argument("--fixture-dir", type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, 16), default=15)
    parser.add_argument("--check", action="store_true", help="Select articles without translating or writing")
    args = parser.parse_args()
    archive = json.loads(args.output.read_text(encoding="utf-8"))["articles"]
    candidates = collect(datetime.now(UTC), args.fixture_dir)
    selected = select(candidates, archive, args.limit if args.check else args.limit * 3)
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
