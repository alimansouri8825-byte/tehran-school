#!/usr/bin/env python3
"""Collect public Tehran-city school news from RSS and an official public Telegram feed.

Publisher details are used only for internal verification and are removed from
the public JSON. The collector never declares a school closure automatically.
"""
import hashlib
import json
import random
import re
import time
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

OUT = "news.json"
UA = "Mozilla/5.0 (compatible; TehranSchoolMonitor/2.0; +https://github.com/alimansouri8825-byte/tehran-school)"
TEHRAN = ZoneInfo("Asia/Tehran")

QUERIES = [
    'مدارس تهران',
    'تعطیلی مدارس تهران OR غیرحضوری مدارس تهران OR مجازی مدارس تهران',
    'آموزش و پرورش تهران مدارس دانش آموزان معلمان',
    'امتحانات مدارس تهران OR حضوری مدارس تهران',
    'مدارس تهران آلودگی هوا برف سرما آنفلوانزا',
]
DIRECT_FEEDS = [
    "https://www.isna.ir/rss",
    "https://www.mehrnews.com/rss",
    "https://www.khabaronline.ir/rss",
    "https://www.yjc.ir/fa/rss/allnews",
    "https://www.hamshahrionline.ir/rss",
    "https://www.tabnak.ir/fa/rss/allnews",
    "https://www.asriran.com/fa/rss/allnews",
    "https://www.irna.ir/rss/tp/32",
]

OFFICIAL_DOMAINS = ("tehran.medu.gov.ir", "medu.gov.ir", "gov.ir", "ostan-th.ir")
OFFICIAL_TELEGRAM = "irimedu"
EXCLUDE = (
    "کرج", "البرز", "پردیس", "دماوند", "فیروزکوه", "ورامین", "قرچک",
    "پاکدشت", "شهریار", "قدس", "ملارد", "رباط کریم", "اسلامشهر",
    "بهارستان", "ری", "شمیرانات", "رودهن", "بومهن", "لواسان",
)
STATUS_TERMS = ("تعطیل", "غیرحضوری", "غیر حضوری", "مجازی", "حضوری", "تعلیق")
SCHOOL_TERMS = ("مدرسه", "مدارس", "کلاس", "دانش‌آموز", "دانش آموز", "آموزش‌وپرورش", "آموزش و پرورش", "معلم", "امتحان")
REASONS = [
    (("آلودگی هوا", "آلودگی"), "آلودگی هوا"),
    (("برف", "یخبندان", "سرما", "بارش"), "شرایط جوی، برف یا سرمای شدید"),
    (("آنفلوانزا", "بیماری", "کرونا", "شیوع"), "شیوع بیماری"),
    (("ناترازی انرژی", "مدیریت مصرف انرژی", "کمبود برق", "گاز"), "مدیریت مصرف انرژی"),
    (("زلزله", "شرایط اضطراری"), "شرایط اضطراری"),
]

FIRST_PARTY_SITES = {
    ("alimansouri8825-byte.github.io", "/tehran-air"): ("TEHRAN AIR", "https://alimansouri8825-byte.github.io/tehran-air/"),
    ("alimansouri8825-byte.github.io", "/mansouri-game"): ("MANSOURI GAME", "https://alimansouri8825-byte.github.io/mansouri-game/"),
}

def first_party_identity(url):
    """Expose a publisher label/link only for the user's own published sites."""
    try:
        parsed = urlparse(url)
        path = parsed.path.rstrip("/")
        if parsed.scheme != "https":
            return None
        for (host, prefix), identity in FIRST_PARTY_SITES.items():
            if parsed.hostname == host and (path == prefix or path.startswith(prefix + "/")):
                return identity
    except Exception:
        pass
    return None

def clean(value):
    value = unescape(re.sub(r"<[^>]+>", " ", value or ""))
    value = value.replace("\u200c", " ")
    return re.sub(r"\s+", " ", value).strip()

def fetch(url, timeout=8):
    request = Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/xml, text/html;q=0.9, */*;q=0.8",
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.5",
    })
    last_error = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            code = getattr(exc, "code", None)
            retryable = code == 429 or (code is not None and 500 <= code < 600) or isinstance(exc, (URLError, TimeoutError, OSError))
            if attempt == 2 or not retryable:
                break
            # Back off more gently when a publisher rate-limits the collector.
            time.sleep((2, 5, 9)[attempt] + random.random())
    raise last_error

def parse_date(value):
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None

def iso(value):
    return value.astimezone(timezone.utc).isoformat() if value else None

def is_excluded_region(text):
    # Match complete Persian words/phrases, not accidental substrings such as
    # «ری» inside «غیرحضوری».
    for place in EXCLUDE:
        if re.search(r"(?<!\w)" + re.escape(place) + r"(?!\w)", text):
            return True
    return False

def region_ok(text, require_tehran=True, region_text=None):
    normalized = clean(text).replace("ي", "ی").replace("ك", "ک")
    return (
        (not require_tehran or "تهران" in normalized)
        and any(term in normalized for term in SCHOOL_TERMS)
        and not is_excluded_region(clean(region_text if region_text is not None else normalized))
    )

def reason_for(text):
    for words, label in REASONS:
        if any(word in text for word in words):
            return label
    return "دلیل هنوز به‌صورت رسمی اعلام نشده است."

def article_id(title):
    normalized = re.sub(r"[^\w]", "", title.lower())
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()

class TelegramParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.messages = []
        self.current = None
        self.capture_text = False
        self.capture_depth = 0
        self.wrapper_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "div" and "tgme_widget_message_wrap" in classes:
            self.current = {"text": "", "published": None, "url": ""}
            self.wrapper_depth = 1
        elif self.current is not None and tag == "div":
            self.wrapper_depth += 1
        if self.current is None:
            return
        if tag == "div" and "tgme_widget_message_text" in classes:
            self.capture_text = True
            self.capture_depth = 1
        elif self.capture_text and tag not in ("br", "img", "hr", "meta", "link", "input"):
            self.capture_depth += 1
        if tag == "a" and "tgme_widget_message_date" in classes:
            self.current["published"] = parse_date(attrs.get("datetime"))
            self.current["url"] = attrs.get("href", "")

    def handle_startendtag(self, tag, attrs):
        if self.capture_text and tag == "br" and self.current is not None:
            self.current["text"] += " "

    def handle_data(self, data):
        if self.capture_text and self.current is not None:
            self.current["text"] += data

    def handle_endtag(self, tag):
        if self.capture_text:
            self.capture_depth -= 1
            if self.capture_depth <= 0:
                self.capture_text = False
                self.capture_depth = 0
        if tag == "div" and self.current is not None:
            self.wrapper_depth -= 1
            if self.wrapper_depth <= 0:
                if self.current.get("text", "").strip():
                    self.messages.append(self.current)
                self.current = None
                self.wrapper_depth = 0

def collect_telegram(articles, seen, errors):
    url = f"https://t.me/s/{OFFICIAL_TELEGRAM}"
    try:
        raw = fetch(url, timeout=8).decode("utf-8", "replace")
        parser = TelegramParser()
        parser.feed(raw)
        for message in parser.messages:
            text = clean(message.get("text"))
            if not text or not region_ok(text):
                continue
            title = text[:180].strip()
            key = article_id(title)
            if key in seen:
                continue
            seen.add(key)
            published = message.get("published")
            articles.append({
                "id": key,
                "title": title,
                "summary": text[:420],
                "published": iso(published),
                "image": "",
                "kind": "official",
                "regionLabel": "شهر تهران",
                "sourceName": "وزارت آموزش‌وپرورش / کانال عمومی رسمی",
                "sourceUrl": url,
                "articleUrl": message.get("url") or url,
                "domain": "t.me",
                "reasonCandidate": reason_for(text),
            })
    except Exception as exc:
        errors.append({"source": "official_public_feed", "error": str(exc)[:160]})

def extract_image(item):
    """Extract a real article image from common RSS media/enclosure/HTML fields."""
    candidates = []
    for tag in (
        "{http://search.yahoo.com/mrss/}thumbnail",
        "{http://search.yahoo.com/mrss/}content",
    ):
        for node in item.findall(tag):
            url = node.attrib.get("url", "")
            if url.startswith("//"):
                url = "https:" + url
            if url.startswith("https://"):
                candidates.append(url)
    for node in item.findall("enclosure"):
        url = node.attrib.get("url", "")
        mime = node.attrib.get("type", "").lower()
        if url.startswith("https://") and (mime.startswith("image/") or not mime):
            candidates.append(url)
    html_fields = [
        item.findtext("description") or "",
        item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "",
    ]
    for field in html_fields:
        match = re.search(r"<img\b[^>]*?src=[\"'](https?://[^\"']+)[\"']", field, re.I)
        if match:
            candidates.append(unescape(match.group(1)))
    for candidate in candidates:
        candidate = candidate.strip()
        if candidate.startswith("https://"):
            return candidate
    return ""


def collect_direct_feeds(articles, seen, errors):
    """Read established Iranian news RSS feeds as a fallback to search RSS."""
    for feed_url in DIRECT_FEEDS:
        try:
            root = ET.fromstring(fetch(feed_url, timeout=8))
            for item in root.findall(".//item"):
                title = clean(item.findtext("title"))
                summary = clean(item.findtext("description"))
                link = (item.findtext("link") or "").strip()
                combined = title + " " + summary
                if not title or not link or not region_ok(combined, require_tehran=True, region_text=title):
                    continue
                key = article_id(title)
                if key in seen:
                    continue
                seen.add(key)
                published = parse_date(item.findtext("pubDate"))
                if published and published < datetime.now(timezone.utc) - timedelta(days=30):
                    continue
                domain = urlparse(feed_url).netloc.lower()
                publisher = domain.removeprefix("www.")
                official = any(domain.endswith(d) for d in OFFICIAL_DOMAINS)
                articles.append({
                    "id": key,
                    "title": title,
                    "summary": summary[:420],
                    "published": iso(published),
                    "image": extract_image(item),
                    "kind": "official" if official else "media",
                    "regionLabel": "شهر تهران",
                    "sourceName": publisher,
                    "sourceUrl": feed_url,
                    "articleUrl": link,
                    "domain": domain,
                    "reasonCandidate": reason_for(combined),
                })
        except Exception as exc:
            errors.append({"source": urlparse(feed_url).netloc or "direct_rss", "error": str(exc)[:160]})

def collect_google_news(articles, seen, errors):
    for query in QUERIES:
        url = "https://news.google.com/rss/search?q=" + quote(query + " when:30d") + "&hl=fa&gl=IR&ceid=IR:fa"
        try:
            root = ET.fromstring(fetch(url))
            for item in root.findall(".//item"):
                title = clean(item.findtext("title"))
                summary = clean(item.findtext("description"))
                link = (item.findtext("link") or "").strip()
                published = parse_date(item.findtext("pubDate"))
                source = item.find("source")
                publisher = clean(source.text if source is not None else "")
                source_url = source.attrib.get("url", "") if source is not None else ""
                combined = title + " " + summary
                # Every Google News query is explicitly Tehran-scoped. Headlines
                # often omit the city name even when the search result is local,
                # so use the query scope here while still rejecting other cities.
                if not title or not link or not region_ok(combined, require_tehran=False, region_text=title):
                    continue
                key = article_id(title)
                if key in seen:
                    continue
                seen.add(key)
                domain = urlparse(source_url or link).netloc.lower()
                official = bool(publisher) and any(domain.endswith(d) for d in OFFICIAL_DOMAINS)
                image = ""
                for tag in (
                    "{http://search.yahoo.com/mrss/}thumbnail",
                    "{http://search.yahoo.com/mrss/}content",
                ):
                    node = item.find(tag)
                    candidate = node.attrib.get("url", "") if node is not None else ""
                    if candidate.startswith("https://"):
                        image = candidate
                        break
                first_party = first_party_identity(source_url or link)
                article = {
                    "id": key,
                    "title": title,
                    "summary": summary[:420],
                    "published": iso(published),
                    "image": image,
                    "kind": "official" if official else ("media" if publisher else "unconfirmed"),
                    "regionLabel": "شهر تهران",
                    "sourceName": publisher,
                    "sourceUrl": source_url,
                    "articleUrl": link,
                    "domain": domain,
                    "reasonCandidate": reason_for(combined),
                }
                if first_party:
                    article["firstPartyName"], article["firstPartyUrl"] = first_party
                articles.append(article)
        except Exception as exc:
            errors.append({"source": "news_search", "error": str(exc)[:160]})
        time.sleep(1.5)


def collect_prediction():
    """Estimate tomorrow's closure likelihood from fresh Tehran air and weather data."""
    factors = []
    score = 0
    sources = []
    try:
        air_url = "https://alimansouri8825-byte.github.io/tehran-air/data/air-quality.json"
        air = json.loads(fetch(air_url, timeout=10))
        fetched_at = parse_date(air.get("fetchedAt"))
        age = (datetime.now(timezone.utc) - fetched_at).total_seconds() if fetched_at else None
        aqi = float((air.get("data") or {}).get("current", {}).get("us_aqi"))
        if air.get("status") != "ok" or age is None or age < -300 or age > 5400:
            raise ValueError("stale air data")
        sources.append("TEHRAN AIR")
        if aqi >= 200:
            score += 3
            factors.append(f"آلودگی بسیار زیاد: US AQI={aqi:.0f}")
        elif aqi >= 150:
            score += 2
            factors.append(f"آلودگی ناسالم: US AQI={aqi:.0f}")
        elif aqi >= 101:
            score += 1
            factors.append(f"آلودگی برای گروه‌های حساس: US AQI={aqi:.0f}")
        else:
            factors.append(f"آلودگی در محدوده پایین‌تر: US AQI={aqi:.0f}")
    except Exception:
        factors.append("داده تازه آلودگی هوا دریافت نشد.")

    try:
        url = ("https://api.open-meteo.com/v1/forecast?latitude=35.70&longitude=51.40"
               "&daily=temperature_2m_min,temperature_2m_max,apparent_temperature_min,"
               "precipitation_probability_max,snowfall_sum,weather_code,wind_speed_10m_max"
               "&timezone=Asia%2FTehran&forecast_days=3")
        weather = json.loads(fetch(url, timeout=12))
        daily = weather.get("daily") or {}
        target = (datetime.now(TEHRAN).date() + timedelta(days=1)).isoformat()
        i = (daily.get("time") or []).index(target)
        tmin = float(daily["temperature_2m_min"][i])
        tmax = float(daily["temperature_2m_max"][i])
        feels = float(daily["apparent_temperature_min"][i])
        snow = float(daily["snowfall_sum"][i] or 0)
        rain = float(daily["precipitation_probability_max"][i] or 0)
        code = int(daily["weather_code"][i])
        wind = float(daily["wind_speed_10m_max"][i] or 0)
        sources.append("Open-Meteo")
        factors.append(f"دمای فردا: کمینه {tmin:.0f}°، بیشینه {tmax:.0f}°، دمای احساسی کمینه {feels:.0f}°")
        if feels <= -5:
            score += 3
            factors.append("برودت بسیار شدید و دمای احساسی زیر ۵- درجه")
        elif feels <= -1:
            score += 2
            factors.append("دمای احساسی زیر صفر؛ سرمای قابل توجه")
        elif tmin <= 3:
            score += 1
            factors.append("هوای سرد با کمینه ۳ درجه یا کمتر")
        else:
            factors.append("سرمای شدید در کمینه دما دیده نمی‌شود")
        if snow >= 1:
            score += 3
            factors.append(f"بارش برف قابل توجه: {snow:.1f} سانتی‌متر")
        elif snow > 0:
            score += 2
            factors.append(f"احتمال برف خفیف: {snow:.1f} سانتی‌متر")
        elif code in (56, 57, 66, 67, 71, 73, 75, 77, 85, 86):
            score += 2
            factors.append("کد هواشناسی نشان‌دهنده برف یا یخ‌زدگی است")
        else:
            factors.append(f"احتمال بیشینه بارش: {rain:.0f}٪؛ برف قابل توجه پیش‌بینی نشده")
        if wind >= 45:
            score += 1
            factors.append(f"باد شدید با سرعت تا {wind:.0f} کیلومتر بر ساعت")
    except Exception:
        factors.append("پیش‌بینی تازه هواشناسی فردا دریافت نشد.")

    if not sources:
        label = "شواهد کافی نیست"
        detail = "هیچ‌یک از منابع اصلی داده تازه نداشتند."
    elif score >= 6:
        label = "احتمال تعطیلی: زیاد"
        detail = "چند عامل جوی یا آلودگی هم‌زمان و شدید دیده شده؛ احتمال بالاتر از حالت عادی است، اما قطعی نیست."
    elif score >= 3:
        label = "احتمال تعطیلی: متوسط"
        detail = "برخی عوامل مؤثر وجود دارند؛ تصمیم نهایی فقط با اطلاعیه رسمی مشخص می‌شود."
    else:
        label = "احتمال تعطیلی: کم"
        detail = "فعلاً نشانه پرقدرتی از شرایط جوی یا آلودگی برای تعطیلی دیده نمی‌شود؛ این تضمین حضوری بودن نیست."
    if len(sources) == 1:
        detail += " فقط یکی از دو منبع اصلی داده تازه داشت."
    return {"label": label, "detail": detail, "score": score,
            "forDate": (datetime.now(TEHRAN).date() + timedelta(days=1)).isoformat(),
            "sources": sources, "factors": factors,
            "method": "برآورد غیررسمی بر پایه US AQI، دمای کمینه و احساسی، برف، یخ‌زدگی و باد."}


def main():
    now = datetime.now(timezone.utc)
    articles, errors, seen = [], [], set()
    previous = {}
    try:
        with open(OUT, "r", encoding="utf-8") as old_file:
            previous = json.load(old_file)
    except Exception:
        previous = {}

    # Direct public feed from the Ministry's public information channel.
    collect_telegram(articles, seen, errors)
    # Direct publisher feeds provide a fallback if search RSS is sparse.
    collect_direct_feeds(articles, seen, errors)
    # Search fewer, broader queries to avoid Google News rate limits.
    collect_google_news(articles, seen, errors)

    # Keep recent previously collected stories during temporary publisher outages.
    # This prevents a single 429 or short RSS outage from making the news area empty.
    cutoff = now - timedelta(days=30)
    for cached in previous.get("articles", []):
        if not isinstance(cached, dict) or not cached.get("title"):
            continue
        published = parse_date(cached.get("published"))
        if not published or published < cutoff:
            continue
        key = cached.get("id") or article_id(cached["title"])
        if key in seen:
            continue
        seen.add(key)
        articles.append({
            key_name: value for key_name, value in cached.items()
            if key_name in ("id", "title", "summary", "published", "image", "kind",
                            "regionLabel", "reasonCandidate", "firstPartyName", "firstPartyUrl")
        })

    articles.sort(key=lambda item: item.get("published") or "", reverse=True)

    local_now = now.astimezone(TEHRAN)
    local_today = local_now.date()
    tomorrow = local_today + timedelta(days=1)
    status = {
        "value": "unknown",
        "official": False,
        "reason": "تا ساعت ۱۰ شب منتظر اطلاعیه رسمی درباره وضعیت مدارس تهران هستیم.",
        "forDate": tomorrow.isoformat(),
        "note": "اگر تا ساعت ۲۲:۰۰ اطلاعیه رسمی تعطیلی منتشر نشود، وضعیت به‌صورت پیش‌فرض حضوری نمایش داده می‌شود؛ اطلاعیه رسمی بعدی می‌تواند آن را به غیرحضوری تغییر دهد.",
        "details": {key: {"value": "unknown", "note": "اطلاعیه صریحی برای این مورد ثبت نشده است."} for key in ("primary", "lower_secondary", "upper_secondary")},
    }

    # Same-day official Ministry channel notices take priority over the 10 PM default.
    official_candidates = [
        a for a in articles
        if a.get("kind") == "official"
        and a.get("sourceName") == "وزارت آموزش‌وپرورش / کانال عمومی رسمی"
        and a.get("published")
        and parse_date(a["published"])
        and parse_date(a["published"]).astimezone(TEHRAN).date() == local_today
    ]
    for article in sorted(official_candidates, key=lambda a: a.get("published") or "", reverse=True):
        notice_text = clean(article.get("title", "") + " " + article.get("summary", ""))
        normalized = notice_text.replace("ي", "ی").replace("ك", "ک")
        # Record level/exam status only when the same sentence explicitly names
        # that group and clearly states an in-person or remote/cancelled outcome.
        sentences = re.split(r"[؛.!؟\n]+", normalized)
        scoped_groups = {
            "primary": ("ابتدایی", "دبستان"),
            "lower_secondary": ("متوسطه اول", "راهنمایی"),
            "upper_secondary": ("متوسطه دوم",),
        }
        for group_key, terms in scoped_groups.items():
            for sentence in sentences:
                if not any(term in sentence for term in terms):
                    continue
                remote = any(term in sentence for term in ("غیرحضوری", "غیر حضوری", "مجازی", "آنلاین", "لغو امتحان", "امتحانات لغو", "امتحان لغو")) or (bool(re.search(r"(?:تعطیل است|تعطیل هستند|تعطیل شد|تعطیل خواهند بود|تعطیل اعلام شد)", sentence)) and not any(term in sentence for term in ("تعطیل نیست", "تعطیلی منتفی", "تعطیل نخواهد بود")))
                onsite = any(term in sentence for term in ("حضوری", "برگزار می‌شود", "برگزار خواهد شد")) and not remote
                if remote or onsite:
                    status["details"][group_key] = {
                        "value": "online" if remote else "in_person",
                        "note": "بر اساس عبارت صریح اطلاعیه رسمی؛ جزئیات کامل اطلاعیه را بررسی کنید.",
                    }
                    break
        if "تهران" not in normalized or not any(term in normalized for term in SCHOOL_TERMS):
            continue

        says_not_closed = any(term in normalized for term in ("تعطیل نیست", "تعطیلی منتفی", "تعطیل نخواهد بود"))
        explicit_closure = bool(re.search(
            r"(?:مدارس|مدرسه).{0,100}(?:تعطیل است|تعطیل هستند|تعطیل شد|تعطیل خواهند بود|تعطیل اعلام شد|تعطیل اعلام می‌شود|تعطیل می‌باشد|تعطیل می‌گردد)",
            normalized,
        )) or bool(re.search(
            r"(?:تعطیل است|تعطیل هستند|تعطیل شد|تعطیل خواهند بود).{0,100}(?:مدارس|مدرسه)",
            normalized,
        ))
        negative_mode = (
            any(term in normalized for term in ("غیرحضوری", "غیر حضوری", "مجازی", "آنلاین"))
            or (explicit_closure and not says_not_closed)
        )
        positive_mode = "حضوری" in normalized and not negative_mode

        if negative_mode:
            status.update({
                "value": "online",
                "official": True,
                "reason": "اطلاعیه رسمی، مدارس تهران را غیرحضوری یا تعطیل اعلام کرده است.",
                "forDate": tomorrow.isoformat(),
                "note": "وضعیت بر اساس اطلاعیه رسمی کانال عمومی وزارت آموزش‌وپرورش تغییر کرده است. جزئیات پایه‌ها و محدوده را در متن اطلاعیه بررسی کنید.",
            })
            break
        if positive_mode:
            status.update({
                "value": "in_person",
                "official": True,
                "reason": "اطلاعیه رسمی، برگزاری حضوری مدارس تهران را اعلام کرده است.",
                "forDate": tomorrow.isoformat(),
                "note": "وضعیت بر اساس اطلاعیه رسمی کانال عمومی وزارت آموزش‌وپرورش ثبت شده است.",
            })
            break

    # At 22:00 Tehran time, if no explicit official closure notice was found,
    # show the next day's default as in-person. A later workflow run can override it.
    if status["value"] == "unknown" and (local_now.hour, local_now.minute) >= (22, 0):
        status.update({
            "value": "in_person",
            "official": False,
            "reason": "تا ساعت ۱۰ شب اطلاعیه رسمی تعطیلی برای مدارس تهران دریافت نشد؛ وضعیت پیش‌فرض حضوری است.",
            "forDate": tomorrow.isoformat(),
            "note": "این وضعیت پیش‌فرض است، نه اطلاعیه رسمی. اگر اطلاعیه رسمی تعطیلی یا غیرحضوری بعداً منتشر شود، با اجرای پایش به «غیرحضوری» تغییر می‌کند.",
        })

    public_articles = []
    for article in articles[:80]:
        public_article = {
            key: value for key, value in article.items()
            if key not in ("sourceName", "sourceUrl", "articleUrl", "domain")
        }
        # Only first-party projects may have a public publisher label or link.
        identity = first_party_identity(article.get("sourceUrl") or article.get("articleUrl") or "")
        if identity:
            public_article["firstPartyName"], public_article["firstPartyUrl"] = identity
        else:
            public_article.pop("firstPartyName", None)
            public_article.pop("firstPartyUrl", None)
        public_articles.append(public_article)
    total_checks = len(QUERIES) + len(DIRECT_FEEDS) + 1
    success_checks = total_checks - len(errors)
    local_now = now.astimezone(TEHRAN)
    last_successful = iso(now) if not errors else previous.get("lastSuccessful")
    data = {
        "generatedAt": iso(now),
        "lastChecked": iso(now),
        "lastSuccessful": last_successful,
        "lastCheckedTehran": local_now.isoformat(),
        "sourcesMonitored": total_checks,
        "healthLabel": "پایش انجام شد" if not errors else "برخی دریافت‌ها ناموفق بود",
        "healthPercent": round(100 * success_checks / total_checks),
        "errors": errors,
        "status": status,
        "prediction": collect_prediction(),
        "history": [],
        "articles": public_articles,
    }
    with open(OUT, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    print(f"articles={len(articles)} successful_checks={success_checks}/{total_checks} errors={len(errors)}")

if __name__ == "__main__":
    main()
