from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from html import escape
import json
import unittest

from news_sources import SOURCES
from translation import translation_issue
from update_news import DATA, article_copy, canonical, parse_feed, select, translated


class NewsPipelineTests(unittest.TestCase):
    def item(self, url, date, title="Mostra a Torino", section="Arte"):
        return f"""<item><link>{escape(url)}</link><pubDate>{format_datetime(date)}</pubDate>
            <title>{title}</title><description><![CDATA[<p>Una mostra apre a Torino.</p>]]></description>
            <category>{section}</category></item>"""

    def test_feed_and_translation(self):
        now = datetime.now(UTC)
        items = [
            self.item("https://torino.repubblica.it/arte/example-123456789/?rss", now - timedelta(hours=1)),
            self.item("https://repubblica.it/arte/stale/", now - timedelta(days=5)),
            self.item("https://another.it/example/", now),
            self.item("https://repubblica.it/calcio/example/", now, section="Calcio"),
        ]
        payload = ("<rss><channel>" + "".join(items) + "</channel></rss>").encode()
        article, = parse_feed(payload, "news", now)
        self.assertEqual(article["category"], "art")
        self.assertEqual(article["tags"], ["Torino", "トリノ"])
        self.assertEqual(article["it"]["summary"], "Una mostra apre a Torino.")
        self.assertTrue(article["url"].endswith("example-123456789"))
        self.assertEqual(list(translated([article], lambda _: "トリノ"))[0]["ja"]["title"], "トリノ")
        self.assertEqual(list(translated([article], lambda s: s)), [])

    def test_domus_dated_listing_and_title_translation(self):
        now = datetime(2026, 11, 30, 23, tzinfo=UTC)
        html = b'<a href="/it/notizie/2026/11/30/example.html"><span class="inject-title">Una mostra</span></a>'
        article, = parse_feed(html, "design", now, SOURCES["domus"])
        self.assertEqual(article["date"], "2026-11-30")
        self.assertEqual(article["source"], "Domus")
        self.assertEqual(article["it"]["summary"], "")
        self.assertEqual(list(translated([article], lambda _: "展覧会"))[0]["ja"],
                         {"title": "展覧会", "summary": ""})

    def test_localized_rss_timestamp_and_source_validation(self):
        now = datetime(2026, 11, 30, 23, tzinfo=UTC)
        valid = self.item("https://www.labiennale.org/it/news/mostra", now)
        unrelated = self.item("https://unrelated.example/it/news/mostra", now)
        payload = f"<rss><channel>{valid}{unrelated}</channel></rss>".replace("Mon,", "Lun,").encode()
        article, = parse_feed(payload, "art", now, SOURCES["biennale"])
        self.assertEqual(article["source"], "La Biennale di Venezia")
        self.assertEqual(article["it"]["summary"], "")

    def test_selection_prefers_last_day(self):
        now = datetime(2026, 11, 30, 23, tzinfo=UTC)
        rows = [{"url": f"https://example.org/{index}", "it": {"title": title},
                 "date": (now - timedelta(hours=hours)).isoformat(), "category": category}
                for index, (title, hours, category) in enumerate(
                    [("Ultime notizie", 1, "news"), ("Ancora notizie", 2, "news"), ("Mostra", 30, "art")])]
        self.assertEqual(select(rows, [], 2, now), rows[:2])

    def test_repetitive_or_numerically_incomplete_translations_are_skipped(self):
        title = "La nuova direttrice vuole trasformare Matera nell’isola dei musei. L’intervista"
        article = {"id": "matera", "it": {"title": title, "summary": ""}}
        repeated = "ミュージアム・インタビュー ミュージアム・インタビュー ミュージアム・インタビュー"
        self.assertEqual(translation_issue(title, repeated), "repeating phrase")
        self.assertEqual(list(translated([article], lambda _: repeated)), [])
        self.assertEqual(translation_issue(title, "新館長がマテーラを美術館の街にする構想"), "")
        self.assertEqual(translation_issue("Vino da 2.800 euro", "２，８００ユーロのワイン"), "")
        self.assertEqual(translation_issue("Vino da 2.800 euro", "８００ユーロのワイン"), "number missing or changed")
        self.assertEqual(translation_issue("8 anni e 7 mesi", "８年７か月"), "")

    def test_detail_is_optional_and_bounded(self):
        self.assertNotIn("detail", article_copy("Titolo", "Una frase."))
        copy = article_copy("Titolo", "Una frase. " + ("Seguita da altri dettagli. " * 30))
        self.assertEqual(copy["summary"], "Una frase.")
        self.assertLessEqual(len(copy["detail"]), 280)
        article = {"id": "sample", "it": copy}
        translations = {"Titolo": "見出し", "Una frase.": "概要", copy["detail"]: "記事の詳細"}
        self.assertEqual(list(translated([article], translations.get))[0]["ja"]["detail"], "記事の詳細")
        translations[copy["detail"]] = "Untranslated"
        self.assertNotIn("detail", list(translated([article], translations.get))[0]["ja"])

    def test_selection_deduplicates_url_title_and_publisher_id(self):
        now = datetime.now(UTC).isoformat()

        def row(path, title, category="news"):
            return {"url": "https://www.repubblica.it/" + path, "it": {"title": title},
                    "date": now, "category": category}

        existing = row("politica/original-123456789/?rss", "Una notizia")
        unique = row("moda/vestito-777777777/", "Moda a Milano", "style")
        candidates = [row("politica/updated-123456789/", "Titolo aggiornato"),
                      row("cronaca/reprint-234567890/", "Una notizia!"), unique]
        self.assertEqual(select(candidates, [existing], 15), [unique])
        self.assertEqual(canonical(existing["url"]), "https://www.repubblica.it/politica/original-123456789")

    def test_editorial_seed_schema(self):
        data = json.loads(DATA.read_text())["articles"]
        self.assertEqual(len({a["id"] for a in data}), len(data))
        for article in data:
            self.assertTrue(canonical(article["url"]))
            self.assertTrue(article["ja"]["title"] and article["it"]["title"])
            self.assertEqual(bool(article["ja"]["summary"]), bool(article["it"]["summary"]))
            self.assertTrue(article["source"])
            datetime.fromisoformat(article["date"])


if __name__ == "__main__":
    unittest.main()
