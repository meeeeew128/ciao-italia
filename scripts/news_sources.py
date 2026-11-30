"""Official feeds and dated listings used for the morning edition."""
from dataclasses import dataclass
from html.parser import HTMLParser
import re
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    category: str
    excerpts: bool = False


REPUBBLICA = {
    "tecnologia": "tech", "spettacoli": "cinema", "moda-e-beauty": "style", "ambiente": "life",
    "politica": "news", "economia": "news", "cronaca": "life", "homepage": "news",
}
SOURCES = {
    key: Source("la Repubblica", f"https://www.repubblica.it/rss/{key}/rss2.0.xml", category, excerpts=True)
    for key, category in REPUBBLICA.items()
}
SOURCES.update({
    "rainews": Source("RaiNews", "https://www.rainews.it/rss/tutti", "news"),
    "artribune": Source("Artribune", "https://www.artribune.com/feed/", "art"),
    "istat": Source("Istat", "https://www.istat.it/feed/", "life"),
    "agid": Source("AgID", "https://www.agid.gov.it/it/rss.xml", "tech"),
    "startupitalia": Source("StartupItalia", "https://startupitalia.eu/feed/", "tech"),
    "domus": Source("Domus", "https://www.domusweb.it/it/notizie.html", "design"),
    "vogue-italia": Source("Vogue Italia", "https://www.vogue.it/feed/rss", "style"),
    "gambero-rosso": Source("Gambero Rosso", "https://www.gamberorosso.it/feed/", "travel"),
    "cinecitta": Source("Cinecittà News", "https://cinecittanews.it/feed/", "cinema"),
    "biennale": Source("La Biennale di Venezia", "https://www.labiennale.org/it/rss.xml", "art"),
})


class DomusIndex(HTMLParser):
    """Read the displayed headline and the publication day encoded in its URL."""

    def __init__(self, index_url):
        super().__init__()
        self.index_url = index_url
        self.items = []
        self.link = ""
        self.day = None
        self.title = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "a":
            self.link = attrs.get("href") or ""
            self.day = re.search(r"/it/notizie/(?:gallery/)?(\d{4})/(\d{2})/(\d{2})/", self.link)
            self.title = None
        elif tag == "span" and self.day and "inject-title" in (attrs.get("class") or "").split():
            self.title = []

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.day and self.title:
            title = " ".join(" ".join(self.title).split())
            self.items.append((title, "", urljoin(self.index_url, self.link), "", "-".join(self.day.groups())))
        if tag == "a":
            self.link = ""
            self.day = None
            self.title = None


def source_items(payload, source):
    if source.name == "Domus":
        parser = DomusIndex(source.url)
        parser.feed(payload.decode("utf-8", errors="replace"))
        parser.close()
        if not parser.items:
            raise ValueError("No dated articles found on Domus")
        yield from parser.items
        return

    root = ET.fromstring(payload)
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise ValueError("Expected RSS channel")
    for item in channel.findall("item"):
        yield (
            item.findtext("title") or "",
            item.findtext("description") or "",
            item.findtext("link") or "",
            " ".join(value.text or "" for value in item.findall("category")),
            item.findtext("pubDate") or "",
        )
