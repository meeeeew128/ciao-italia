from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from html import escape
import json
import unittest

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
            self.assertTrue(article["ja"]["title"] and article["it"]["summary"])
            self.assertTrue(article["source"])
            datetime.fromisoformat(article["date"])


if __name__ == "__main__":
    unittest.main()
