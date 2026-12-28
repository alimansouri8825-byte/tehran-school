import sys, unittest, json, re, subprocess, tempfile
from pathlib import Path
from html.parser import HTMLParser
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import update_news

class MonitorTests(unittest.TestCase):
    def test_tehran_notice(self):
        self.assertTrue(update_news.region_ok("تعطیلی مدارس شهر تهران به علت آلودگی هوا"))
    def test_other_city_rejected(self):
        self.assertFalse(update_news.region_ok("تعطیلی مدارس کرج و تهران"))
    def test_non_school_rejected(self):
        self.assertFalse(update_news.region_ok("تعطیلی ادارات شهر تهران"))
    def test_virtual_school_notice(self):
        self.assertTrue(update_news.region_ok("مدارس تهران فردا غیرحضوری است"))
    def test_stable_deduplication(self):
        self.assertEqual(update_news.article_id("تعطیلی مدارس تهران"), update_news.article_id("تعطیلی مدارس تهران"))
    def test_own_site_has_public_identity(self):
        self.assertEqual(update_news.first_party_identity("https://alimansouri8825-byte.github.io/tehran-air/"), ("TEHRAN AIR", "https://alimansouri8825-byte.github.io/tehran-air/"))
        self.assertEqual(update_news.first_party_identity("https://alimansouri8825-byte.github.io/mansouri-game/"), ("MANSOURI GAME", "https://alimansouri8825-byte.github.io/mansouri-game/"))
    def test_external_publisher_has_no_public_identity(self):
        self.assertIsNone(update_news.first_party_identity("https://www.irna.ir/news/123"))
        self.assertIsNone(update_news.first_party_identity("https://news.google.com/rss/articles/123"))
    def test_lookalike_domain_is_rejected(self):
        self.assertIsNone(update_news.first_party_identity("https://alimansouri8825-byte.github.io.evil.example/tehran-air/"))
    def test_telegram_parser(self):
        sample = '<div class="tgme_widget_message_wrap"><div class="tgme_widget_message"><div class="tgme_widget_message_text">مدارس تهران فردا غیرحضوری است</div><a class="tgme_widget_message_date" datetime="2026-12-28T10:00:00+00:00" href="https://t.me/irimedu/123"></a></div></div>'
        parser = update_news.TelegramParser()
        parser.feed(sample)
        self.assertEqual(len(parser.messages), 1)
        self.assertIn("تهران", parser.messages[0]["text"])
        self.assertIsNotNone(parser.messages[0]["published"])

class HtmlCheck(HTMLParser):
    def __init__(self):
        super().__init__(); self.ids=[]; self.capture=False; self.js=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if "id" in a: self.ids.append(a["id"])
        if tag=="script" and not a.get("src"): self.capture=True
    def handle_endtag(self, tag):
        if tag=="script": self.capture=False
    def handle_data(self, data):
        if self.capture: self.js.append(data)

def validate_site():
    root=Path(__file__).resolve().parent
    parser=HtmlCheck(); parser.feed((root/"index.html").read_text(encoding="utf-8"))
    duplicates=sorted({x for x in parser.ids if parser.ids.count(x)>1})
    if duplicates: raise AssertionError(f"duplicate HTML IDs: {duplicates}")
    required_air_ids={"airHeading","airAqi","airStatus","airAdvice","airPm25","airPm10","airEuAqi","airUpdated"}
    missing_air=sorted(required_air_ids-set(parser.ids))
    if missing_air: raise AssertionError(f"missing air-quality panel IDs: {missing_air}")
    js="".join(parser.js)
    if "loadAirQuality" not in js or "tehran-air/data/air-quality.json" not in js:
        raise AssertionError("TEHRAN AIR data integration is missing")
    if "function firstPartyBadge" not in js or "منبع داخلی:" not in js:
        raise AssertionError("first-party source badge is missing")
    if "90*60*1000" not in js:
        raise AssertionError("air-data freshness guard is missing")
    refs=set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", js))
    missing=sorted(refs-set(parser.ids))
    if missing: raise AssertionError(f"JS references missing HTML IDs: {missing}")
    with tempfile.NamedTemporaryFile("w",suffix=".js",encoding="utf-8",delete=False) as f:
        f.write(js); name=f.name
    try: subprocess.run(["node","--check",name],check=True,capture_output=True,text=True)
    finally: Path(name).unlink(missing_ok=True)
    feed=json.loads((root/"news.json").read_text(encoding="utf-8"))
    if not isinstance(feed.get("articles"),list): raise AssertionError("articles must be an array")
    hidden={"sourceName","sourceUrl","articleUrl","domain"}
    allowed={"TEHRAN AIR":"https://alimansouri8825-byte.github.io/tehran-air/","MANSOURI GAME":"https://alimansouri8825-byte.github.io/mansouri-game/"}
    for i,a in enumerate(feed["articles"]):
        if hidden.intersection(a): raise AssertionError(f"external publisher metadata leaked in article {i}")
        if "firstPartyName" in a or "firstPartyUrl" in a:
            name=a.get("firstPartyName")
            if name not in allowed or a.get("firstPartyUrl")!=allowed[name]:
                raise AssertionError(f"unapproved first-party identity in article {i}")
        for key in ("id","title","kind","regionLabel"):
            if not a.get(key): raise AssertionError(f"article {i} missing {key}")
    print(f"Dashboard HTML/JS OK; {len(parser.ids)} IDs; air-quality panel and freshness guard OK; feed JSON OK; {len(feed['articles'])} public articles")

if __name__=="__main__":
    validate_site()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
