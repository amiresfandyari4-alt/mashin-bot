#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V12: روزی ۵ خبر خودرویی (فقط خودرو/اقتصاد خودرو) از سایت‌های معتبر"""
import re, logging, json
from pathlib import Path
from datetime import datetime
try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN = None

log = logging.getLogger("carnews-v12")
BASE = Path(__file__).parent
SEEN_FILE = BASE / "carnews_seen.json"

FEEDS = [
    ("خبرخودرو-قیمت", "https://khabarkhodro.com/fa/rss/13"),
    ("خبرخودرو-صنعت", "https://khabarkhodro.com/fa/rss/7"),
    ("ایسنا", "https://www.isna.ir/rss"),
    ("مهر", "https://www.mehrnews.com/rss"),
    ("تسنیم-اقتصادی", "https://www.tasnimnews.com/fa/rss/feed/0/7/0/اقتصادی"),
    ("پدال", "https://www.pedal.ir/feed/"),
]

CAR_KEYS = ["خودرو", "ماشین", "سایپا", "ایران‌خودرو", "ایران خودرو", "قیمت خودرو",
    "بازار خودرو", "واردات خودرو", "مونتاژ", "کرمان‌موتور", "مدیران‌خودرو",
    "دیگنیتی", "فیدلیتی", "شاهین", "دنا", "تارا", "تیگو", "لاماری", "فونیکس",
    "بنزین", "پلاک", "گذرموقت", "گذر موقت", "نمره‌گذاری", "شماره‌گذاری",
    "وزارت صمت", "شورای رقابت", "خودروساز"]

NONCAR_BAD = ["فوتبال", "والیبال", "کشتی", "سینما", "زلزله", "هواشناسی"]

def _load_seen():
    try:
        if SEEN_FILE.exists():
            return set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    return set()

def _save_seen(s):
    try:
        SEEN_FILE.write_text(json.dumps(sorted(list(s))[-300:], ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

def _is_car(title, summary=""):
    t = f"{title} {summary}"
    if any(b in t for b in NONCAR_BAD):
        # اگر همزمان کلید خودرو هم باشد قبول کن
        if not any(k in t for k in CAR_KEYS):
            return False
    return any(k in t for k in CAR_KEYS)

def fetch_car_news(limit=5, timeout=20):
    import feedparser
    out = []
    seen = _load_seen()
    for src, url in FEEDS:
        try:
            fp = feedparser.parse(url)
            for e in (fp.entries or [])[:15]:
                title = str(getattr(e, "title", "") or "").strip()
                link = str(getattr(e, "link", "") or "").strip()
                summ = str(getattr(e, "summary", "") or "")[:300]
                if not title or not link:
                    continue
                if link in seen:
                    continue
                if not _is_car(title, summ):
                    continue
                out.append({"title": title, "link": link, "source": src})
                seen.add(link)
                if len(out) >= limit + 10:
                    break
        except Exception as ex:
            log.warning(f"feed {src} fail: {ex}")
            continue
        if len(out) >= limit + 10:
            break
    _save_seen(seen)
    # فقط limit تا
    return out[:limit]

def build_news_one(item):
    ti = item.get("title", "").strip()
    li = item.get("link", "").strip()
    sr = item.get("source", "خودرو")
    txt = f"🚗 {ti}\n👈 {li}\n📰 منبع: {sr} | #خبر_خودرو"
    return txt[:900]

def build_news_batch(items, label="خبرهای خودرو امروز"):
    try:
        now_hm = datetime.now(TEHRAN).strftime("%H:%M") if TEHRAN else ""
    except Exception:
        now_hm = ""
    head = f"🚗 {label}"
    if now_hm:
        head += f" — 🕘 {now_hm}"
    head += "\n📰 فقط خودرو + اقتصاد خودرو — از خبرگزاری‌های معتبر"
    parts = [head, ""]
    for i, it in enumerate(items, 1):
        parts.append(f"{i}) {it.get('title','')}\n👈 {it.get('link','')}\n📰 {it.get('source','')}")
        parts.append("")
    parts.append("#خبر_خودرو #اقتصاد_خودرو")
    return "\n".join(parts)[:3500]
