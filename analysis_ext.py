#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""افزونه تحلیل بازار خودرو — V6 سبک اختصاصی دیدبان آگهی‌ماشین
- لحن رسمی، خلاق و غیرتکراری
- الهام از چارچوب رسانه‌های بزرگ (دنیای اقتصاد، تجارت‌نیوز، باما، دیوار، 1car) بدون تقلید
- سبک اختصاصی: «پنج‌نمای دیدبان» + چرخش روزانه زاویه + ۴۰ قالب جمله
"""
import re, logging, hashlib
from datetime import datetime, timedelta
try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN = None

log = logging.getLogger("analysis-ext-v6")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MashinBot/6.0"}

_dollar_cache = {"val": 0, "ts": None}

def fa(n):
    try:
        s = f"{int(n):,}".replace(",", "٬")
    except Exception:
        return str(n)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

# ---------- دلار ----------
def fetch_dollar_toman(timeout=10):
    global _dollar_cache
    try:
        ts = _dollar_cache.get("ts")
        if ts and (datetime.now() - ts) < timedelta(minutes=30) and _dollar_cache.get("val"):
            return _dollar_cache["val"]
    except Exception:
        pass
    val = 0
    try:
        import requests
        r = requests.get("https://apiv2.nobitex.ir/v3/orderbook/USDTIRT", headers=HEADERS, timeout=timeout)
        if r.status_code == 200:
            j = r.json()
            p = j.get("lastTradePrice") or j.get("last_price")
            if p:
                p = float(str(p).replace(",", ""))
                toman = int(p // 10) if p > 200000 else int(p)
                if 50000 < toman < 500000:
                    val = toman
    except Exception as e:
        log.warning(f"dollar nobitex fail: {e}")
    if not val:
        try:
            import requests
            r = requests.get("https://api.tetherland.com/currencies", headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                s = str(r.json())
                m = re.findall(r'"price"\s*:\s*"?(\d[\d\.]*)', s)
                for cand in m:
                    try:
                        p = float(cand)
                        if 50000 < p < 5000000:
                            val = int(p // 10) if p > 500000 else int(p)
                            break
                    except Exception:
                        continue
        except Exception as e:
            log.warning(f"dollar tetherland fail: {e}")
    if val:
        _dollar_cache = {"val": val, "ts": datetime.now()}
    return val or _dollar_cache.get("val", 0)

# ---------- اخبار ----------
def fetch_car_news(limit=3, timeout=15):
    out = []
    feeds = [
        "https://www.isna.ir/rss",
        "https://www.tasnimnews.com/fa/rss/feed/0/7/0/اقتصادی",
        "https://www.mehrnews.com/rss",
    ]
    try:
        import feedparser
        for url in feeds:
            try:
                f = feedparser.parse(url)
                for e in (f.entries or [])[:15]:
                    t = getattr(e, "title", "") or ""
                    l = getattr(e, "link", "") or ""
                    if not t:
                        continue
                    if re.search(r"خودرو|ماشین|ایران.?خودرو|سایپا|قیمت|دلار|بنزین|واردات|ثبت.?نام|قرعه|بازار|مونتاژ|تعرفه", t):
                        if all(t != x[0] for x in out):
                            out.append((t.strip(), l.strip()))
                    if len(out) >= limit:
                        break
            except Exception as e:
                log.warning(f"rss {url}: {e}")
                continue
            if len(out) >= limit:
                break
        if not out:
            try:
                import feedparser
                f = feedparser.parse(feeds[0])
                for e in (f.entries or [])[:limit]:
                    out.append((getattr(e, "title", "").strip(), getattr(e, "link", "").strip()))
            except Exception:
                pass
    except Exception as e:
        log.warning(f"news fail: {e}")
    return out[:limit]

# ---------- snapshot ----------
def market_snapshot(get_all_prices_fn):
    try:
        items = get_all_prices_fn() or []
    except Exception:
        return {}
    with_factory = [x for x in items if (x.get("factory") or 0) > 0 and (x.get("market") or 0) > 0]
    gaps = []
    for x in with_factory:
        try:
            f = int(x["factory"]); m = int(x["market"])
            pct = round((m - f) / f * 100) if f else 0
            gaps.append((pct, x))
        except Exception:
            continue
    gaps.sort(key=lambda z: z[0])
    cheapest_gap = gaps[:5] if gaps else []
    bubble = sorted(gaps, key=lambda z: -z[0])[:5] if gaps else []
    avg_gap = round(sum(p for p, _ in gaps) / len(gaps)) if gaps else 0
    popular_keys = ["شاهین", "دنا", "تارا", "207", "کوییک", "ساینا", "سورن", "رانا", "پارس", "تیگو", "لاماری", "فیدلیتی", "دیگنیتی", "هایما", "چانگان"]
    popular = []
    for pk in popular_keys:
        for pct, x in gaps:
            if pk in (x.get("model") or "") or pk in (x.get("key") or ""):
                popular.append((pct, x))
                break
    popular.sort(key=lambda z: z[0])
    # خارجی‌ها (مدل میلادی یا برند خارجی)
    foreign_keys = ["تویوتا", "کیا", "هیوندای", "بنز", "بی ام", "آئودی", "لکسوس", "نیسان", "هوندا", "مزدا"]
    foreign = []
    for it in items:
        nm = it.get("model", "") or ""
        if any(k in nm for k in foreign_keys) and (it.get("market") or 0) > 0:
            foreign.append(it)
    foreign = sorted(foreign, key=lambda z: z.get("market", 0))[:5]
    return {"count": len(items), "with_factory": len(with_factory), "avg_gap": avg_gap,
            "cheapest_gap": cheapest_gap, "bubble": bubble, "popular_sorted": popular, "foreign": foreign}

def comparison_block(get_all_prices_fn, max_lines=4):
    snap = market_snapshot(get_all_prices_fn)
    if not snap or not snap.get("with_factory"):
        return "⚖️ مقایسه: کارخانه و بازار به‌تفکیک درج شد؛ اختلاف، حباب روی کارخانه است."
    lines = ["— — —", "⚖️ مقایسه سریع (کارخانه ➖ بازار):"]
    if snap.get("cheapest_gap"):
        pct, x = snap["cheapest_gap"][0]
        lines.append(f"✅ کمترین اختلاف: {x.get('model','')} — تنها {fa(pct)}٪ بالاتر از کارخانه")
    if snap.get("bubble"):
        pct, x = snap["bubble"][0]
        if pct > 5:
            lines.append(f"⚠️ بیشترین اختلاف: {x.get('model','')} — {fa(pct)}٪ بالاتر از کارخانه")
    if snap.get("avg_gap") is not None:
        lines.append(f"📊 میانگین اختلاف بازار از کارخانه: حدود {fa(snap['avg_gap'])}٪")
    return "\n".join(lines[:max_lines+2])

# ---------- تاریخ و بذر روزانه ----------
def _date_fa():
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN) if TEHRAN else jdatetime.datetime.now()
        months = ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند']
        return f"{jd.day} {months[jd.month-1]}"
    except Exception:
        try:
            return datetime.now().strftime("%Y-%m-%d")
        except Exception:
            return ""

def _weekday_fa():
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN) if TEHRAN else jdatetime.datetime.now()
        days = ["شنبه","یکشنبه","دوشنبه","سه‌شنبه","چهارشنبه","پنجشنبه","جمعه"]
        return days[jd.weekday()]
    except Exception:
        return ""

def _today_seed():
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN) if TEHRAN else jdatetime.datetime.now()
        base = jd.year * 372 + jd.month * 31 + jd.day
        # شنبه‌ها زاویه متفاوت
        return base + jd.weekday() * 7
    except Exception:
        return datetime.now().toordinal()

def _pick(lst, seed, offset=0):
    return lst[(seed + offset) % len(lst)]

# ---------- سازنده ۵ خط رسمی و متنوع ----------
def build_analysis_text(slot, get_all_prices_fn, dollar_override=None, news_override=None, seed_override=None):
    is_morning = (slot == "morning")
    seed = seed_override if seed_override is not None else _today_seed()
    dollar = dollar_override if dollar_override is not None else fetch_dollar_toman()
    try:
        dollar = int(dollar or 0)
    except Exception:
        dollar = 0
    snap = market_snapshot(get_all_prices_fn)
    news = news_override if news_override is not None else fetch_car_news(3)
    date_s = _date_fa()
    weekday = _weekday_fa()
    avg = snap.get("avg_gap", 0) if snap else 0

    cheap = snap.get("cheapest_gap", []) if snap else []
    bub = snap.get("bubble", []) if snap else []
    pop = snap.get("popular_sorted", []) if snap else []
    fr = snap.get("foreign", []) if snap else []

    # مدل‌های چرخشی روز (هر روز ۲ مدل متفاوت)
    c1 = cheap[seed % len(cheap)] if cheap else (None, None)
    c2 = cheap[(seed+2) % len(cheap)] if len(cheap) > 2 else c1
    b1 = bub[seed % len(bub)] if bub else (None, None)
    p1 = pop[seed % len(pop)] if pop else (None, None)
    p2 = pop[(seed+3) % len(pop)] if len(pop) > 3 else p1
    f1 = fr[seed % len(fr)] if fr else None

    def _mn(x):
        try: return x.get("model","") if isinstance(x, dict) else (x[1].get("model","") if x and x[1] else "")
        except Exception: return ""
    def _mm(x):
        try: return int((x.get("market") or 0) if isinstance(x, dict) else (x[1].get("market") or 0))
        except Exception: return 0
    def _mp(x):
        try: return int(x[0]) if isinstance(x, tuple) else 0
        except Exception: return 0

    # رژیم بازار
    if avg >= 60: regime = "ملتهب"
    elif avg >= 30: regime = "داغ"
    elif avg >= 15: regime = "متعادل"
    elif avg > 0: regime = "آرام"
    else: regime = "باثبات"

    head = f"☕ صبحانه تحلیلی بازار خودرو | {weekday} {date_s}" if is_morning else f"🌙 تحلیل شبانه بازار خودرو | {weekday} {date_s}"
    sub = _pick([
        "نگاه اختصاصی دیدبان آگهی‌ماشین؛ داده‌محور و بدون هیجان",
        "روایت اختصاصی ما از بازار؛ بر مبنای داده‌های رسمی",
        "پنج‌نمای امروز دیدبان؛ تصویری شفاف از نبض بازار",
        "تحلیل اختصاصی کانال؛ فراتر از اعلام قیمت روزانه",
        "دیدبان بازار؛ جایی که عددها تحلیل می‌شوند",
        "خلاصه تحلیلی امروز؛ ویژه خریداران و فروشندگان",
    ], seed, 1 if is_morning else 11)

    # --- خط ۱: ارز (۶ قالب رسمی) ---
    if dollar:
        d = fa(dollar)
        t1 = [
            f"۱️⃣ شاخص ارزی: دلار آزاد در محدوده {d} تومان قرار دارد؛ پایداری در این سطح، انتظارات قیمتی فروشندگان را تثبیت کرده است.",
            f"۱️⃣ دماسنج ارزی: نرخ دلار حدود {d} تومان است؛ تجربه بازار نشان می‌دهد هر نوسان ارزی، با فاصله‌ای کوتاه در قیمت خودرو منعکس می‌شود.",
            f"۱️⃣ پس‌زمینه ارزی: دلار در کانال {d} تومان نوسان می‌کند؛ در چنین شرایطی، فروشندگان احتیاط می‌کنند و خریداران به‌دنبال فرصت چانه‌زنی هستند.",
            f"۱️⃣ نماگر دلار: حدود {d} تومان؛ افزایش ماندگاری دلار در سطوح بالا، کف قیمتی بازار خودرو را بالا نگه داشته است.",
            f"۱️⃣ چارچوب کلان: دلار {d} تومانی، مهم‌ترین متغیر امروز بازار است؛ ثبات آن شرط لازم برای آرامش قیمت‌هاست.",
            f"۱️⃣ از منظر ارزی: بازار امروز با دلار {d} تومانی تنظیم شده است؛ تصمیم خرید در این فضا نیازمند دقت در اختلاف کارخانه و بازار است.",
        ]
        l1 = _pick(t1, seed, 2 if is_morning else 5)
    else:
        l1 = _pick([
            "۱️⃣ شاخص ارزی: داده لحظه‌ای دلار امروز در دسترس نیست؛ در شرایط ابهام ارزی، توصیه می‌شود از خرید هیجانی پرهیز گردد.",
            "۱️⃣ پس‌زمینه ارزی: بازار ارز امروز شفاف نیست؛ همین ابهام، احتیاط هر دو سمت معامله را افزایش داده است.",
        ], seed, 0)

    # --- خط ۲: نبض بازار (بر اساس رژیم + تنوع) ---
    t2_map = {
        "ملتهب": [
            f"۲️⃣ نبض بازار: میانگین اختلاف بازار از کارخانه حدود {fa(avg)}٪ است؛ بازار در وضعیت ملتهب قرار دارد و ریسک خرید در سقف بالاست.",
            f"۲️⃣ ارزیابی کلی: شکاف {fa(avg)} درصدی بازار از کارخانه، نشانه هیجان تقاضاست؛ در چنین دوره‌هایی، نقدینگی مزیت اصلی خریدار است.",
        ],
        "داغ": [
            f"۲️⃣ نبض بازار: اختلاف میانگین حدود {fa(avg)}٪ گزارش می‌شود؛ بازار داغ اما قابل تحلیل است و انتخاب مدل کم‌حباب، اهمیت دوچندان دارد.",
            f"۲️⃣ تصویر بازار: با شکاف {fa(avg)} درصدی، بازار در فاز رونق قرار دارد؛ فروشندگان دست بالا را دارند ولی مدل‌های منصفانه همچنان یافت می‌شود.",
        ],
        "متعادل": [
            f"۲️⃣ نبض بازار: میانگین اختلاف حدود {fa(avg)}٪ است؛ بازار در وضعیت متعادل قرار دارد و فضای گفت‌وگو برای قیمت منصفانه فراهم است.",
            f"۲️⃣ ارزیابی کلی: شکاف {fa(avg)} درصدی، تعادل نسبی عرضه و تقاضا را نشان می‌دهد؛ زمان مناسبی برای مقایسه دقیق گزینه‌هاست.",
        ],
        "آرام": [
            f"۲️⃣ نبض بازار: میانگین اختلاف تنها حدود {fa(avg)}٪ است؛ بازار آرام است و شرایط برای خرید کم‌ریسک مهیاست.",
            f"۲️⃣ تصویر بازار: شکاف محدود {fa(avg)} درصدی، از فروکش هیجان حکایت دارد؛ خریداران با حوصله می‌توانند انتخاب بهینه داشته باشند.",
        ],
        "باثبات": [
            "۲️⃣ نبض بازار: داده کافی برای ارزیابی میانگین در دسترس نیست؛ قیمت‌های صفر امروز، مبنای اصلی داوری است.",
        ],
    }
    l2 = _pick(t2_map.get(regime, t2_map["باثبات"]), seed, 3 if is_morning else 7)

    # --- خط ۳: شکاف کارخانه و بازار (چرخشی) ---
    if c1[1] and b1[1]:
        t3 = [
            f"۳️⃣ شکاف کارخانه و بازار: {_mn(c1)} با تنها {fa(_mp(c1))}٪ اختلاف، منصفانه‌ترین گزینه امروز است؛ در مقابل، {_mn(b1)} با {fa(_mp(b1))}٪ اختلاف، نیازمند احتیاط و چانه‌زنی جدی است.",
            f"۳️⃣ ترازوی کارخانه و بازار: {_mn(c1)} در کف اختلاف ({fa(_mp(c1))}٪) قرار دارد و {_mn(c2)} نیز وضعیت مشابهی دارد؛ اما {_mn(b1)} با حباب {fa(_mp(b1))} درصدی، در صدر پرریسک‌هاست.",
            f"۳️⃣ روایت عددها: کف بازار در اختیار {_mn(c1)} است ({fa(_mp(c1))}٪ بالاتر از کارخانه) و سقف حباب در اختیار {_mn(b1)}؛ مبنای داوری، همواره قیمت صفر امروز است.",
            f"۳️⃣ از کارخانه تا بازار: فاصله {_mn(c1)} تا کارخانه اندک است و الگوی منصفانه محسوب می‌شود؛ در حالی که {_mn(b1)} فاصله‌ای معنادار گرفته و خرید آن در شرایط کنونی توصیه نمی‌شود.",
        ]
        l3 = _pick(t3, seed, 4 if is_morning else 8)
    elif c1[1]:
        l3 = f"۳️⃣ شکاف کارخانه و بازار: {_mn(c1)} با {fa(_mp(c1))}٪ اختلاف، کم‌حباب‌ترین مدل امروز است و می‌تواند مبنای مقایسه سایر گزینه‌ها قرار گیرد."
    else:
        l3 = "۳️⃣ شکاف کارخانه و بازار: مبنای ارزیابی، قیمت صفر امروز است؛ هر آگهی صفر که به نرخ بازار نزدیک باشد، منصفانه ارزیابی می‌شود."

    # --- خط ۴: ارزش خرید (۶ زاویه چرخشی = خلاقیت) ---
    angles = ["نقدشوندگی", "کم‌حباب", "مونتاژی", "کارکرده", "خارجی", "اقتصادی"]
    angle = angles[seed % len(angles)]
    bm, bpct, bmk = (_mn(p1), _mp(p1), _mm(p1)) if p1[1] else ("", 0, 0)
    sm, spct, smk = (_mn(p2), _mp(p2), _mm(p2)) if p2[1] else (bm, bpct, bmk)
    if f1:
        fm, fmk = f1.get("model",""), int(f1.get("market") or 0)
    else:
        fm, fmk = "", 0
    if bm and bmk:
        if angle == "نقدشوندگی":
            l4 = f"۴️⃣ ارزش خرید از منظر نقدشوندگی: {bm} حدود {fa(bmk)}؛ اختلاف محدود {fa(bpct)}٪ و تقاضای پایدار، فروش مجدد آن را تسهیل می‌کند."
        elif angle == "کم‌حباب":
            l4 = f"۴️⃣ ارزش خرید از منظر حباب: {bm} با {fa(bpct)}٪ اختلاف و {sm} با {fa(spct)}٪ اختلاف، کم‌ریسک‌ترین گزینه‌های امروز هستند."
        elif angle == "مونتاژی":
            l4 = f"۴️⃣ ارزش خرید در مونتاژی‌ها: {bm} حدود {fa(bmk)}، تعادل مناسبی میان امکانات و حباب دارد؛ برای خریداران به‌دنبال گزینه مجهزتر، ارجح است."
        elif angle == "کارکرده":
            l4 = f"۴️⃣ توصیه به خریداران کارکرده: به‌جای مدل پرحباب صفر، کارکرده تمیز {bm} با افت سالانه استاندارد، ارزش خرید بالاتری دارد؛ مبنا را قیمت منصفانه ربات قرار دهید."
        elif angle == "خارجی":
            if fm:
                l4 = f"۴️⃣ نماگر خارجی‌ها: {fm} حدود {fa(fmk)}؛ بازار وارداتی‌ها بیشتر از دلار اثر می‌پذیرد و در شرایط کنونی، بیشتر مناسب نگهداری بلندمدت است تا نوسان‌گیری."
            else:
                l4 = f"۴️⃣ نماگر خارجی‌ها: در شرایط کنونی، خارجی‌ها نوسان‌پذیری بالاتری دارند؛ اولویت با مدل‌هایی است که شکاف قیمتی محدودتری دارند."
        else:
            l4 = f"۴️⃣ گزینه اقتصادی خانواده: {bm} حدود {fa(bmk)} و {sm} حدود {fa(smk)}؛ هزینه نگهداری پایین و بازار دست‌دوم فعال، مزیت اصلی آن‌هاست."
    else:
        l4 = "۴️⃣ ارزش خرید: در شرایط کنونی، اولویت با مدل‌های کم‌حباب، کم‌کارکرد و دارای بازار دست‌دوم فعال است."

    # --- خط ۵: چشم‌انداز (صبح متفاوت از شب + تنوع + خبر رسمی) ---
    news_txt = ""
    if news:
        try:
            t0 = (news[0][0] or "").strip()
            if t0:
                if len(t0) > 75: t0 = t0[:75] + "…"
                news_txt = f" خبر منتخب رسانه‌های رسمی: «{t0}»."
        except Exception:
            news_txt = ""
    if is_morning:
        t5 = [
            f"۵️⃣ چشم‌انداز امروز: در صورت ثبات دلار، فضای چانه‌زنی برای خریدار حفظ می‌شود؛ در غیر این صورت، فروشندگان قیمت‌ها را تثبیت می‌کنند.{news_txt}",
            f"۵️⃣ پیش‌بینی دیدبان: نوسان شدید امروز دور از انتظار است؛ راهبرد بهینه، تمرکز بر مدل‌های کم‌اختلاف و پرهیز از خرید در سقف حباب است.{news_txt}",
            f"۵️⃣ نقشه راه امروز: خریداران عجله نکنند و فروشندگان واقع‌بین باشند؛ معامله منصفانه، در میانه کارخانه و بازار امروز شکل می‌گیرد.{news_txt}",
            f"۵️⃣ نقد دیدبان: بازار بیش از آن‌که کمبود خودرو داشته باشد، عدم تقارن اطلاعاتی دارد؛ هر کس عدد صفر امروز را بداند، در مذاکره دست بالا را دارد.{news_txt}",
            f"۵️⃣ افق کوتاه‌مدت: تداوم آرامش ارزی به نفع خریدار است و جهش ارزی به نفع فروشنده؛ رصد ساعت ۱۱ امروز، تصویر دقیق‌تری ارائه می‌دهد.{news_txt}",
        ]
        l5 = _pick(t5, seed, 6)
    else:
        t5 = [
            f"۵️⃣ جمع‌بندی امشب: هیجان امروز فروکش کرده است؛ تصمیم خرید به فردا و قیمت ساعت ۱۱ موکول شود.{news_txt}",
            f"۵️⃣ توصیه شبانه دیدبان: امشب زمان مقایسه است نه معامله؛ فهرست /price را مرور کنید و مدل‌های کم‌حباب را نشانه‌گذاری کنید.{news_txt}",
            f"۵️⃣ نگاه فردا: اگر دلار پایدار بماند، فردا فرصت چانه‌زنی فراهم است؛ در غیر این صورت، صبر راهبرد بهینه خواهد بود.{news_txt}",
            f"۵️⃣ نقد پایانی: گران‌خریدن در سقف حباب، بیش از آن‌که سرمایه‌گذاری باشد، هزینه فرصت است؛ انتخاب درست امشب، سود فرداست.{news_txt}",
            f"۵️⃣ پیام دیدبان: بازار خودرو به تحلیل نیاز دارد نه شایعه؛ فردا ساعت ۱۱، داده تازه مبنای تصمیم خواهد بود.{news_txt}",
        ]
        l5 = _pick(t5, seed, 9)

    footer = "📌 منابع: داده‌های رسمی 1car.ir و آلانچند، اعلامیه‌های ایران‌خودرو و سایپا | تحلیل اختصاصی دیدبان آگهی‌ماشین | اعداد به میلیون تومان"
    style = f"✦ سبک پنج‌نمای دیدبان | زاویه امروز: {angle} | رژیم بازار: {regime}"
    return "\n".join([head, sub, "", l1, l2, l3, l4, l5, "", style, footer])
