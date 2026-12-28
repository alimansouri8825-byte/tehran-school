#!/usr/bin/env python3
"""Collect Tehran-city school-status coverage from Google News RSS.
Publisher identity and URLs are kept in JSON for internal verification only;
the public UI intentionally does not display them.
"""
import json, os, re, time, hashlib
from datetime import datetime, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from html import unescape
from html.parser import HTMLParser

OUT = "news.json"
UA = "Mozilla/5.0 (compatible; TehranSchoolMonitor/1.0)"
QUERIES = [
    '"تعطیلی مدارس" تهران',
    '"غیرحضوری" مدارس تهران',
    '"مدارس تهران" (تعطیل OR مجازی OR حضوری)',
    'site:tehran.medu.gov.ir (تعطیلی OR غیرحضوری OR مجازی) مدارس',
    '(site:irna.ir OR site:isna.ir OR site:mehrnews.com OR site:tasnimnews.com OR site:farsnews.ir OR site:iribnews.ir) تهران مدارس تعطیلی',
]
OFFICIAL_DOMAINS = ("tehran.medu.gov.ir", "medu.gov.ir", "gov.ir", "ostan-th.ir")
EXCLUDE = ("کرج", "البرز", "پردیس", "دماوند", "فیروزکوه", "ورامین", "قرچک",
           "پاکدشت", "شهریار", "قدس", "ملارد", "رباط کریم", "اسلامشهر",
           "بهارستان", "ری", "شمیرانات", "رودهن", "بومهن", "لواسان")
TEHRAN_TERMS = ("تهران", "شهر تهران", "تهرانی", "پایتخت")
TERMS = ("مدرسه", "مدارس", "کلاس")
STATUS_TERMS = ("تعطیل", "غیرحضوری", "غیر حضوری", "مجازی", "حضوری", "تعلیق")
REASONS = [
    (("آلودگی هوا", "آلودگی"), "آلودگی هوا"),
    (("برف", "یخبندان", "سرما", "بارش"), "شرایط جوی، برف یا سرمای شدید"),
    (("آنفلوانزا", "بیماری", "کرونا", "شیوع"), "شیوع بیماری"),
    (("ناترازی انرژی", "مدیریت مصرف انرژی", "کمبود برق", "گاز"), "مدیریت مصرف انرژی"),
    (("زلزله", "شرایط اضطراری"), "شرایط اضطراری"),
]
def clean(s):
    s = unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()
def fetch(url):
    req = Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=18) as res:
                return res.read()
        except Exception as exc:
            if getattr(exc, "code", None) == 429 and attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise
def local_date(dt):
    return dt.astimezone(timezone.utc).isoformat() if dt else None
def parse_date(s):
    if not s: return None
    try:
        from email.utils import parsedate_to_datetime
        d = parsedate_to_datetime(s)
        return d.astimezone(timezone.utc)
    except Exception: return None
class ImageMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = ""
    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta": return
        a = dict(attrs)
        key = (a.get("property") or a.get("name") or "").lower()
        if key in ("og:image", "twitter:image", "twitter:image:src"):
            value = (a.get("content") or "").strip()
            if value.startswith("https://") and not self.image:
                self.image = value

def extract_image(url):
    if not url.startswith("https://"): return ""
    try:
        req = Request(url, headers={"User-Agent": UA})
        with urlopen(req, timeout=5) as res:
            raw = res.read(450000).decode("utf-8", "ignore")
        parser = ImageMeta()
        parser.feed(raw)
        return parser.image
    except Exception:
        return ""

def region_ok(text):
    t = text.replace("ي","ی").replace("ك","ک")
    if any(x in t for x in EXCLUDE): return False
    return (any(x in t for x in TEHRAN_TERMS)
            and any(x in t for x in TERMS)
            and any(x in t for x in STATUS_TERMS))
def kind_for(domain, title, summary):
    if any(domain.endswith(d) for d in OFFICIAL_DOMAINS):
        return "official"
    return "media"
def reason_for(text):
    for words, label in REASONS:
        if any(w in text for w in words): return label
    return "دلیل هنوز به‌صورت رسمی اعلام نشده است."
def main():
    now = datetime.now(timezone.utc)
    articles, errors, seen = [], [], set()
    for query in QUERIES:
        url = "https://news.google.com/rss/search?q=" + quote(query + " when:3d") + "&hl=fa&gl=IR&ceid=IR:fa"
        try:
            root = ET.fromstring(fetch(url))
            for item in root.findall(".//item"):
                title = clean(item.findtext("title"))
                desc = clean(item.findtext("description"))
                link = (item.findtext("link") or "").strip()
                pub = parse_date(item.findtext("pubDate"))
                source_el = item.find("source")
                publisher = clean(source_el.text if source_el is not None else "")
                source_url = source_el.attrib.get("url","") if source_el is not None else ""
                full = title + " " + desc
                if not title or not link or not region_ok(full): continue
                key = hashlib.sha1(re.sub(r"[^\w]", "", title.lower()).encode("utf-8")).hexdigest()
                if key in seen: continue
                seen.add(key)
                domain = ""
                try:
                    from urllib.parse import urlparse
                    domain = urlparse(source_url or link).netloc.lower()
                except Exception: pass
                kind = kind_for(domain, title, desc) if publisher else "unconfirmed"
                # Prefer a thumbnail supplied by the feed; otherwise try the publisher preview.
                image = ""
                for tag in ("{http://search.yahoo.com/mrss/}thumbnail", "{http://search.yahoo.com/mrss/}content"):
                    node = item.find(tag)
                    if node is not None:
                        candidate = node.attrib.get("url", "")
                        if candidate.startswith("https://"):
                            image = candidate
                            break
                articles.append({
                    "id": key, "title": title, "summary": desc[:420],
                    "published": local_date(pub), "image": image,
                    "kind": kind, "regionLabel": "شهر تهران",
                    "sourceName": publisher, "sourceUrl": source_url,
                    "articleUrl": link, "domain": domain,
                    "reasonCandidate": reason_for(full)
                })
        except Exception as exc:
            errors.append({"query": query, "error": str(exc)[:180]})
        time.sleep(0.8)
    articles.sort(key=lambda x: x.get("published") or "", reverse=True)
    # Fetch preview images for a small recent batch only.
    for article in articles[:18]:
        if not article["image"]:
            article["image"] = extract_image(article["articleUrl"])
    # No automatic closure decision from media coverage. A verified official
    # statement needs a direct official-source match and explicit status phrase.
    status = {
        "value": "unknown", "official": False,
        "reason": "دلیل رسمی هنوز اعلام نشده است.",
        "forDate": None,
        "note": "گزارش رسانه‌ای به‌تنهایی وضعیت قطعی مدارس را مشخص نمی‌کند."
    }
    official_candidates = [a for a in articles if a["kind"] == "official"]
    for a in official_candidates:
        t = a["title"] + " " + a["summary"]
        if any(k in t for k in ("غیرحضوری", "مجازی", "تعطیل", "تعطیلی", "حضوری")):
            # A headline from an official-domain result can be shown as an
            # official candidate; the status remains unknown until human review
            # because RSS snippets may be incomplete or refer to another date.
            status["note"] = "اطلاعیه‌ای از دامنه رسمی پیدا شده، اما تاریخ و دامنه دقیق اجرا نیازمند بررسی متن کامل است."
            break
    # Strip publisher identity and article URLs before publishing the public
    # JSON feed. They are used only during collection and classification.
    public_articles = [
        {k: v for k, v in article.items()
         if k not in ("sourceName", "sourceUrl", "articleUrl", "domain")}
        for article in articles[:80]
    ]
    data = {
        "generatedAt": now.isoformat(), "lastChecked": now.isoformat(),
        "sourcesMonitored": len(QUERIES),
        "healthLabel": "پایش انجام شد" if not errors else "برخی دریافت‌ها ناموفق بود",
        "healthPercent": round(100 * (len(QUERIES)-len(errors)) / len(QUERIES)),
        "errors": errors, "status": status,
        "prediction": {
            "label": "شواهد کافی نیست",
            "detail": "تا دریافت داده‌های قابل‌اتکا و چندمنبعی، پیش‌بینی تعطیلی ارائه نمی‌شود."
        },
        "history": [],
        "articles": public_articles
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("articles:", len(articles), "errors:", len(errors))
if __name__ == "__main__":
    main()
