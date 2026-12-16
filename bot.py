#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ربات خرید فروش ماشین — نسخه ۹: پوشش کامل بازار ایران (صفر + کارکرده)
- ۷۴۸ مدل: ایرانی، مونتاژی، خارجی — صفر و سال‌های مختلف
- قیمت زنده از وانکار (1car.ir)، روزی ۲ بار + /price + دکمه 💰
- ارزش خرید هوشمند: صفر مستقیم، کارکرده با افت سال + کارکرد
- ادمین: /update_prices /setprice /listprices /delprice /stats
"""
import os, json, sqlite3, logging, random, re
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
BASE = Path(__file__).parent
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@AgahiMashin")
GROUP_ID = os.getenv("GROUP_ID", "@gapmashinbazar")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
BOT_USERNAME = os.getenv("BOT_USERNAME", "")
TEHRAN = ZoneInfo("Asia/Tehran")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("mashin-bot-v13-fixed")

MODEL, YEAR, COLOR, KM, TECH, INSUR, DESC, PRICE, CITY, PHOTOS, CONTACT, CONFIRM, SEARCH = range(13)
FORBIDDEN = ["حواله", "سرمایه‌گذاری", "سرمایه گذاری", "دایرکت", "بدون سند"]
DB = "ads.db"

def db():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS ads(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, model TEXT, year TEXT,
      color TEXT, km TEXT, tech TEXT, insur TEXT DEFAULT '', descr TEXT DEFAULT '',
      price INTEGER, city TEXT, contact TEXT,
      date DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("CREATE TABLE IF NOT EXISTS reports(msg_id INTEGER PRIMARY KEY, count INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY, val INTEGER DEFAULT 0)")
    c.execute("""CREATE TABLE IF NOT EXISTS watches(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, query TEXT, max_price INTEGER,
      created DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS scores(
      user_id INTEGER PRIMARY KEY, name TEXT DEFAULT '', points INTEGER DEFAULT 0,
      invites INTEGER DEFAULT 0, guess_ok INTEGER DEFAULT 0, hunts INTEGER DEFAULT 0, duels INTEGER DEFAULT 0,
      updated DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS referrals(
      inviter INTEGER, invitee INTEGER UNIQUE, created DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS prices(
      key TEXT PRIMARY KEY, model TEXT, year TEXT DEFAULT '',
      factory INTEGER DEFAULT 0, market INTEGER DEFAULT 0,
      updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    # سازگاری با دیتابیس قدیمی (بدون ستون year)
    try:
        cols = [r[1] for r in c.execute("PRAGMA table_info(prices)").fetchall()]
        if "year" not in cols:
            c.execute("ALTER TABLE prices ADD COLUMN year TEXT DEFAULT ''")
            c.commit()
    except Exception:
        pass
    # V9: بیمه + توضیح آگهی
    try:
        acols = [r[1] for r in c.execute("PRAGMA table_info(ads)").fetchall()]
        if "insur" not in acols:
            c.execute("ALTER TABLE ads ADD COLUMN insur TEXT DEFAULT ''")
            c.commit()
    except Exception:
        pass
    try:
        acols = [r[1] for r in c.execute("PRAGMA table_info(ads)").fetchall()]
        if "descr" not in acols:
            c.execute("ALTER TABLE ads ADD COLUMN descr TEXT DEFAULT ''")
            c.commit()
    except Exception:
        pass
    # V9: قیمت پلاک منطقه / گذرموقت شمال
    try:
        c.execute("""CREATE TABLE IF NOT EXISTS region_prices(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, kind TEXT DEFAULT '',
          province TEXT DEFAULT '', factory INTEGER DEFAULT 0, market INTEGER DEFAULT 0,
          updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        c.commit()
    except Exception:
        pass
    return c

def bump(key):
    try:
        c = db(); c.execute("INSERT OR IGNORE INTO stats(key,val) VALUES(?,0)", (key,))
        c.execute("UPDATE stats SET val=val+1 WHERE key=?", (key,)); c.commit(); c.close()
    except Exception:
        pass

POLLS_FILE = BASE / "polls.json"
def get_stat(key: str) -> int:
    try:
        con = db()
        r = con.execute("SELECT val FROM stats WHERE key=?", (key,)).fetchone()
        con.close()
        return int(r[0]) if r else 0
    except Exception:
        return 0
def get_ads_today() -> int:
    try:
        con = db()
        r = con.execute("SELECT COUNT(*) FROM ads WHERE date(date)=date(CURRENT_DATE)").fetchone()
        con.close()
        return int(r[0]) if r else 0
    except Exception:
        return 0
def ensure_score(user_id: int, name: str = ""):
    try:
        con = db()
        con.execute("INSERT OR IGNORE INTO scores(user_id,name,points) VALUES(?,?,0)", (int(user_id), (name or "")[:40]))
        if name:
            con.execute("UPDATE scores SET name=? WHERE user_id=?", ((name or "")[:40], int(user_id)))
        con.commit(); con.close()
    except Exception:
        pass
def add_points(user_id: int, pts: int, name: str = "", field: str = ""):
    try:
        ensure_score(user_id, name)
        con = db()
        if field in ("invites","guess_ok","hunts","duels"):
            con.execute("UPDATE scores SET points=points+?, updated=CURRENT_TIMESTAMP WHERE user_id=?", (int(pts), int(user_id)))
            con.execute("UPDATE scores SET " + field + "=COALESCE(" + field + ",0)+1 WHERE user_id=?", (int(user_id),))
        else:
            con.execute("UPDATE scores SET points=points+?, updated=CURRENT_TIMESTAMP WHERE user_id=?", (int(pts), int(user_id)))
        con.commit(); con.close()
    except Exception as e:
        log.warning("add_points failed")
def get_league_top(limit: int = 10):
    try:
        con = db()
        rows = con.execute("SELECT user_id,name,points,invites,guess_ok,hunts FROM scores ORDER BY points DESC LIMIT ?", (int(limit),)).fetchall()
        con.close()
        return rows
    except Exception:
        return []
def get_invites_count(user_id: int) -> int:
    try:
        con = db()
        r = con.execute("SELECT COUNT(*) FROM referrals WHERE inviter=?", (int(user_id),)).fetchone()
        con.close()
        return int(r[0]) if r else 0
    except Exception:
        return 0
def get_user_ads_count(user_id: int) -> int:
    try:
        con = db()
        r = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=?", (int(user_id),)).fetchone()
        con.close()
        return int(r[0]) if r else 0
    except Exception:
        return 0
def is_trusted(user_id: int) -> bool:
    return get_user_ads_count(user_id) >= 3
def get_invite_link(user_id: int) -> str:
    uname = (BOT_USERNAME or "").strip().lstrip("@")
    if not uname:
        return ""
    return "https://t.me/" + uname + "?start=r" + str(int(user_id))
def load_polls():
    try:
        if POLLS_FILE.exists():
            import json as _j
            return _j.loads(POLLS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}
def save_polls(d):
    try:
        import json as _j
        POLLS_FILE.write_text(_j.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
def check_watches_for_ad(model: str, year: str, price: int):
    try:
        con = db()
        rows = con.execute("SELECT user_id, query, max_price FROM watches").fetchall()
        con.close()
    except Exception:
        return []
    out = []
    nm = norm(str(model) + " " + str(year))
    for uid, q, mp in rows:
        try:
            if int(price) <= int(mp) and norm(q or "") and norm(q or "") in nm:
                out.append(int(uid))
        except Exception:
            continue
    return out
def group_join_url():
    try:
        if HAS_GX and GX:
            u = GX.group_url(GROUP_ID or "")
            if u:
                return u
        g = (GROUP_ID or "").strip()
        if g.startswith("@"):
            return "https://t.me/" + g[1:]
        return g
    except Exception:
        return ""
def price_band(p: int) -> str:
    try:
        p = int(p)
    except:
        return "نامشخص"
    if p < 3000:
        return "زیر۳میلیارد"
    if p < 5000:
        return "۳تا۵میلیارد"
    if p < 8000:
        return "۵تا۸میلیارد"
    return "بالای۸میلیارد"

def fa(n):
    try:
        s = f"{int(n):,}".replace(",", "٬")
    except:
        return str(n)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

# ---------- V10: قیمت کامل (عدد + حروف) ----------
# ورودی فروشنده: 3100 یعنی 3100 میلیون = 3میلیاردو100میلیون
# خروجی آگهی: ۳/۱۰۰/۰۰۰/۰۰۰ تومان (سه میلیارد و صد میلیون تومان)
_ONES = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه"]
_TEENS = ["ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUNDS = ["", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"]

def _under_1000_fa(n: int) -> str:
    n = int(n or 0)
    if n <= 0:
        return ""
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n - 10]
    if n < 100:
        d, r = divmod(n, 10)
        return _TENS[d] + ((" و " + _ONES[r]) if r else "")
    d, r = divmod(n, 100)
    h = _HUNDS[d]
    if r == 0:
        return h
    return h + " و " + _under_1000_fa(r)

def num_to_fa_words(n: int) -> str:
    try:
        n = int(n or 0)
    except Exception:
        return str(n)
    if n <= 0:
        return "صفر"
    if n < 1000:
        return _under_1000_fa(n)
    if n < 1000000:
        th, r = divmod(n, 1000)
        s = _under_1000_fa(th) + " هزار"
        if r:
            s += " و " + _under_1000_fa(r)
        return s
    # بزرگ‌تر (احتیاط)
    mil, r = divmod(n, 1000000)
    s = _under_1000_fa(mil) + " میلیون"
    if r:
        s += " و " + num_to_fa_words(r)
    return s

def norm_price_mln(p) -> int:
    """هر قیمتی را به میلیون تومان نرمال کن (سازگار با دیتای قدیمی تومانی)."""
    try:
        v = int(str(p).replace("٬", "").replace(",", "").strip())
    except Exception:
        return 0
    if v > 50000:
        # احتمالا تومان وارد شده (مثلا 175000000) -> تبدیل به میلیون
        return v // 1000000
    return v

def price_words(mln) -> str:
    ml = norm_price_mln(mln)
    if ml <= 0:
        return "نامشخص"
    if ml >= 1000:
        b, r = divmod(ml, 1000)
        bw = num_to_fa_words(b)
        if r == 0:
            return f"{bw} میلیارد تومان"
        rw = num_to_fa_words(r)
        return f"{bw} میلیارد و {rw} میلیون تومان"
    return f"{num_to_fa_words(ml)} میلیون تومان"

def format_toman_slash(mln) -> str:
    ml = norm_price_mln(mln)
    try:
        toman = int(ml) * 1000000
    except Exception:
        return str(mln)
    s = f"{toman:,}".replace(",", "/")
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

def format_price_full(mln) -> str:
    ml = norm_price_mln(mln)
    if ml <= 0:
        return "نامشخص"
    slash = format_toman_slash(ml)
    words = price_words(ml)
    return f"{slash} تومان ({words})"

def parse_price_mln(s) -> int:
    """ورودی فروشنده -> میلیون تومان.
    3100 -> 3100 | 2750 -> 2750 | 1603 -> 1603
    2/750/000/000 -> 2750 | 175,000,000 -> 175
    3 میلیارد -> 3000 | 3 میلیارد و 100 میلیون -> 3100 | 3.5 میلیارد -> 3500
    """
    if s is None:
        return 0
    raw = str(s).strip()
    if not raw:
        return 0
    en = raw.translate(_DIG)
    low = en.lower()
    has_miliard = ("میلیارد" in raw) or ("ميليارد" in raw) or ("miliard" in low) or ("milliard" in low)
    has_milion = ("میلیون" in raw) or ("مليون" in raw) or ("million" in low) or ("میلیون" in en)
    if has_miliard:
        import re as _re2
        toks = _re2.findall(r"\d+(?:[\./]\d+)?", en)
        if not toks:
            return 0
        def _to_float(x: str) -> float:
            x = x.replace("/", ".")
            try:
                return float(x)
            except Exception:
                return 0
        if has_milion and len(toks) >= 2:
            b = _to_float(toks[0])
            # آخرین عدد = میلیون
            try:
                m = int(float(toks[1].replace("/", ".")))
            except Exception:
                m = 0
            return int(round(b * 1000 + m))
        # فقط میلیارد (شاید اعشاری مثل 3.5)
        b = _to_float(toks[0])
        if b <= 0:
            return 0
        return int(round(b * 1000))
    # حالت عادی عددی
    import re as _re3
    digits = "".join(_re3.findall(r"\d+", en))
    if not digits:
        return 0
    # حذف صفرهای leading
    try:
        if len(digits) >= 7:
            v = int(digits) // 1000000
            return v
        v = int(digits)
        # اگر خیلی بزرگ بود (مثلا 2750000) و 6 رقمی، احتمالا تومان است
        if v > 50000:
            return v // 1000000
        return v
    except Exception:
        return 0


_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
def norm(s: str) -> str:
    s = str(s).translate(_DIG)
    s = s.replace("ي", "ی").replace("ك", "ک").replace("‌", " ").replace("\u200c", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s.lower()

def tokens(s: str):
    return [t for t in norm(s).split(" ") if t]

def to_en_year(y: str) -> str:
    y = str(y or "").strip().translate(_DIG)
    y = re.sub(r"\D", "", y)
    return y

# ---------- قیمت: دیتابیس ----------
def migrate_from_json():
    try:
        c = db()
        n = c.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
        if n > 0:
            c.close()
            return
        p = BASE / "prices.json"
        if not p.exists():
            c.close()
            return
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data.get("items", [])
        for it in items:
            try:
                c.execute("INSERT OR IGNORE INTO prices(key,model,year,factory,market) VALUES(?,?,?,?,?)",
                    (it.get("key", ""), it.get("model", ""), str(it.get("year", "") or ""),
                     int(it.get("factory") or 0), int(it.get("market") or 0)))
            except Exception:
                pass
        c.commit(); c.close()
        log.info(f"migrated {len(items)} prices from json")
    except Exception as e:
        log.error(f"migrate: {e}")

def get_all_prices():
    migrate_from_json()
    try:
        c = db()
        rows = c.execute("SELECT key,model,year,factory,market FROM prices ORDER BY market DESC").fetchall()
        c.close()
        return [{"key": k, "model": m, "year": str(y or ""), "factory": f or 0, "market": mk or 0}
                for k, m, y, f, mk in rows]
    except Exception:
        return []

def save_price(key, model, year, factory, market):
    # کارخانه دقیق: اگر فچ جدید کارخانه نداشت (0)، کارخانه قبلی حفظ می‌شود
    try:
        factory = int(factory or 0); market = int(market or 0)
    except Exception:
        factory = 0; market = 0
    c = db()
    c.execute("""INSERT INTO prices(key,model,year,factory,market,updated_at)
      VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)
      ON CONFLICT(key) DO UPDATE SET model=excluded.model, year=excluded.year,
      factory=CASE WHEN excluded.factory>0 THEN excluded.factory ELSE prices.factory END,
      market=CASE WHEN excluded.market>0 THEN excluded.market ELSE prices.market END,
      updated_at=CURRENT_TIMESTAMP""",
      (key, model, str(year or ""), factory, market))
    c.commit(); c.close()

def get_prices_updated_str():
    try:
        c = db()
        r = c.execute("SELECT MAX(updated_at) FROM prices").fetchone()[0]
        c.close()
        if not r:
            return ""
        try:
            import jdatetime
            dt = datetime.strptime(str(r)[:19], "%Y-%m-%d %H:%M:%S")
            jd = jdatetime.datetime.fromgregorian(datetime=dt)
            return f"{jd.year}/{jd.month:02d}/{jd.day:02d}"
        except Exception:
            return str(r)[:10]
    except Exception:
        return ""

def load_prices():
    return get_all_prices()

def is_prices_stale(hours=12):
    try:
        c = db()
        r = c.execute("SELECT MAX(updated_at) FROM prices").fetchone()[0]
        c.close()
        if not r:
            return True
        dt = datetime.strptime(str(r)[:19], "%Y-%m-%d %H:%M:%S")
        return (datetime.utcnow() - dt).total_seconds() > hours * 3600
    except Exception:
        return True

# ---------- دریافت زنده ----------
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MashinBot/8.0"}
try:
    import analysis_ext as AX
    HAS_AX = True
except Exception:
    AX = None
    HAS_AX = False
try:
    import engage_ext as EX
    HAS_EX = True
except Exception:
    EX = None
    HAS_EX = False
try:
    import growth_ext as GX
    HAS_GX = True
except Exception:
    GX = None
    HAS_GX = False
try:
    import finance_ext as FIN
    HAS_FIN = True
except Exception:
    FIN = None
    HAS_FIN = False
try:
    import carnews_ext as CN
    HAS_CN = True
except Exception:
    CN = None
    HAS_CN = False

# ---------- V12 helpers: لینک ربات ----------
def bot_link():
    try:
        u = str(BOT_USERNAME or "").strip().lstrip("@")
        if u:
            return "https://t.me/" + u
        return ""
    except Exception:
        return ""

def bot_line():
    try:
        u = str(BOT_USERNAME or "").strip()
        if not u:
            return ""
        if not u.startswith("@"):
            u = "@" + u
        return f"\n\n🤖 ثبت آگهی رایگان با ربات: {u}\n👆 روش بزن و مستقیم مدل ماشین رو بفرست"
    except Exception:
        return ""

def bot_promo_text():
    bl = bot_link()
    ch = str(CHANNEL_ID or "").strip()
    gr = str(GROUP_ID or "").strip()
    txt = "🤖 ربات آگهی‌ماشین اینجاست — گیج نشو!\n\n"
    txt += "تو همین کانال اصلی، ربات توی بیو هم هست.\n"
    if bl:
        txt += f"👉 ورود به ربات: {bl}\n"
        txt += "روی لینک بزن، وارد ربات شو، خودش ازت می‌پرسه:\n"
    else:
        txt += "وارد ربات شو، خودش ازت می‌پرسه:\n"
    txt += "۱) مدل ماشین؟ ۲) سال؟ ۳) رنگ؟ ۴) کارکرد؟ ۵) فنی؟ ۶) بیمه؟ ۷) توضیح؟ ۸) قیمت؟ ۹) شهر؟ ۱۰) ۴ عکس\n\n"
    txt += "✅ بدون نوشتن /start — فقط بازش کن و جواب بده، آگهیت خودکار میره تو کانال.\n"
    txt += "🔓 دسترسی برای همه بازه، همه می‌تونن رایگان آگهی بذارن.\n"
    if ch:
        txt += f"\n📢 کانال: {ch}\n"
    if gr:
        txt += f"💬 گروه: {gr}\n"
    txt += "\n#ربات_آگهی"
    return txt[:3500]

def _toman_nums(cell: str):
    nums = re.findall(r'[\d,]{5,}', cell or "")
    out = []
    for n in nums:
        try:
            v = int(n.replace(",", ""))
            if v > 1000000:
                out.append(v // 1000000)
        except Exception:
            pass
    return out

def fetch_from_1car():
    import requests
    r = requests.get("https://1car.ir/price", headers=HEADERS, timeout=25)
    r.raise_for_status()
    t = r.text
    rows = re.findall(r'<tr>(.*?)</tr>', t, re.S)
    out = []
    for row in rows:
        if 'price-cell' not in row:
            continue
        m = re.search(r'<a[^>]*>(.*?)</a>', row)
        if not m:
            continue
        name = re.sub(r'\s+', ' ', m.group(1).strip())
        tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if len(tds) < 4:
            continue
        year = re.sub(r'<.*?>', '', tds[1]).strip()
        year = to_en_year(year)
        mn = _toman_nums(tds[2]); fn = _toman_nums(tds[3])
        if not mn:
            continue
        market = sum(mn) // len(mn)
        factory = sum(fn) // len(fn) if fn else 0
        if market <= 0:
            continue
        out.append({"model": name, "year": year, "factory": factory, "market": market})
    return out

def fetch_from_alanchand():
    import requests
    r = requests.get("https://alanchand.com/car-price", headers=HEADERS, timeout=25)
    r.raise_for_status()
    t = r.text
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S)
    out = []
    for row in rows:
        m = re.search(r'<a[^>]*>(.*?)</a>', row)
        if not m:
            continue
        name = re.sub(r'\s+', ' ', m.group(1).strip())
        nums = _toman_nums(row)
        if not nums:
            continue
        market = sum(nums) // len(nums)
        out.append({"model": name, "year": "", "factory": 0, "market": market})
    return out

def fetch_from_iranjib():
    # V12: ایران‌جیب (iranjib.ir) — منبع سوم رسمی بازار + کارخانه
    import requests
    urls = [
        "https://www.iranjib.ir/showgroup/45/",
        "https://iranjib.ir/showgroup/45/",
    ]
    out = []
    for url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            r.raise_for_status()
            html = r.text
            # جدول‌های iranjib: نام + 2 عدد تومانی (بازار/کارخانه)
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S | re.I)
            for row in rows:
                if 'تومان' not in row and 'price' not in row.lower() and len(re.findall(r'[\d,]{7,}', row)) < 1:
                    continue
                # نام: اولین td یا متن لینک
                m = re.search(r'<a[^>]*>(.*?)</a>', row, re.S)
                if m:
                    name = re.sub(r'<.*?>', '', m.group(1))
                else:
                    tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
                    if not tds:
                        continue
                    name = re.sub(r'<.*?>', '', tds[0])
                name = re.sub(r'\s+', ' ', name.strip())
                if len(name) < 2 or len(name) > 60:
                    continue
                if any(x in name for x in ['نام خودرو', 'قیمت بازار', 'قیمت کارخانه']):
                    continue
                nums = _toman_nums(row)
                if not nums:
                    continue
                # iranjib معمولا 2 عدد دارد: بازار و کارخانه
                if len(nums) >= 2:
                    market, factory = nums[0], nums[1]
                    # کارخانه معمولا کوچکتر است
                    if factory > market:
                        market, factory = factory, market
                else:
                    market, factory = nums[0], 0
                if market <= 0:
                    continue
                out.append({"model": name, "year": "", "factory": factory, "market": market})
            if out:
                log.info(f"fetched {len(out)} rows from iranjib {url}")
                break
        except Exception as e:
            log.warning(f"iranjib {url} fail: {e}")
            continue
    return out

def refresh_prices(force=False):
    # V12: ترکیب ۳ منبع رسمی (وان‌کار + الان‌چند + ایران‌جیب)، حفظ کارخانه قبلی
    if not force and not is_prices_stale(6):
        return -1
    import statistics
    data1, data2, data3 = [], [], []
    try:
        data1 = fetch_from_1car() or []
        log.info(f"fetched {len(data1)} rows from 1car")
    except Exception as e:
        log.error(f"1car failed: {e}")
    try:
        data2 = fetch_from_alanchand() or []
        log.info(f"fetched {len(data2)} rows from alanchand")
    except Exception as e:
        log.error(f"alanchand failed: {e}")
    try:
        data3 = fetch_from_iranjib() or []
        log.info(f"fetched {len(data3)} rows from iranjib")
    except Exception as e:
        log.error(f"iranjib failed: {e}")
    # ترکیب: اولویت با 1car (کارخانه+بازار)، تکمیل با آلانچند و ایران‌جیب
    merged = {}
    for it in data1:
        k = f"{it.get('model','')} {it.get('year','')}".strip()
        merged[k] = it
    for it in data2 + data3:
        k = f"{it.get('model','')} {it.get('year','')}".strip()
        if k not in merged:
            merged[k] = it
        else:
            if not merged[k].get("market") and it.get("market"):
                merged[k]["market"] = it["market"]
            if not merged[k].get("factory") and it.get("factory"):
                merged[k]["factory"] = it["factory"]
    data = list(merged.values())
    src_parts = []
    if data1: src_parts.append("1car")
    if data2: src_parts.append("alanchand")
    if data3: src_parts.append("iranjib")
    src = "+".join(src_parts) if src_parts else "empty"
    if not data:
        return 0
    count = 0
    # ۱) ردیف‌های سال‌دار
    for it in data:
        name = it["model"]; year = it.get("year", "")
        key = f"{name} {year}".strip() if year else name
        try:
            save_price(key, name, year, it.get("factory", 0), it.get("market", 0))
            count += 1
        except Exception as e:
            log.error(f"save {key}: {e}")
    # ۲) میانه هر مدل (همه سال‌ها) — کلید = خود مدل
    try:
        by_model = {}
        for it in data:
            by_model.setdefault(it["model"], []).append(it)
        for model, lst in by_model.items():
            ms = [x["market"] for x in lst if x["market"] > 0]
            if not ms:
                continue
            fs = [x["factory"] for x in lst if x.get("factory", 0) > 0]
            try:
                save_price(model, model, "", int(statistics.median(fs)) if fs else 0, int(statistics.median(ms)))
                count += 1
            except Exception:
                pass
    except Exception as e:
        log.error(f"model medians: {e}")
    # ۳) پایه‌های کوتاه (شاهین، دنا، تارا، خارجی‌ها...)
    try:
        SHORTS = ["شاهین", "دنا پلاس", "دنا", "تارا", "پژو 207", "207", "206", "سورن", "سمند",
            "کوییک", "ساینا", "سهند", "اطلس", "پارس", "رانا", "ری را", "هایما", "دیگنیتی",
            "فیدلیتی", "لاماری", "فونیکس", "تیگو", "آریزو", "چری", "جک", "چانگان", "ام وی ام",
            "کی ام سی", "بهمن", "فردا", "لوکانو", "اکستریم", "بنز", "بی ام و", "تویوتا", "کیا",
            "هیوندای", "نیسان", "میتسوبیشی", "هوندا", "مزدا", "لکسوس", "آئودی", "فولکس", "رنو",
            "پژو", "تیبا", "پراید", "کوییک", "ساینا", "اطلس", "سهند", "شاهین", "هاوال", "بستیون",
            "هونگچی", "زوتی", "اسکای ول", "لونا", "آریسان", "پیکاپ", "وانت", "شاسی بلند"]
        seen = set()
        for b in SHORTS:
            if b in seen:
                continue
            seen.add(b)
            cand = [x for x in data if b in x["model"]]
            if not cand:
                continue
            ms = [x["market"] for x in cand]
            fs = [x["factory"] for x in cand if x.get("factory", 0) > 0]
            try:
                save_price(b, b, "", int(statistics.median(fs)) if fs else 0, int(statistics.median(ms)))
                count += 1
            except Exception:
                pass
    except Exception as e:
        log.error(f"short medians: {e}")
    try:
        items = get_all_prices()
        (BASE / "prices.json").write_text(json.dumps(
            {"updated": datetime.now(TEHRAN).strftime("%Y-%m-%d"),
             "source": src, "note": "میلیون تومان. کارخانه+بازار صفر جدا. year خالی=میانه.", "items":
             [{"key": x["key"], "model": x["model"], "year": x["year"],
               "factory": x["factory"], "market": x["market"]} for x in items[:800]]},
            ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        log.error(f"write json: {e}")
    return count

# ---------- تطبیق مدل ----------
def find_info(model_text: str, year: str = ""):
    items = get_all_prices()
    if not items:
        return None
    ad_toks = set(tokens(model_text))
    if not ad_toks:
        return None
    yq = to_en_year(year)
    best = None; best_score = -1
    for it in items:
        m_toks = set(tokens(it.get("model", "")))
        if not m_toks:
            continue
        inter = m_toks & ad_toks
        if not inter:
            continue
        if not m_toks.issubset(ad_toks) and not ad_toks.issubset(m_toks):
            # تطابق جزئی ضعیف — حداقل ۲ حرف مشترک طولانی لازم است
            long_hit = [w for w in inter if len(w) > 1]
            if len(long_hit) == 0:
                continue
            if len(inter) < 1:
                continue
        extra = len(m_toks - ad_toks)
        missing = len(ad_toks - m_toks)
        score = len(inter) * 1000 - extra * 200 - missing * 150
        if m_toks == ad_toks:
            score += 800
        elif m_toks.issubset(ad_toks):
            score += 300
        elif ad_toks.issubset(m_toks):
            score += 100
        score += len(norm(it.get("model", ""))) * 0.1
        # جایزه سال دقیق
        iy = str(it.get("year", "") or "")
        if yq and iy == yq:
            score += 3000
        elif yq and iy == "" and len(m_toks) <= 2:
            # پایه کوتاه برای سرچ کلی خوبه ولی وقتی سال داریم، سال‌دار بهتره
            score -= 200
        if score > best_score:
            best_score = score; best = it
    if best is None:
        mt = norm(model_text)
        for it in items:
            key = norm((it.get("model") or "").strip())
            if key and key in mt:
                if best is None or len(key) > len(norm(best.get("model", ""))):
                    best = it
    return best

def _year_diff(ad_year: str) -> int:
    y = to_en_year(ad_year)
    if not y or not y.isdigit():
        return 0
    try:
        yi = int(y)
    except Exception:
        return 0
    if 1300 <= yi <= 1420:
        return max(0, 1405 - yi)
    if 1990 <= yi <= 2030:
        return max(0, 2026 - yi)
    if 70 <= yi <= 99:  # مثلا ۹۸ یعنی ۱۳۹۸
        return max(0, 1405 - (1300 + yi))
    if 0 <= yi <= 30:  # ۰۵ یعنی ۱۴۰۵
        full = 1400 + yi if yi <= 30 else 1300 + yi
        return max(0, 1405 - full)
    return 0

def _dep_factor(diff: int) -> float:
    if diff <= 0:
        return 1.0
    if diff == 1:
        return 0.92
    if diff == 2:
        return 0.84
    if diff == 3:
        return 0.76
    if diff == 4:
        return 0.68
    if diff == 5:
        return 0.60
    return max(0.35, 0.60 - 0.03 * (diff - 5))

def estimate_fair(model: str, year: str = "", km_1000: int = 0):
    """قیمت منصفانه کارکرده/صفر. برمی‌گرداند: (fair, ref_zero, ref_label, diff, km_factor, used_exact)"""
    try:
        km_1000 = int(km_1000 or 0)
    except Exception:
        km_1000 = 0
    yq = to_en_year(year)
    diff = _year_diff(yq)
    # مرجع صفر: بهترین مچ بدون سال
    zero = find_info(model, year="")
    if yq:
        # فقط وقتی ردیف هم‌سال را «دقیق» حساب کن که مدلش دقیقاً همان چیزی باشد که فروشنده نوشته
        # (نه تریم خاص‌تر). مثلا «دنا پلاس» نباید با «دنا پلاس EF7P» قاطی شود.
        exact = find_info(model, year=yq)
        if exact and str(exact.get("year", "")) == yq:
            if set(tokens(model)) == set(tokens(exact.get("model", ""))):
                ref = int(exact.get("market", 0) or 0)
                if ref > 0:
                    expected = diff * 20 + 5
                    excess = km_1000 - expected
                    kf = 1.0 if excess <= 0 else max(0.85, 1 - 0.015 * (excess / 10))
                    fair = int(ref * kf)
                    return fair, (int(zero.get("market", 0)) if zero else ref), (exact.get("model", "") + f" {yq}"), diff, kf, True
    # مبنای صفر
    ref_zero = int((zero.get("market", 0) if zero else 0) or 0)
    if ref_zero <= 0:
        return 0, 0, "", diff, 1.0, False
    dep = _dep_factor(diff)
    expected = diff * 20 + 5
    excess = km_1000 - expected
    if excess <= 0:
        kf = 1.0
    else:
        kf = max(0.85, 1 - 0.015 * (excess / 10))
    fair = int(ref_zero * dep * kf)
    label = (zero.get("model", "") if zero else model)
    return fair, ref_zero, label, diff, kf, False

def value_line(price_mln, model: str, year: str = "", km: int = 0) -> str:
    try:
        price_mln = int(str(price_mln).replace("٬", "").replace(",", "").strip())
    except Exception:
        return "⚖️ ارزش خرید: نامشخص"
    yq = to_en_year(year)
    try:
        km_i = int(str(km).replace("٬", "").strip() or 0)
    except Exception:
        km_i = 0
    fair, ref_zero, label, diff, kf, used_exact = estimate_fair(model, yq, km_i)
    if fair <= 0 or ref_zero <= 0:
        return "⚖️ ارزش خرید: نامشخص — مدل تو لیست قیمت امروز نیست"
    # صفر یا خیلی نو؟
    is_zero = (diff == 0 and km_i <= 15)
    base = fair if fair > 0 else ref_zero
    # verdict نسبت به قیمت منصفانه همان وضعیت (نه صفر خام)
    try:
        ratio = (price_mln - base) / base
    except Exception:
        return "⚖️ ارزش خرید: نامشخص"
    pct = round(abs(ratio) * 100)
    if ratio <= -0.03:
        verdict = f"✅ ارزش خرید عالی — {fa(pct)}٪ زیر قیمت منصفانه"
    elif abs(ratio) <= 0.03:
        verdict = f"🟢 قیمت منصفانه — حدود بازار"
    elif ratio <= 0.10:
        verdict = f"🟡 کمی بالا — {fa(pct)}٪ بالای منصفانه، چانه بزن"
    else:
        verdict = f"🔴 گرونه — {fa(pct)}٪ بالای منصفانه"
    info = find_info(model, year=yq)
    try:
        fct = int((info.get("factory", 0) if info else 0) or 0)
    except Exception:
        fct = 0
    if is_zero:
        extra = f"\n🏷️ مبنا: {label} — صفر امروز {fa(ref_zero)}"
        if fct > 0:
            extra += f"\n🏭 کارخانه {fa(fct)} | 🛒 بازار {fa(ref_zero)}"
        else:
            extra += f"\n🛒 قیمت بازار امروز: {fa(ref_zero)}"
    else:
        # کارکرده
        yr_show = yq if yq else "کارکرده"
        extra = f"\n🏷️ مبنا: {label}"
        extra += f"\n🛒 صفر امروز: {fa(ref_zero)}"
        extra += f"\n📉 منصفانه برای مدل {fa(yr_show)} با {fa(km_i)} هزارتا کارکرد: حدود {fa(base)}"
        if kf < 1.0:
            extra += f" (تعدیل کارکرد {fa(round((1-kf)*100))}٪)"
        elif km_i <= (diff * 20 + 5) and diff > 0:
            extra += " (کم‌کارکرد ✨)"
        if fct > 0 and diff == 0:
            extra += f"\n🏭 کارخانه {fa(fct)}"
    return verdict + extra

def ad_text(d):
    # V10: فقط خود آگهی — بدون گرونه/مبنا/صفر امروز/منصفانه
    tag = f"#{str(d.get('model','')).replace(' ','')}"
    badge = ""
    try:
        _uid = int(d.get("user_id", 0) or 0)
        if _uid and is_trusted(_uid):
            badge = "✅ فروشنده تأییدشده دیدبان"
        if d.get("golden"):
            badge = (badge + " " if badge else "") + "🌟 آگهی ویژه دیدبان"
    except Exception:
        badge = ""
    _ins = str(d.get('insur','') or '').strip()
    _ds = str(d.get('descr','') or '').strip()
    if len(_ds) > 140:
        _ds = _ds[:140] + "…"
    try:
        _price_full = format_price_full(d.get('price', 0))
    except Exception:
        _price_full = str(d.get('price', 0))
    try:
        _band = price_band(norm_price_mln(d.get('price', 0)))
    except Exception:
        _band = price_band(d.get('price', 0))
    t = (f"🚗 {d.get('model','')} | {d.get('year','')}\n"
         f"💰 {_price_full}\n"
         f"🛣 {fa(d.get('km',0))} هزارتا | 🎨 {d.get('color','')} | 📍 {d.get('city','')}\n"
         f"🔧 {d.get('tech','')}\n"
         f"🛡 {(_ins if _ins else 'بیمه: اعلام نشده')}\n"
         f"📝 {(_ds if _ds else 'توضیح فروشنده: —')}\n"
         f"📞 {d.get('contact','')}\n\n"
         f"{tag} #مدل{d.get('year','')} #{d.get('city','')} #{_band}")
    # V12: تک‌خط کانال + گروه + ربات — هم برای فوروارد هم برای کپی متن
    try:
        ch = str(CHANNEL_ID or "").strip()
        gr = str(GROUP_ID or "").strip()
        if ch and gr:
            t += f"\n\n📢 {ch} | 💬 {gr}"
        elif gr:
            t += f"\n\n💬 نظر درباره این خودرو در گروه:\n{gr}"
        elif ch:
            t += f"\n\n📢 {ch}"
        try:
            bl = bot_line()
            if bl:
                t += bl
        except Exception:
            pass
    except Exception:
        pass
    if badge:
        t = badge + chr(10) + t
    return t[:1300]


def group_footer_text():
    # V12: فوتر گروه + کانال + ربات (تا بیننده گیج نشود)
    try:
        base = ""
        try:
            if HAS_EX and EX:
                base = EX.group_footer(GROUP_ID)
            elif GROUP_ID:
                base = f"\n\n💬 بحث در گروه:\n{GROUP_ID}"
        except Exception:
            base = ""
        try:
            bl = bot_line()
            if bl:
                base = (base or "") + bl
        except Exception:
            pass
        return base or ""
    except Exception:
        return ""

def find_hunt_deals(limit=3, hours=48):
    """V7: شکار زیرقیمت — آگهی‌های اخیر که >=۳٪ زیر منصفانه‌اند"""
    try:
        con = db()
        rows = con.execute(
            "SELECT model,year,km,price,city,tech,contact,date,user_id FROM ads WHERE date>datetime('now', ? ) ORDER BY id DESC LIMIT 40",
            (f"-{int(hours)} hours",)).fetchall()
        con.close()
    except Exception:
        return []
    deals = []
    for m, y, k, pr, ci, te, co, dt, *rest in rows:
        uid = rest[0] if rest else 0
        try:
            pr_i = int(pr)
            km_i = int(str(k).replace("٬","").strip() or 0)
        except Exception:
            continue
        try:
            fair, ref_zero, label, diff, kf, used = estimate_fair(m, y, km_i)
        except Exception:
            continue
        if fair <= 0:
            continue
        try:
            ratio = (pr_i - fair) / fair
        except Exception:
            continue
        if ratio <= -0.03:
            deals.append({"model": m, "year": y, "km": k, "price": pr_i, "city": ci,
                          "tech": te, "contact": co, "fair": fair, "below_pct": round(-ratio*100), "date": dt, "user_id": uid})
    deals.sort(key=lambda d: -d["below_pct"])
    return deals[:limit]


# ---------- متن لیست قیمت ----------
# V6: پوشش کامل داخلی + مونتاژی + خارجی — مبنای پست ۱۱ صبح
DISPLAY_BASES = [
    "دنا پلاس توربو اتوماتیک", "دنا پلاس اتوماتیک", "دنا پلاس EF7",
    "شاهین پلاس اتوماتیک AT", "شاهین اتوماتیک CVT", "شاهین",
    "تارا اتوماتیک V4", "تارا", "پژو 207",
    "سورن", "کوییک", "ساینا", "سهند",
    "اطلس اتوماتیک", "رانا", "ری را", "هایما",
    "دیگنیتی", "فیدلیتی", "لاماری", "تیگو",
    "آریزو", "چانگان", "دنا پلاس",
    "تویوتا کرولا", "کیا", "هیوندای",
    "ام وی ام", "فونیکس", "جک",
    "بهمن", "فردا", "کی ام سی",
    "لوکانو", "اکستریم", "هاوال",
]
# ---------- V9: دسته‌بندی قیمت‌ها ----------
IKCO_KEYS = ["دنا", "تارا", "پژو", "سورن", "سمند", "پارس", "رانا", "ری را", "آریسان", "هایما"]
SAIPA_KEYS = ["شاهین", "کوییک", "ساینا", "سهند", "اطلس", "تیبا", "پراید"]
MONT_KEYS = ["ام وی ام", "mvm", "فونیکس", "تیگو", "آریزو", "چری", "جک", "jac", "چانگان",
    "لاماری", "دیگنیتی", "فیدلیتی", "بهمن", "فردا", "کی ام سی", "kmc", "لوکانو",
    "اکستریم", "هاوال", "بستیون", "هونگچی", "لونا", "اسکای", "زوتی", "مدیران",
    "کرمان", "تیگارد", "بایک", "بیجینگ", "جتا", "کاپرا", "دانگ"]
DISPLAY_IKCO = ["دنا پلاس توربو اتوماتیک", "دنا پلاس اتوماتیک", "دنا پلاس EF7",
    "تارا اتوماتیک V4", "تارا", "پژو 207", "سورن", "پارس", "رانا", "ری را", "هایما", "آریسان 2"]
DISPLAY_SAIPA = ["شاهین پلاس اتوماتیک AT", "شاهین اتوماتیک CVT", "شاهین",
    "کوییک", "ساینا", "سهند", "اطلس اتوماتیک", "اطلس دنده ای"]
DISPLAY_MONT = ["تیگو", "لاماری", "دیگنیتی", "فیدلیتی", "چانگان", "ام وی ام",
    "فونیکس", "جک", "بهمن", "فردا", "کی ام سی", "لوکانو", "اکستریم", "هاوال", "آریزو"]
DISPLAY_IMP = ["تویوتا کرولا", "کیا", "هیوندای", "بنز", "بی ام و", "لکسوس", "آئودی", "نیسان"]
REGION_FILE = BASE / "region_prices.json"
REGION_PROVS = ["مازندران", "گلستان", "گیلان"]
REGION_KINDS = ["صفر پلاک منطقه", "صفر گذرموقت", "کارکرده پلاک منطقه", "کارکرده گذرموقت"]
def norm_kind(k: str) -> str:
    k = str(k or "").strip().replace("گذر موقت", "گذرموقت").replace("  ", " ")
    return k
def ensure_region_seed():
    try:
        con = db()
        n = con.execute("SELECT COUNT(*) FROM region_prices").fetchone()[0]
        con.close()
        if n and int(n) > 0:
            return
    except Exception:
        pass
    try:
        import json as _j
        if REGION_FILE.exists():
            arr = _j.loads(REGION_FILE.read_text(encoding="utf-8"))
            if isinstance(arr, list) and arr:
                for r in arr[:30]:
                    try:
                        save_region_price(str(r.get("title","")), str(r.get("kind","")),
                            str(r.get("province","")), int(r.get("factory",0) or 0), int(r.get("market",0) or 0))
                    except Exception:
                        continue
                return
    except Exception:
        pass
def get_region_prices(province: str = "", kind: str = ""):
    ensure_region_seed()
    try:
        con = db()
        q = "SELECT id,title,kind,province,factory,market,updated_at FROM region_prices"
        conds = []; args = []
        if province:
            conds.append("province LIKE ?"); args.append(f"%{province}%")
        if kind:
            conds.append("kind LIKE ?"); args.append(f"%{kind}%")
        if conds:
            q += " WHERE " + " AND ".join(conds)
        q += " ORDER BY updated_at DESC LIMIT 30"
        rows = con.execute(q, tuple(args)).fetchall()
        con.close()
        out = []
        for _id, ti, ki, pr, fa, ma, up in rows:
            out.append({"id": _id, "title": ti, "kind": ki, "province": pr,
                "factory": int(fa or 0), "market": int(ma or 0), "updated": up})
        return out
    except Exception:
        return []
def save_region_price(title: str, kind: str, province: str, factory: int, market: int):
    kind = norm_kind(kind); title = str(title or "").strip()[:80]
    province = str(province or "").strip()[:20]
    try:
        factory = int(factory or 0); market = int(market or 0)
    except Exception:
        factory = 0; market = 0
    if not title or not province:
        raise ValueError("عنوان و استان لازم است")
    con = db()
    ex = con.execute("SELECT id FROM region_prices WHERE title=? AND kind=? AND province=?",
        (title, kind, province)).fetchone()
    if ex:
        con.execute("UPDATE region_prices SET factory=?, market=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (factory, market, ex[0]))
    else:
        con.execute("INSERT INTO region_prices(title,kind,province,factory,market) VALUES(?,?,?,?,?)",
            (title, kind, province, factory, market))
    con.commit(); con.close()
def delete_region_price(q: str):
    q = str(q or "").strip()
    if not q:
        return 0
    con = db()
    try:
        if q.isdigit():
            cur = con.execute("DELETE FROM region_prices WHERE id=?", (int(q),))
        else:
            cur = con.execute("DELETE FROM region_prices WHERE title LIKE ?", (f"%{q}%",))
        n = cur.rowcount
    except Exception:
        n = 0
    con.commit(); con.close()
    return n
def cat_of(model: str) -> str:
    try:
        nm = norm(model or "")
    except Exception:
        nm = str(model or "")
    for k in IKCO_KEYS:
        if k in nm or norm(k) in nm:
            return "ikco"
    for k in SAIPA_KEYS:
        if k in nm or norm(k) in nm:
            return "saipa"
    for k in MONT_KEYS:
        if k in nm or norm(k) in nm:
            return "mont"
    return "import"
def format_car_line(info) -> str:
    try:
        name = info.get("model", "?")
        f = int(info.get("factory") or 0); mk = int(info.get("market") or 0)
    except Exception:
        return ""
    if mk <= 0:
        return ""
    if f > 0:
        diff = mk - f
        sgn = "+" if diff > 0 else ""
        return f"\u2022 {name} | \U0001F3ED {fa(f)} | \U0001F6D2 {fa(mk)} (\U0001F4CA {sgn}{fa(diff)})"
    return f"\u2022 {name} | \U0001F6D2 {fa(mk)}"
    return f"\u2022 {name} | \U0001F6D2 {fa(mk)}"
def format_region_line(r) -> str:
    ti = r.get("title",""); ki = r.get("kind",""); pr = r.get("province","")
    try:
        mk = int(r.get("market") or 0); fa0 = int(r.get("factory") or 0)
    except Exception:
        mk = 0; fa0 = 0
    icon = "\U0001F517" if "پلاک" in ki else "\U0001F6C2"
    base = f"{icon} {ti} \u2014 {ki} | {pr}"
    if fa0 > 0 and mk > 0:
        base += f" \u2014 \U0001F3ED {fa(fa0)} | \U0001F6D2 {fa(mk)}"
    elif mk > 0:
        base += f" \u2014 \U0001F6D2 {fa(mk)}"
    base += " میلیون"
    return base
def build_north_text(province: str = "") -> str:
    rows = get_region_prices(province=province)
    head = "\U0001F30A شمال \u2014 پلاک منطقه و گذرموقت (مازندران، گلستان، گیلان)"
    if province:
        head += f" \u2014 {province}"
    if not rows:
        return head + "\n\nهنوز ثبت نشده. ادمین: /setregion جک J7 | صفر پلاک منطقه | مازندران | 0 | 2850"
    lines = [head, ""]
    best = None
    try:
        priced = [x for x in rows if int(x.get("market",0) or 0) > 0]
        if priced:
            best = min(priced, key=lambda x: int(x.get("market",0)))
    except Exception:
        best = None
    for r in rows[:10]:
        ln = format_region_line(r)
        try:
            if best and r.get("id") == best.get("id"):
                ln += " \u2B50 بهترین قیمت شمال"
        except Exception:
            pass
        lines.append(ln)
    lines.append("")
    lines.append("\U0001F517 = پلاک منطقه | \U0001F6C2 = گذر موقت (گذرموقت)")
    lines.append("صفر + کارکرده، هر روز ۱۱ و ۲۱ به‌روز می‌شود. جزئیات: /region [استان]")
    return "\n".join(lines)

def build_price_text(label: str) -> str:
    """V9: 5 بخش مجزا — ايران‌خودرو کارخانه/بازار جدا + سايپا کارخانه/بازار جدا + مونتاژي چيني جدا + وارداتي جدا + شمال (پلاک منطقه/گذرموقت)"""
    items = get_all_prices()
    upd = get_prices_updated_str()
    try:
        now_hm = datetime.now(TEHRAN).strftime("%H:%M")
    except Exception:
        now_hm = ""
    head = f"💰 قیمت روز ماشین — {label}"
    if upd:
        head += f"\n📅 {upd}"
        if now_hm:
            head += f" — 🕘 ساعت {now_hm}"
    head += "\n🏭 کارخانه + 🛒 بازار — دقیق و جدا (صفر امروز)\n🇮🇷 ایران‌خودرو جدا | 🚗 سایپا جدا | 🏭 مونتاژی چینی جدا | 🌍 وارداتی جدا | 🌊 شمال جدا\n⛲️ منابع رسمی: 1car.ir + آلانچند + ایران‌جیب — بلافاصله بعد اعلام رسمی تازه گرفته شد"
    if not items:
        return head + "\n\nقیمت امروز هنوز ثبت نشده. ادمین با /update_prices به‌روزش کنه."
    def _collect(bases, limit=7):
        out = []
        for base in bases:
            try:
                info = find_info(base, year="")
            except Exception:
                info = None
            if not info:
                continue
            try:
                mk = int(info.get("market") or 0)
            except Exception:
                mk = 0
            if mk <= 0:
                continue
            ln = format_car_line(info)
            if ln:
                out.append(ln)
            if len(out) >= limit:
                break
        return out
    lines = [head, ""]
    ik = _collect(DISPLAY_IKCO, 7)
    if ik:
        lines.append("🇮🇷 ایران‌خودرو — صفر کارخانه جدا / صفر بازار جدا")
        lines.extend(ik)
        lines.append("")
    sa = _collect(DISPLAY_SAIPA, 6)
    if sa:
        lines.append("🚗 سایپا — صفر کارخانه جدا / صفر بازار جدا")
        lines.extend(sa)
        lines.append("")
    mo = _collect(DISPLAY_MONT, 7)
    if mo:
        lines.append("🏭 مونتاژی چینی — مدیران / بهمن / کرمان‌موتور / ام‌وی‌ام / فرداموتور و… جدا")
        lines.extend(mo)
        lines.append("")
    im = _collect(DISPLAY_IMP, 5)
    if im:
        lines.append("🌍 وارداتی‌ها — جدا")
        lines.extend(im)
        lines.append("")
    try:
        north = build_north_text()
        lines.append(north)
        lines.append("")
    except Exception:
        pass
    try:
        if HAS_AX and AX:
            lines.append(AX.comparison_block(get_all_prices))
        else:
            lines.append("⚖️ مقایسه: اختلاف = قیمت بازار منهای کارخانه.")
    except Exception:
        pass
    lines.append("")
    lines.append("⚠️ عددها میلیون تومان — 🏭 کارخانه و 🛒 بازار صفر جدا، اختلاف = مقایسه مستقیم.")
    lines.append("🔍 همه مدل‌ها: /price + اسم (شاهین، دنا، تیگو، لاماری، تویوتا کرولا، کیا…) — 754 مدل")
    lines.append("🌊 شمال: /region | /region مازندران | /region گلستان | /region گیلان")
    lines.append("🏷️ دسته‌ها: /price ایرانخودرو | /price سایپا | /price مونتاژی | /price وارداتی | /price شمال")
    lines.append("زیر هر آگهی هم با مدل + سال + کارکرد، منصفانه بودنش نوشته میشه.")
    try:
        _views = get_stat("price") + get_stat("price_cmd") + get_stat("analysis") + get_stat("analysis_cmd")
        _hunts = get_stat("hunt")
        _today = get_ads_today()
        if HAS_GX and GX:
            lines.append("")
            lines.append(GX.social_line(_views, _hunts, _today))
        else:
            lines.append("")
            lines.append("مدرک اجتماعی دیدبان")
    except Exception:
        pass
    return "\n".join(lines)

# ============================================================

def split_long(text: str, limit: int = 3700):
    """V9: شکستن پیام طولانی به حداکثر 3 بخش برای تلگرام"""
    try:
        lines = str(text or "").split("\n")
    except Exception:
        return [str(text or "")[:4000]]
    parts = []; cur = []; cur_len = 0
    for ln in lines:
        l = len(ln) + 1
        if cur and cur_len + l > limit:
            parts.append("\n".join(cur))
            cur = [ln]; cur_len = l
            if len(parts) >= 3:
                break
        else:
            cur.append(ln); cur_len += l
    if cur and len(parts) < 3:
        parts.append("\n".join(cur))
    return [x[:4000] for x in parts] if parts else [""]

def parse_fa_num(s) -> int:
    try:
        s = str(s or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٬,","01234567890123456789,,")).replace("٬","").replace(",","").replace(" ","")
        import re as _re
        d = "".join(_re.findall(r"\d+", s))
        return int(d) if d else 0
    except Exception:
        return 0

# ============================================================
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import (Application, CommandHandler, MessageHandler,
    ConversationHandler, CallbackQueryHandler, ContextTypes, filters, PollAnswerHandler)

MAIN_KB = InlineKeyboardMarkup([
    [InlineKeyboardButton("📩 ثبت آگهی فروش", callback_data="sell")],
    [InlineKeyboardButton("🔍 جست‌وجوی ماشین", callback_data="search"),
     InlineKeyboardButton("💰 قیمت روز", callback_data="price")],
    [InlineKeyboardButton("💵 طلا و ارز", callback_data="finance"),
     InlineKeyboardButton("🚗 خبر خودرو", callback_data="news")],
    [InlineKeyboardButton("🏆 شکار زیرقیمت", callback_data="hunt"),
     InlineKeyboardButton("🎓 نکته ۶۰ ثانیه‌ای", callback_data="tip")],
    [InlineKeyboardButton("⚔️ دوئل و حدس قیمت", callback_data="duel"),
     InlineKeyboardButton("🗓️ برنامه کانال", callback_data="program")],
    [InlineKeyboardButton("🔔 زنگوله", callback_data="watch"),
     InlineKeyboardButton("🏆 لیگ", callback_data="league")],
    [InlineKeyboardButton("🤖 راهنمای ربات", callback_data="bot"),
     InlineKeyboardButton("💰 بودجه", callback_data="budget")],
    [InlineKeyboardButton("🎁 دعوت", callback_data="invite")],
])

async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
    # V12 ساده: با زدن لینک ربات، مستقیم سوال اول پرسیده می‌شود — بدون نیاز به تایپ /start
    try:
        args = getattr(c, "args", []) or []
        if args:
            a0 = str(args[0]).strip()
            if a0.startswith("r") and a0[1:].isdigit():
                try:
                    inviter = int(a0[1:])
                    me = u.effective_user.id
                    if inviter != me:
                        con2 = db()
                        con2.execute("INSERT OR IGNORE INTO referrals(inviter,invitee) VALUES(?,?)", (inviter, me))
                        ch = con2.total_changes
                        con2.commit()
                        con2.close()
                        if ch:
                            nm0 = (u.effective_user.full_name or "")[:40]
                            add_points(inviter, 20, "", "invites")
                            ensure_score(me, nm0)
                            try:
                                await c.bot.send_message(inviter, "تبریک! یک نفر با لینک تو وارد شد. 20 امتیاز لیگ گرفتی.")
                            except Exception:
                                pass
                except Exception:
                    pass
    except Exception:
        pass
    try:
        ensure_score(u.effective_user.id, (u.effective_user.full_name or "")[:40])
    except Exception:
        pass
    if is_prices_stale(12):
        try:
            import threading
            threading.Thread(target=refresh_prices, daemon=True).start()
        except Exception:
            pass
    # دسترسی برای همه باز است — مستقیم وارد فلو ثبت آگهی شو
    try:
        c.user_data.clear()
        c.user_data["photos"] = []
    except Exception:
        pass
    await u.message.reply_text(
        "🚗 سلام! به ربات آگهی‌ماشین خوش اومدی\n"
        "اینجا بدون هیچ دستوری، خودم قدم‌به‌قدم ازت می‌پرسم 👇\n\n"
        "📩 ثبت آگهی رایگان است و خودکار میره تو کانال.\n"
        "برای دیدن منو کامل /menu را بزن.\n\n"
        "بریم سراغ آگهیت — مدل ماشین چیه؟\n"
        "مثلا: شاهین G ، دنا پلاس ، تیگو ۷ ، لاماری ایما\n"
        "(لغو: /cancel)")
    return MODEL

async def cmd_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    # V12: منوی کامل برای کسانی که منو می‌خوان
    try:
        ensure_score(u.effective_user.id, (u.effective_user.full_name or "")[:40])
    except Exception:
        pass
    await u.message.reply_text(
        "🚗 منوی ربات دیدبان آگهی‌ماشین\n\n"
        "📩 ثبت آگهی رایگان (خودکار تو کانال میره) — /sell\n"
        "💰 قیمت روز خودرو (کارخانه+بازار): /price\n"
        "💵 طلا و ارز (دلار/یورو/طلا/سکه): /tela\n"
        "🚗 خبر خودرو: /news\n"
        "🤖 راهنمای ربات: /bot\n"
        "🔔 زنگوله شخصی: /watch شاهین زیر 3200\n"
        "🏆 لیگ + 🎁 دعوت: /league و /invite\n"
        "💰 قیمت روز کارخانه و بازار — ۱۱ صبح و ۹ شب\n"
        "💵 طلا و ارز — ۱۲ ظهر و ۹:۳۰ شب\n"
        "🚗 ۵ خبر خودرو در روز\n"
        "☕ صبحانه ۸:۳۰ + 🌙 تحلیل ۲۰:۰۰\n\n"
        "یکی رو انتخاب کن:",
        reply_markup=MAIN_KB)
    return ConversationHandler.END

async def cmd_bot(u: Update, c: ContextTypes.DEFAULT_TYPE):
    # V12: معرفی ربات برای کانال + رفع گیجی بیننده
    try:
        txt = bot_promo_text() + group_footer_text()
    except Exception:
        txt = bot_promo_text()
    await u.message.reply_text(txt[:4000])
    try:
        bump("bot_cmd")
    except Exception:
        pass

async def cmd_finance(u: Update, c: ContextTypes.DEFAULT_TYPE):
    # V12: /tela /arz /tala /finance /gold — طلا/دلار/یورو/سکه
    try:
        if HAS_FIN and FIN:
            import asyncio
            loop = asyncio.get_running_loop()
            d = await loop.run_in_executor(None, FIN.fetch_finance)
            txt = FIN.build_finance_text(d, "امروز") + group_footer_text()
        else:
            txt = "ماژول طلا و ارز نصب نیست."
        await u.message.reply_text(txt[:4000])
        try:
            bump("finance_cmd")
        except Exception:
            pass
    except Exception as e:
        await u.message.reply_text(f"خطا در قیمت طلا و ارز: {e}")

async def cmd_news(u: Update, c: ContextTypes.DEFAULT_TYPE):
    # V12: /news — آخرین خبرهای خودرویی
    try:
        if HAS_CN and CN:
            import asyncio
            loop = asyncio.get_running_loop()
            items = await loop.run_in_executor(None, lambda: CN.fetch_car_news(limit=3))
            if not items:
                await u.message.reply_text("فعلا خبر خودرویی تازه‌ای پیدا نکردم. نیم ساعت دیگه /news را بزن." + group_footer_text())
                return
            txt = CN.build_news_batch(items, "آخرین خبرهای خودرو 🚗") + group_footer_text()
            await u.message.reply_text(txt[:4000])
        else:
            await u.message.reply_text("ماژول خبر نصب نیست.")
        try:
            bump("news_cmd")
        except Exception:
            pass
    except Exception as e:
        await u.message.reply_text(f"خطا در خبر: {e}")

async def entry_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    if q.data == "hunt":
        try:
            deals = find_hunt_deals(limit=1, hours=72)
            txt = EX.build_hunt_text(deals, max_n=1) if (HAS_EX and EX) else "شکار آماده نیست."
            await q.message.reply_text(txt[:4000] + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "tip":
        try:
            txt = EX.build_tip_text() if (HAS_EX and EX) else "نکته آماده نیست."
            await q.message.reply_text(txt[:4000] + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "duel":
        try:
            seed = EX.today_seed() if (HAS_EX and EX) else 0
            d = EX.build_duel(seed=seed)
            await q.message.reply_text(d["text"][:4000] + group_footer_text() + "\n\nبرای حدس قیمت: /guess")
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "program":
        try:
            txt = EX.daily_program_text(GROUP_ID or CHANNEL_ID) if (HAS_EX and EX) else "برنامه آماده نیست."
            await q.message.reply_text(txt[:4000])
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "watch":
        try:
            await q.message.reply_text("زنگوله: /watch شاهین زیر 3200 - مثال: /watch تیگو زیر 7000" + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "league":
        try:
            top = get_league_top(10)
            if HAS_GX and GX:
                txt = GX.format_league(top)
            else:
                txt = "لیگ دیدبان"
            await q.message.reply_text(txt[:4000] + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "invite":
        try:
            link = get_invite_link(q.from_user.id)
            inv = get_invites_count(q.from_user.id)
            if HAS_GX and GX:
                txt = GX.format_invite(link if link else str(CHANNEL_ID), inv, 5)
            else:
                txt = link
            await q.message.reply_text(txt[:4000] + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "budget":
        try:
            await q.message.reply_text("کارت بودجه: /budget 2000 - مثال: /budget 1500 یا /budget 5000" + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "finance":
        try:
            if HAS_FIN and FIN:
                import asyncio
                loop = asyncio.get_running_loop()
                d = await loop.run_in_executor(None, FIN.fetch_finance)
                txt = FIN.build_finance_text(d, "امروز") + group_footer_text()
                await q.message.reply_text(txt[:4000])
            else:
                await q.message.reply_text("ماژول طلا و ارز نصب نیست.")
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "news":
        try:
            if HAS_CN and CN:
                import asyncio
                loop = asyncio.get_running_loop()
                items = await loop.run_in_executor(None, lambda: CN.fetch_car_news(limit=2))
                if items:
                    txt = CN.build_news_batch(items, "آخرین خبر خودرو 🚗") + group_footer_text()
                    await q.message.reply_text(txt[:4000])
                else:
                    await q.message.reply_text("فعلا خبر تازه‌ای نیست. /news را بزن." + group_footer_text())
            else:
                await q.message.reply_text("ماژول خبر نصب نیست.")
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    elif q.data == "bot":
        try:
            await q.message.reply_text(bot_promo_text() + group_footer_text())
        except Exception as e:
            await q.message.reply_text(f"خطا: {e}")
        return ConversationHandler.END
    if q.data == "sell":
        c.user_data.clear(); c.user_data["photos"] = []
        await q.message.reply_text("مدل ماشین چیه؟\nمثلا: شاهین G ، دنا پلاس ، تیگو ۷ ، لاماری ایما\n(لغو: /cancel)")
        return MODEL
    elif q.data == "search":
        await q.message.reply_text("🔍 مدل یا شهر رو بنویس (مثلا: شاهین یا تهران)\n(لغو: /cancel)")
        return SEARCH
    else:
        if is_prices_stale(20):
            await q.message.reply_text("⏳ دارم قیمت امروز رو می‌گیرم...")
            try:
                import asyncio
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, lambda: refresh_prices(force=False))
            except Exception as e:
                log.error(f"refresh on demand: {e}")
        await q.message.reply_text(build_price_text("امروز") + "\n\nبرای مدل خاص: /price شاهین")
        return ConversationHandler.END

async def cmd_sell(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data.clear(); c.user_data["photos"] = []
    await u.message.reply_text("مدل ماشین؟ (مثلا شاهین G / تیگو ۷ پرو / تویوتا کرولا)\n(لغو: /cancel)")
    return MODEL

async def cmd_search(u: Update, c: ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text("🔍 چی می‌خوای؟ بنویس:")
    return SEARCH

async def cmd_price(u: Update, c: ContextTypes.DEFAULT_TYPE):
    args = " ".join(c.args) if c.args else ""
    if not args:
        if is_prices_stale(20):
            msg = await u.message.reply_text("⏳ دارم قیمت امروز رو می‌گیرم...")
            try:
                import asyncio
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, lambda: refresh_prices(force=False))
            except Exception as e:
                log.error(f"refresh: {e}")
            try:
                await msg.delete()
            except Exception:
                pass
        _full = build_price_text("امروز")
        for _ch in split_long(_full):
            try:
                await u.message.reply_text(_ch[:4000])
            except Exception:
                break
        bump("price_cmd")
        return
    q = args.strip()
    # V9: روت شمال و دسته‌ها
    try:
        _qn = norm(q)
        _north_keys = ["شمال", "منطقه", "پلاک", "گذر", "گذرموقت", "مازندران", "گلستان", "گیلان"]
        if any(k in q or k in _qn for k in _north_keys):
            _prov = ""
            for _pr in REGION_PROVS:
                if _pr in q or norm(_pr) in _qn:
                    _prov = _pr
                    break
            await u.message.reply_text(build_north_text(_prov)[:4000])
            bump("price_cmd")
            return
        _cat = ""
        if "ایران" in q or "خودرو" in q:
            _cat = "ikco"
        elif "سایپا" in q:
            _cat = "saipa"
        elif "مونتا" in q or "چین" in q:
            _cat = "mont"
        elif "وارد" in q:
            _cat = "import"
        if _cat:
            _bases = DISPLAY_IKCO if _cat == "ikco" else (DISPLAY_SAIPA if _cat == "saipa" else (DISPLAY_MONT if _cat == "mont" else DISPLAY_IMP))
            _titles = {"ikco": "🇮🇷 ایران‌خودرو — صفر کارخانه جدا / صفر بازار جدا", "saipa": "🚗 سایپا — صفر کارخانه جدا / صفر بازار جدا", "mont": "🏭 مونتاژی چینی — جدا", "import": "🌍 وارداتی‌ها — جدا"}
            _cl = [_titles[_cat], ""]
            for _b in _bases[:10]:
                try:
                    _inf = find_info(_b, year="")
                except Exception:
                    _inf = None
                if not _inf:
                    continue
                try:
                    _ln = format_car_line(_inf)
                except Exception:
                    _ln = ""
                if _ln:
                    _cl.append(_ln)
            _cl.append("")
            _cl.append("🌊 شمال: /region | کامل: /price")
            await u.message.reply_text("\n".join(_cl)[:4000])
            bump("price_cmd")
            return
    except Exception:
        pass
    items = get_all_prices()
    qn = norm(q)
    qt = set(tokens(q))
    found = []
    for it in items:
        mn = norm(it.get("model", "")); kn = norm(it.get("key", ""))
        if qn and (qn in mn or qn in kn):
            found.append(it)
        elif qt and qt.issubset(set(tokens(it.get("model", "")))):
            found.append(it)
    # پایه‌های کوتاه تکراری را حذف کن، سال‌دارها را نگه دار
    uniq = {}
    for it in found:
        uniq[it.get("key", "")] = it
    found = list(uniq.values())
    # مرتب: اول تطابق دقیق‌تر (مدل کوتاه‌تر و نزدیک‌تر)، بعد بازار
    def _rk(it):
        m = norm(it.get("model", ""))
        score = 0
        if qn == m:
            score = 0
        elif qn in m:
            score = len(m) - len(qn)
        else:
            score = 500
        return (score, -(it.get("market", 0) or 0))
    found.sort(key=_rk)
    if not found:
        info = find_info(q, year="")
        if info:
            found = [info]
    if not found:
        await u.message.reply_text(f"برای «{q}» قیمتی پیدا نکردم.\n/price رو بدون اسم بزن لیست رو ببین.\nمثال: /price شاهین ، /price تیگو ، /price کرولا")
        return
    try:
        now_hm2 = datetime.now(TEHRAN).strftime("%H:%M")
    except Exception:
        now_hm2 = ""
    head2 = f"💰 قیمت «{q}» — امروز"
    if now_hm2:
        head2 += f" — 🕘 ساعت {now_hm2} (لحظه‌ای)"
    lines = [head2, "⛲️ کارخانه و بازار صفر جدا — مقایسه مستقیم:", ""]
    for it in found[:8]:
        try:
            f = int(it.get("factory") or 0)
        except Exception:
            f = 0
        try:
            mk = int(it.get("market") or 0)
        except Exception:
            mk = 0
        yr = it.get("year", "")
        nm = it.get("model", "")
        if yr:
            tag = f"{nm} — صفر {yr}"
        else:
            tag = f"{nm} — صفر امروز"
        if f > 0 and mk > 0:
            diff = mk - f
            pct = round(diff / f * 100) if f else 0
            lines.append(f"• {tag}\n  🏭 کارخانه صفر: {fa(f)} میلیون\n  🛒 بازار صفر: {fa(mk)} میلیون\n  📊 اختلاف: +{fa(diff)} میلیون ({fa(pct)}٪ بالاتر)")
        elif mk > 0:
            lines.append(f"• {tag}\n  🛒 بازار صفر: {fa(mk)} میلیون\n  🏭 کارخانه: اعلام نشده")
    # اگه مدل کارکرده پرسیده شد، راهنمایی افت قیمت بده
    lines.append("\n📌 عددها میلیون تومان (صفر امروز).")
    lines.append("برای کارشناسی کارکرده، قیمت آگهی رو با سال + کارکرد بسنج — ربات زیر هر آگهی همین کار رو می‌کنه.")
    upd = get_prices_updated_str()
    if upd:
        lines.append(f"📅 به‌روزرسانی: {upd}")
    await u.message.reply_text("\n".join(lines)[:4000])
    bump("price_cmd")

async def cmd_region(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """V9: /region [استان] — پلاک منطقه و گذرموقت شمال"""
    try:
        args = " ".join(c.args) if getattr(c, "args", None) else ""
    except Exception:
        args = ""
    prov = ""
    try:
        a = norm(args or "")
        for pr in REGION_PROVS:
            if pr in args or norm(pr) in a:
                prov = pr
                break
    except Exception:
        prov = ""
    try:
        await u.message.reply_text(build_north_text(prov)[:4000])
    except Exception as e:
        try:
            await u.message.reply_text(f"خطا: {e}")
        except Exception:
            pass
    try:
        bump("price_cmd")
    except Exception:
        pass

async def cmd_setregion(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """V9 ادمین: /setregion عنوان | نوع | استان | کارخانه | بازار"""
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        await u.message.reply_text("فقط ادمین.")
        return
    try:
        raw = (u.message.text or "")
        payload = raw.split(" ", 1)[1] if " " in raw else ""
        import re as _re
        parts = [_x.strip() for _x in _re.split(r"[\|\n؛;]", payload) if _x.strip()]
        if len(parts) < 5:
            await u.message.reply_text("فرمت:\n/setregion جک J7 | صفر پلاک منطقه | مازندران | 0 | 2850\nنوع: صفر پلاک منطقه / صفر گذرموقت / کارکرده پلاک منطقه / کارکرده گذرموقت")
            return
        title, kind, prov = parts[0][:80], norm_kind(parts[1]), parts[2][:20]
        f = parse_fa_num(parts[3]); m = parse_fa_num(parts[4])
        if prov not in REGION_PROVS:
            await u.message.reply_text(f"استان باید یکی از این‌ها باشد: {'، '.join(REGION_PROVS)}\nتو نوشتی: {prov}")
            return
        if kind not in REGION_KINDS:
            kind = norm_kind(kind)
        save_region_price(title, kind, prov, f, m)
        await u.message.reply_text(f"✅ ثبت شد:\n{format_region_line({'title': title, 'kind': kind, 'province': prov, 'factory': f, 'market': m})}")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_listregion(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """V9: /listregion [استان] — فهرست شمال با آیدی"""
    try:
        args = " ".join(c.args) if getattr(c, "args", None) else ""
    except Exception:
        args = ""
    prov = ""
    for pr in REGION_PROVS:
        if pr in (args or ""):
            prov = pr
            break
    rows = get_region_prices(province=prov)
    if not rows:
        await u.message.reply_text("خالی است. مثال:\n/setregion جک J7 | صفر پلاک منطقه | مازندران | 0 | 2850")
        return
    lines = [f"🌊 شمال — {prov or 'هر 3 استان'} ({len(rows)} ردیف):", ""]
    for r in rows[:25]:
        try:
            lines.append(f"{r.get('id')}) " + format_region_line(r))
        except Exception:
            continue
    lines.append("")
    lines.append("حذف: /delregion آیدی یا بخشی از عنوان")
    txt = "\n".join(lines)
    for ch in split_long(txt):
        await u.message.reply_text(ch[:4000])

async def cmd_delregion(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        await u.message.reply_text("فقط ادمین.")
        return
    try:
        q = " ".join(c.args) if getattr(c, "args", None) else ""
    except Exception:
        q = ""
    if not (q or "").strip():
        await u.message.reply_text("مثال: /delregion 3 یا /delregion جک J7")
        return
    n = delete_region_price(q)
    await u.message.reply_text(f"🗑 {n} ردیف حذف شد." if n else "چیزی حذف نشد.")

async def cmd_update_prices(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        await u.message.reply_text("فقط ادمین.")
        return
    msg = await u.message.reply_text("⏳ دارم قیمت زنده همه مدل‌ها رو می‌گیرم (ایرانی + مونتاژی + خارجی)...")
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        n = await loop.run_in_executor(None, lambda: refresh_prices(force=True))
        if n and n > 0:
            _ft = build_price_text("امروز")
            _pcs = split_long(_ft)
            await msg.edit_text(f"✅ {fa(n)} ردیف به‌روز شد.\n\n" + _pcs[0][:3500])
            for _ex in _pcs[1:]:
                try:
                    await u.message.reply_text(_ex[:4000])
                except Exception:
                    break
        elif n == -1:
            await msg.edit_text("قیمت‌ها تازه‌ست، نیازی به آپدیت نبود.")
        else:
            await msg.edit_text("❌ نتونستم قیمت بگیرم. اینترنت رندر رو چک کن یا دستی با /setprice وارد کن.")
    except Exception as e:
        await msg.edit_text(f"خطا: {e}")

async def cmd_listprices(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        return
    items = get_all_prices()
    # فقط پایه‌ها (بدون سال) برای خوانایی
    bases = [x for x in items if not x.get("year")]
    sample = bases[:20] if bases else items[:20]
    await u.message.reply_text(f"📦 {fa(len(items))} ردیف ({fa(len(bases))} مدل پایه) تو دیتابیسه. نمونه:\n" +
        "\n".join([f"{it['key']}: 🏭{fa(it['factory'])} 🛒{fa(it['market'])}" for it in sample]) +
        f"\n\nبه‌روزرسانی: {get_prices_updated_str()}\nفرمت دستی:\n/setprice شاهین G دنده ای | 1405 | 0 | 3500")

async def cmd_setprice(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        await u.message.reply_text("فقط ادمین.")
        return
    text = (u.message.text or "").replace("/setprice", "", 1).strip()
    if not text:
        await u.message.reply_text("فرمت:\n/setprice شاهین G دنده ای | 1405 | 0 | 3500\n(مدل | سال | کارخانه | بازار — به میلیون)")
        return
    try:
        if "|" in text:
            parts = [p.strip() for p in text.split("|")]
        else:
            parts = text.split()
        if len(parts) >= 4:
            market = int(parts[-1].replace("٬", "").replace(",", ""))
            factory = int(parts[-2].replace("٬", "").replace(",", ""))
            year = to_en_year(parts[-3])
            if year and year.isdigit() and (1300 <= int(year) <= 1430 or 1990 <= int(year) <= 2030):
                model = " ".join(parts[:-3]) if "|" not in text else " | ".join(parts[:-3])
            else:
                year = ""
                model = " ".join(parts[:-2]) if "|" not in text else " | ".join(parts[:-2])
            model = model.strip()
        elif len(parts) == 3:
            market = int(parts[-1].replace("٬", "").replace(",", ""))
            factory = int(parts[-2].replace("٬", "").replace(",", ""))
            model = parts[0].strip(); year = ""
        else:
            raise ValueError("فرمت ناقص")
        if not model:
            raise ValueError("مدل خالیه")
        key = f"{model} {year}".strip() if year else model
        save_price(key, model, year, factory, market)
        await u.message.reply_text(f"✅ ثبت شد:\n{key}\n🏭 {fa(factory)} | 🛒 {fa(market)}")
    except Exception as e:
        await u.message.reply_text(f"❌ عددها درست نیست.\nمثال: /setprice شاهین G دنده ای | 1405 | 0 | 3500\n({e})")

async def cmd_delprice(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID:
        return
    key = " ".join(c.args).strip() if c.args else ""
    if not key:
        await u.message.reply_text("فرمت: /delprice شاهین G دنده ای 1405"); return
    con = db()
    con.execute("DELETE FROM prices WHERE key=?", (key,))
    con.commit(); con.close()
    await u.message.reply_text(f"🗑️ «{key}» پاک شد (اگه بود).")


# ---------- فلو ثبت آگهی ----------
async def s_model(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ مجاز نیست. دوباره بنویس:"); return MODEL
    c.user_data["model"] = t
    await u.message.reply_text("سال تولید؟ (مثلا 1402 یا 2024)"); return YEAR

async def s_year(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = to_en_year(u.message.text.strip())
    if not t.isdigit():
        await u.message.reply_text("سال رو عدد بنویس. مثلا 1401 یا 2024:"); return YEAR
    yi = int(t)
    ok = (1370 <= yi <= 1406) or (1995 <= yi <= 2027)
    if not ok:
        # حالت ۲ رقمی مثل ۰۱
        if 0 <= yi <= 30:
            yi = 1400 + yi
            t = str(yi)
            c.user_data["year"] = t
            await u.message.reply_text("رنگ؟"); return COLOR
        await u.message.reply_text("سال درست نیست. مثلا 1401 یا 2024:"); return YEAR
    c.user_data["year"] = t
    await u.message.reply_text("رنگ؟"); return COLOR

async def s_color(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data["color"] = u.message.text.strip()
    await u.message.reply_text("کارکرد چند هزارتا؟ فقط عدد (مثلا 80 یعنی ۸۰ هزارتا، صفر یعنی 0)"); return KM

async def s_km(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip().translate(_DIG)
    t = re.sub(r"\D", "", t)
    if t == "" or not t.isdigit():
        await u.message.reply_text("فقط عدد (مثلا 80):"); return KM
    c.user_data["km"] = t
    await u.message.reply_text("وضعیت فنی و بدنه؟ (مثلا: موتور سالم، بدون رنگ)"); return TECH

async def s_tech(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ کلمه غیرمجاز. ساده بنویس:"); return TECH
    c.user_data["tech"] = t
    await u.message.reply_text("🛡 بیمه؟ (مثلا: بیمه تا برج ۸ ۱۴۰۵ / بیمه ۶ ماه / بدون بیمه)"); return INSUR

async def s_insur(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ کلمه غیرمجاز. ساده بنویس:"); return INSUR
    c.user_data["insur"] = t[:80]
    await u.message.reply_text("📝 توضیح کوتاه فروشنده؟ (فقط ۱ خط، مثلا: تک‌مالک، لاستیک نو، فروش فوری)\nاگه نداری بنویس «ندارم»"); return DESC

async def s_desc(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ کلمه غیرمجاز. ساده بنویس:"); return DESC
    if t in ("ندارم", "ندارد", "-", "—", "هیچی"):
        t = ""
    c.user_data["descr"] = t[:140]
    await u.message.reply_text("قیمت؟ مثلا 2750 یعنی دو میلیارد و هفتصد و پنجاه میلیون تومان، 3100 یعنی سه میلیارد و صد میلیون تومان.\nمی‌تونی با / هم بنویسی مثل 2/750/000/000. «توافقی» قبول نیست."); return PRICE

async def s_price(u: Update, c: ContextTypes.DEFAULT_TYPE):
    raw = (u.message.text or "").strip()
    mln = parse_price_mln(raw)
    if mln < 10:
        await u.message.reply_text("قیمت درست نیست. مثلا بنویس 2750 (یعنی دو میلیارد و هفتصد و پنجاه میلیون تومان) یا 2/750/000/000 یا 3100:"); return PRICE
    c.user_data["price"] = int(mln)
    try:
        _pv = format_price_full(mln)
    except Exception:
        _pv = str(mln)
    await u.message.reply_text(f"ثبت شد: {_pv}\nحالا شهر؟"); return CITY

async def s_city(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data["city"] = u.message.text.strip()
    await u.message.reply_text("حالا ۴ عکس به ترتیب بفرست:\n۱ روبرو ۲ پشت ۳ بغل ۴ داخل\nآخرش بنویس «تموم». (حداقل ۲ تا)")
    return PHOTOS

async def s_photos(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if u.message.text and u.message.text.strip() == "تموم":
        if len(c.user_data.get("photos", [])) < 2:
            await u.message.reply_text("حداقل ۲ عکس لازمه:")
            return PHOTOS
        await u.message.reply_text("راه ارتباطی؟ (آیدی مثل @myid یا موبایل)")
        return CONTACT
    if u.message.photo:
        c.user_data["photos"].append(u.message.photo[-1].file_id)
        n = len(c.user_data["photos"])
        if n >= 4:
            await u.message.reply_text("کافیه ✅ حالا راه ارتباطی؟")
            return CONTACT
        await u.message.reply_text(f"✅ عکس {n} ثبت شد (روبه‌رو/پشت/بغل/داخل). بعدی یا «تموم».")
        return PHOTOS
    await u.message.reply_text("عکس بفرست یا بنویس «تموم».")
    return PHOTOS

async def s_contact(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data["contact"] = u.message.text.strip()
    try:
        c.user_data["user_id"] = u.effective_user.id
        c.user_data["golden"] = (get_invites_count(u.effective_user.id) >= 5)
    except Exception:
        pass
    d = c.user_data
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ تایید و انتشار", callback_data="ok"),
                                InlineKeyboardButton("❌ انصراف", callback_data="no")]])
    await u.message.reply_text("پیش‌نمایش:\n\n" + ad_text(d), reply_markup=kb)
    if d.get("photos"):
        await u.message.reply_photo(d["photos"][0], caption="عکس اول 👆")
    return CONFIRM

async def s_confirm(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    if q.data == "no":
        await q.message.reply_text("لغو شد. /start"); return ConversationHandler.END
    d = c.user_data
    try:
        d["user_id"] = q.from_user.id
        d["golden"] = (get_invites_count(q.from_user.id) >= 5)
    except Exception:
        pass
    con = db()
    dup = con.execute("SELECT COUNT(*) FROM ads WHERE model=? AND price=? AND city=? AND date>datetime('now','-7 days')",
        (d["model"], d["price"], d["city"])).fetchone()[0]
    con.close()
    if dup > 0:
        await q.message.reply_text("⚠️ این آگهی تو ۷ روز گذشته ثبت شده. ثبت نشد.")
        return ConversationHandler.END
    contact_clean = str(d["contact"]).replace("@", "")
    try:
        if len(d["photos"]) > 1:
            cap = ad_text(d)
            media = [InputMediaPhoto(p, caption=cap if i == 0 else "") for i, p in enumerate(d["photos"][:4])]
            msgs = await c.bot.send_media_group(CHANNEL_ID, media)
            first_id = msgs[0].message_id
            try:
                _cap_price = format_price_full(d.get('price', 0))
            except Exception:
                _cap_price = str(d.get('price', ''))
            await c.bot.send_message(CHANNEL_ID, f"☝️ {d['model']} {d.get('year','')} | {_cap_price} | 📞 {d['contact']}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📞 تماس با فروشنده", url=f"https://t.me/{contact_clean}")],
                    [InlineKeyboardButton("🚨 گزارش تخلف", callback_data=f"report_{first_id}")]]))
        else:
            await c.bot.send_photo(CHANNEL_ID, d["photos"][0], caption=ad_text(d),
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📞 تماس", url=f"https://t.me/{contact_clean}")],
                    [InlineKeyboardButton("🚨 گزارش", callback_data="report_0")]]))
    except Exception as e:
        await q.message.reply_text(f"خطا در انتشار: {e}\nمطمئنی ربات تو کانال ادمینه؟")
        return ConversationHandler.END
    con = db()
    try:
        con.execute("INSERT INTO ads(user_id,model,year,color,km,tech,insur,descr,price,city,contact) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (q.from_user.id, d["model"], d.get("year",""), d["color"], d["km"], d["tech"], d.get("insur",""), d.get("descr",""), d["price"], d["city"], d["contact"]))
    except Exception:
        try:
            con.execute("INSERT INTO ads(user_id,model,year,color,km,tech,price,city,contact) VALUES(?,?,?,?,?,?,?,?,?)",
                (q.from_user.id, d["model"], d.get("year",""), d["color"], d["km"], d["tech"], d["price"], d["city"], d["contact"]))
        except Exception:
            pass
    con.commit(); con.close(); bump("ads")
    try:
        ensure_score(q.from_user.id, (q.from_user.full_name or "")[:40])
    except Exception:
        pass
    try:
        watchers = check_watches_for_ad(str(d.get("model","")), str(d.get("year","")), int(d.get("price",0)))
        for wid in watchers:
            if int(wid) == int(q.from_user.id):
                continue
            try:
                try:
                    _w_price = format_price_full(d.get("price", 0))
                except Exception:
                    _w_price = str(d.get("price", ""))
                await c.bot.send_message(wid, "زنگوله دیدبان: مدل " + str(d.get("model","")) + " " + str(d.get("year","")) + " با قیمت " + str(_w_price) + " منتشر شد. کانال: " + str(CHANNEL_ID))
                bump("watch_hit")
            except Exception:
                continue
    except Exception:
        pass
    await q.message.reply_text("✅ رفت تو کانال! /start - زنگوله: /watch شاهین زیر 3200")
    if ADMIN_ID:
        try: await c.bot.send_message(ADMIN_ID, f"📝 آگهی جدید:\n{ad_text(d)}")
        except Exception: pass
    return ConversationHandler.END

async def s_search(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.message.text.strip()
    con = db()
    try:
        rows = con.execute("SELECT model,year,km,price,city,tech,insur,descr,contact FROM ads WHERE model LIKE ? OR city LIKE ? ORDER BY id DESC LIMIT 5",
            (f"%{q}%", f"%{q}%")).fetchall()
    except Exception:
        rows = con.execute("SELECT model,year,km,price,city,tech,contact FROM ads WHERE model LIKE ? OR city LIKE ? ORDER BY id DESC LIMIT 5",
            (f"%{q}%", f"%{q}%")).fetchall()
        rows = [(m,y,k,p,ci,te,"","",co) for (m,y,k,p,ci,te,co) in rows]
    con.close()
    if not rows:
        await u.message.reply_text("چیزی پیدا نشد. /start"); return ConversationHandler.END
    out = "🔍 نتایج:\n\n"
    for m, y, k, p, ci, te, ins, ds, co in rows:
        try:
            _pf = format_price_full(p)
        except Exception:
            _pf = f"{p} میلیون"
        ins_s = str(ins or "").strip()
        ds_s = str(ds or "").strip()
        if len(ds_s) > 80:
            ds_s = ds_s[:80] + "…"
        out += f"🚗 {m} • {y} • {k} هزارتا\n💰 {_pf} • 📍 {ci}\n🔧 {te}"
        if ins_s:
            out += f"\n🛡 {ins_s}"
        if ds_s:
            out += f"\n📝 {ds_s}"
        out += f"\n📞 {co}\n\n"
    await u.message.reply_text(out[:4000])
    return ConversationHandler.END

async def report_cb(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    try: mid = int(q.data.split("_")[1])
    except Exception: await q.answer("ثبت شد", show_alert=True); return
    if mid == 0: await q.answer("گزارش ثبت شد 🙏", show_alert=True); return
    con = db()
    con.execute("INSERT OR IGNORE INTO reports(msg_id,count) VALUES(?,0)", (mid,))
    con.execute("UPDATE reports SET count=count+1 WHERE msg_id=?", (mid,))
    n = con.execute("SELECT count FROM reports WHERE msg_id=?", (mid,)).fetchone()[0]
    con.commit(); con.close()
    if n >= 3:
        try: await c.bot.delete_message(CHANNEL_ID, mid)
        except Exception: pass
        if ADMIN_ID:
            try: await c.bot.send_message(ADMIN_ID, f"🚨 پست {mid} با ۳ گزارش پاک شد.")
            except Exception: pass
        await q.answer("پست حذف شد.", show_alert=True)
    else:
        await q.answer(f"گزارش ثبت شد ({n}/۳)", show_alert=True)

async def cancel(u: Update, c: ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text("لغو شد. /start")
    return ConversationHandler.END

async def cmd_stats(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID: return
    con = db(); n = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]
    pn = con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
    con.close()
    await u.message.reply_text(f"کل آگهی‌ها: {n}\nردیف‌های قیمتی: {pn}\nبه‌روزرسانی: {get_prices_updated_str()}")

def _today_label(hour):
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN)
        months = ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند']
        return f"{jd.day} {months[jd.month-1]} {'صبح ☀️' if hour<12 else 'شب 🌙'}"
    except Exception:
        return "صبح ☀️" if hour < 12 else "شب 🌙"

async def job_price_morning(c: ContextTypes.DEFAULT_TYPE):
    # V7: ساعت 11 صبح — بلافاصله بعد از اعلام رسمی + هشتگ ثابت + لینک گروه
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: refresh_prices(force=True))
        txt = build_price_text(_today_label(11) + " — ⏰ بلافاصله بعد اعلام رسمی")
        try:
            if HAS_EX and EX:
                txt += f"\n\n{EX.TAGS['price_11']}" + group_footer_text()
            else:
                txt += "\n\n#قیمت_۱۱" + group_footer_text()
        except Exception:
            pass
        for _ch in split_long(txt):
            await c.bot.send_message(CHANNEL_ID, _ch[:4000])
        bump("price")
    except Exception as e: log.error(f"price morning: {e}")

async def job_price_night(c: ContextTypes.DEFAULT_TYPE):
    # V7: پست شب 21:00 + شکار زیرقیمت (ترکیبی، دو پیام پشت سر هم)
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: refresh_prices(force=True))
        txt = build_price_text(_today_label(21))
        try:
            if HAS_EX and EX:
                txt += f"\n\n{EX.TAGS['price_night']}" + group_footer_text()
            else:
                txt += "\n\n#قیمت_شب" + group_footer_text()
        except Exception:
            pass
        for _ch in split_long(txt):
            await c.bot.send_message(CHANNEL_ID, _ch[:4000])
        bump("price")
    except Exception as e: log.error(f"price night: {e}")
    try:
        deals = find_hunt_deals(limit=1, hours=72)
        if deals:
            try:
                for dd in deals:
                    _uid = int(dd.get("user_id", 0) or 0)
                    if _uid:
                        add_points(_uid, 30, "", "hunts")
            except Exception:
                pass
            if HAS_GX and GX:
                teaser = GX.build_hunt_teaser(deals)
            else:
                teaser = "شکار امشب دیدبان"
            gurl = group_join_url()
            kb = None
            try:
                if gurl:
                    kb = InlineKeyboardMarkup([[InlineKeyboardButton("دیدن شکار در گروه", url=gurl)]])
            except Exception:
                kb = None
            await c.bot.send_message(CHANNEL_ID, teaser[:3500], reply_markup=kb)
            try:
                if HAS_EX and EX:
                    full = EX.build_hunt_text(deals, max_n=1) + group_footer_text()
                else:
                    full = teaser
                target_g = GROUP_ID or CHANNEL_ID
                await c.bot.send_message(target_g, full[:4000])
            except Exception:
                pass
            bump("hunt")
        else:
            if HAS_EX and EX:
                htxt2 = EX.build_hunt_text([], max_n=1) + group_footer_text()
            else:
                htxt2 = "شکار امروز دیدبان"
            await c.bot.send_message(CHANNEL_ID, htxt2[:4000])
            bump("hunt")
    except Exception as e: log.error(f"hunt night: {e}")

async def job_analysis_morning(c: ContextTypes.DEFAULT_TYPE):
    # V7: صبحانه تحلیلی 8:30 + هشتگ + لینک گروه
    try:
        txt = AX.build_analysis_text("morning", get_all_prices) if HAS_AX else "تحلیل امروز آماده نیست."
        try:
            if HAS_EX and EX:
                txt += f"\n\n{EX.TAGS['morning_analysis']}" + group_footer_text()
        except Exception:
            pass
        await c.bot.send_message(CHANNEL_ID, txt[:4000])
        bump("analysis")
    except Exception as e: log.error(f"analysis morning: {e}")

async def job_analysis_night(c: ContextTypes.DEFAULT_TYPE):
    # V7: تحلیل شبانه 20:00 + هشتگ + لینک گروه
    try:
        txt = AX.build_analysis_text("night", get_all_prices) if HAS_AX else "تحلیل امشب آماده نیست."
        try:
            if HAS_EX and EX:
                txt += f"\n\n{EX.TAGS['night_analysis']}" + group_footer_text()
        except Exception:
            pass
        await c.bot.send_message(CHANNEL_ID, txt[:4000])
        bump("analysis")
    except Exception as e: log.error(f"analysis night: {e}")

async def job_tip_noon(c: ContextTypes.DEFAULT_TYPE):
    # V7: نکته 60 ثانیه‌ای ساعت 13:00
    try:
        if HAS_EX and EX:
            txt = EX.build_tip_text() + group_footer_text()
        else:
            txt = "🎓 نکته امروز آماده نیست."
        await c.bot.send_message(CHANNEL_ID, txt[:4000])
        bump("tip")
    except Exception as e: log.error(f"tip: {e}")

async def job_duel_1930(c: ContextTypes.DEFAULT_TYPE):
    # V7: 19:30 چرخشی — دوئل / حدس قیمت / نظرسنجی کلاسیک (تعامل در گروه، خلاصه در کانال)
    try:
        seed = EX.today_seed() if (HAS_EX and EX) else 0
        mode = seed % 3  # 0 دوئل، 1 حدس، 2 کلاسیک
        target = GROUP_ID or CHANNEL_ID
        if mode == 0 and HAS_EX and EX:
            d = EX.build_duel(seed=seed)
            try:
                msg = await c.bot.send_poll(target, d["q"], d["opts"], is_anonymous=False)
                try:
                    polls = load_polls()
                    polls[str(msg.poll.id)] = {"type": "duel", "date": EX.date_fa()}
                    save_polls(polls)
                except Exception:
                    pass
            except Exception:
                await c.bot.send_poll(target, d["q"], d["opts"], is_anonymous=False)
            await c.bot.send_message(CHANNEL_ID, d["text"] + f"\n👇 رای‌گیری در گروه:\n{target}")
            bump("duel")
        elif mode == 1 and HAS_EX and EX:
            g = EX.build_guess(get_all_prices, seed=seed)
            if g:
                EX.save_guess_state({"answer": g["answer"], "model": g["model"], "year": g["year"], "date": EX.date_fa()})
                try:
                    correct_idx = -1
                    try:
                        correct_txt = fa(int(g["answer"]))
                        for ii, oo in enumerate(g["opts"]):
                            if oo == correct_txt:
                                correct_idx = ii
                                break
                    except Exception:
                        correct_idx = -1
                    msg2 = await c.bot.send_poll(target, g["q"], g["opts"], is_anonymous=False)
                    try:
                        polls2 = load_polls()
                        polls2[str(msg2.poll.id)] = {"type": "guess", "answer_index": int(correct_idx), "model": g.get("model",""), "date": EX.date_fa()}
                        save_polls(polls2)
                    except Exception:
                        pass
                except Exception:
                    await c.bot.send_poll(target, g["q"], g["opts"], is_anonymous=False)
                await c.bot.send_message(CHANNEL_ID, g["text"] + f"\n👇 حدس در گروه:\n{target}")
                bump("guess")
            else:
                raise RuntimeError("no guess")
        else:
            with open(BASE / "questions.json", encoding="utf-8") as f: qs = json.load(f)
            q = random.choice(qs)
            try:
                msg3 = await c.bot.send_poll(target, q["q"], q["opts"], is_anonymous=False)
                try:
                    polls3 = load_polls()
                    polls3[str(msg3.poll.id)] = {"type": "duel", "date": EX.date_fa() if HAS_EX and EX else ""}
                    save_polls(polls3)
                except Exception:
                    pass
            except Exception:
                await c.bot.send_poll(target, q["q"], q["opts"], is_anonymous=False)
            bump("poll")
    except Exception as e: log.error(f"duel1930: {e}")

async def job_guess_answer(c: ContextTypes.DEFAULT_TYPE):
    # V7: جواب حدس قیمت ساعت 22:00
    try:
        if not (HAS_EX and EX):
            return
        st = EX.load_guess_state()
        if not st:
            return
        txt = EX.build_guess_answer_text(st) or ""
        if not txt:
            return
        target = GROUP_ID or CHANNEL_ID
        await c.bot.send_message(target, txt[:4000])
        if target != CHANNEL_ID:
            await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("guess_answer")
    except Exception as e: log.error(f"guess_answer: {e}")

async def job_week_forecast(c: ContextTypes.DEFAULT_TYPE):
    # V7: شنبه 09:00 — پیش‌بینی هفته
    try:
        dollar = AX.fetch_dollar_toman() if HAS_AX else 0
        txt = EX.build_week_forecast(get_all_prices, dollar) if (HAS_EX and EX) else "پیش‌بینی هفته آماده نیست."
        await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("week_forecast")
    except Exception as e: log.error(f"week_forecast: {e}")

async def job_wed_compare(c: ContextTypes.DEFAULT_TYPE):
    # V7: چهارشنبه 17:00 — مقایسه تخصصی
    try:
        txt = EX.build_wed_compare(get_all_prices) if (HAS_EX and EX) else "مقایسه آماده نیست."
        await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("week_compare")
    except Exception as e: log.error(f"wed_compare: {e}")

async def job_thu_best(c: ContextTypes.DEFAULT_TYPE):
    try:
        try:
            con = db()
            rows = con.execute("SELECT model,year,price,city FROM ads ORDER BY id DESC LIMIT 3").fetchall()
            con.close()
        except Exception:
            rows = []
        cands = []
        for m, y, pr, ci in rows:
            try:
                cands.append({"model": m, "year": y, "price": int(pr), "city": ci})
            except Exception:
                continue
        if cands and HAS_GX and GX:
            vote = GX.build_best_vote(cands)
            if vote:
                target = GROUP_ID or CHANNEL_ID
                try:
                    msg = await c.bot.send_poll(target, vote["q"], vote["opts"], is_anonymous=False)
                    try:
                        polls = load_polls()
                        polls[str(msg.poll.id)] = {"type": "best", "date": GX.date_fa()}
                        save_polls(polls)
                    except Exception:
                        pass
                except Exception:
                    await c.bot.send_poll(target, vote["q"], vote["opts"], is_anonymous=False)
                await c.bot.send_message(CHANNEL_ID, vote["text"][:4000] + group_footer_text())
                bump("week_best")
                return
        txt = EX.build_thu_best() if (HAS_EX and EX) else "منتخب هفته آماده نیست."
        await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("week_best")
    except Exception as e: log.error(f"thu_best: {e}")

async def job_fri_summary(c: ContextTypes.DEFAULT_TYPE):
    try:
        try:
            con = db(); n_ads = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]; con.close()
        except Exception:
            n_ads = 0
        deals = find_hunt_deals(limit=10, hours=24*7)
        txt = EX.build_fri_summary(n_ads=n_ads, n_hunts=len(deals)) if (HAS_EX and EX) else "جمع‌بندی آماده نیست."
        try:
            top = get_league_top(3)
            if top and HAS_GX and GX:
                txt = txt + chr(10) + chr(10) + GX.format_league(top)
        except Exception:
            pass
        await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("week_summary")
    except Exception as e: log.error(f"fri_summary: {e}")

async def job_budget_card(c: ContextTypes.DEFAULT_TYPE):
    try:
        budgets = [1500, 2000, 3000, 5000]
        try:
            seed = GX.today_seed() if (HAS_GX and GX) else 0
        except Exception:
            seed = 0
        b = budgets[seed % len(budgets)]
        items = get_all_prices()
        if HAS_GX and GX:
            opts = GX.build_budget_options(items, b)
            if not opts:
                return
            import tempfile, os
            fd, out = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            try:
                GX.render_budget_card(b, opts, out)
                cap = "با " + fa(b) + " میلیون چی میشه خرید؟ کارت بودجه دیدبان" + group_footer_text()
                await c.bot.send_photo(CHANNEL_ID, open(out, "rb"), caption=cap[:1000])
                bump("budget_card")
            finally:
                try:
                    os.remove(out)
                except Exception:
                    pass
    except Exception as e: log.error(f"budget_card: {e}")

async def job_meme(c: ContextTypes.DEFAULT_TYPE):
    try:
        if HAS_GX and GX:
            txt = GX.build_meme() + group_footer_text()
        else:
            txt = "لبخند شنبه دیدبان"
        await c.bot.send_message(CHANNEL_ID, txt[:4000])
        bump("meme")
    except Exception as e: log.error(f"meme: {e}")

async def job_league_monday(c: ContextTypes.DEFAULT_TYPE):
    try:
        top = get_league_top(10)
        if HAS_GX and GX:
            txt = GX.format_league(top)
        else:
            txt = "لیگ دیدبان"
        await c.bot.send_message(CHANNEL_ID, txt[:4000] + group_footer_text())
        bump("league_weekly")
    except Exception as e: log.error(f"league: {e}")

async def job_news(c: ContextTypes.DEFAULT_TYPE):
    # نگه‌داشته شده برای سازگاری — استفاده نمی‌شود (جاش تحلیل می‌رود)
    try:
        import feedparser
        feed = feedparser.parse("https://www.isna.ir/rss")
        if not feed.entries: return
        e = feed.entries[0]
        await c.bot.send_message(CHANNEL_ID, f"🚨 خبر خودرو\n{e.title}\n👈 {e.link}")
    except Exception as e: log.error(f"news: {e}")

async def cmd_analysis(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/analysis — تحلیل همین لحظه"""
    try:
        slot = "morning"
        try:
            from datetime import datetime as _dt
            h = _dt.now(TEHRAN).hour if TEHRAN else 12
            slot = "morning" if h < 15 else "night"
        except Exception:
            pass
        txt = AX.build_analysis_text(slot, get_all_prices) if HAS_AX else "ماژول تحلیل نصب نیست."
        await u.message.reply_text(txt[:4000])
        bump("analysis_cmd")
    except Exception as e:
        await u.message.reply_text(f"خطا در تحلیل: {e}")

async def cmd_dollar(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/dollar — دلار لحظه‌ای + حال بازار"""
    try:
        d = AX.fetch_dollar_toman() if HAS_AX else 0
        if d:
            await u.message.reply_text(f"💵 دلار آزاد حدود {AX.fa(d)} تومان\n📌 مبنای ذهنی بازار خودرو امروز همینه — دلار بالا = فروشنده سفت.")
        else:
            await u.message.reply_text("💵 دلار لحظه‌ای در دسترس نیست — بازار نوسانیه، عجله نکن.")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_hunt(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/hunt — شکارهای زیرقیمت امروز"""
    try:
        deals = find_hunt_deals(limit=3, hours=72)
        if HAS_EX and EX:
            txt = EX.build_hunt_text(deals, max_n=3)
        else:
            txt = "شکار آماده نیست."
        await u.message.reply_text(txt[:4000] + group_footer_text())
        bump("hunt_cmd")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_tip(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/tip — نکته 60 ثانیه‌ای امروز"""
    try:
        txt = EX.build_tip_text() if (HAS_EX and EX) else "نکته آماده نیست."
        await u.message.reply_text(txt[:4000] + group_footer_text())
        bump("tip_cmd")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_duel(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/duel — دوئل امروز"""
    try:
        seed = EX.today_seed() if (HAS_EX and EX) else 0
        d = EX.build_duel(seed=seed)
        await u.message.reply_text(d["text"][:4000] + group_footer_text())
        bump("duel_cmd")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_guess(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/guess — حدس قیمت امروز"""
    try:
        g = EX.build_guess(get_all_prices, seed=EX.today_seed())
        if not g:
            await u.message.reply_text("حدس امروز آماده نیست.")
            return
        EX.save_guess_state({"answer": g["answer"], "model": g["model"], "year": g["year"], "date": EX.date_fa()})
        try:
            correct_idx2 = -1
            try:
                correct_txt2 = fa(int(g["answer"]))
                for ii2, oo2 in enumerate(g["opts"]):
                    if oo2 == correct_txt2:
                        correct_idx2 = ii2
                        break
            except Exception:
                correct_idx2 = -1
            msgg = await u.message.reply_poll(g["q"], g["opts"], is_anonymous=False)
            try:
                pollsg = load_polls()
                pollsg[str(msgg.poll.id)] = {"type": "guess", "answer_index": int(correct_idx2), "model": g.get("model",""), "date": EX.date_fa()}
                save_polls(pollsg)
            except Exception:
                pass
        except Exception:
            await u.message.reply_poll(g["q"], g["opts"], is_anonymous=False)
        await u.message.reply_text(g["text"][:2000] + group_footer_text())
        bump("guess_cmd")
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_program(u: Update, c: ContextTypes.DEFAULT_TYPE):
    """/program — برنامه روزانه و هفتگی کانال"""
    try:
        txt = EX.daily_program_text(GROUP_ID or CHANNEL_ID) if (HAS_EX and EX) else "برنامه آماده نیست."
        await u.message.reply_text(txt[:4000])
    except Exception as e:
        await u.message.reply_text(f"خطا: {e}")

async def cmd_watch(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        txt = " ".join(c.args) if c.args else ""
        if not txt:
            await u.message.reply_text("زنگوله شخصی: مدل و سقف قیمت را بفرست. مثال: /watch شاهین زیر 3200" + group_footer_text())
            return
        try:
            q, mp = GX.parse_watch_args("/watch " + txt)
        except Exception as e:
            await u.message.reply_text("خطا: " + str(e))
            return
        try:
            con = db()
            con.execute("INSERT INTO watches(user_id,query,max_price) VALUES(?,?,?)", (u.effective_user.id, q, int(mp)))
            con.commit()
            con.close()
        except Exception:
            pass
        try:
            ensure_score(u.effective_user.id, (u.effective_user.full_name or "")[:40])
        except Exception:
            pass
        await u.message.reply_text("زنگوله فعال شد: " + q + " زیر " + fa(mp) + " میلیون. هر آگهی زیر این عدد بیاید پیام میدم." + group_footer_text())
        bump("watch_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_unwatch(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        txt = " ".join(c.args) if c.args else ""
        try:
            con = db()
            if txt:
                con.execute("DELETE FROM watches WHERE user_id=? AND query LIKE ?", (u.effective_user.id, "%" + txt + "%"))
            else:
                con.execute("DELETE FROM watches WHERE user_id=?", (u.effective_user.id,))
            con.commit()
            con.close()
        except Exception:
            pass
        await u.message.reply_text("زنگوله‌ها پاک شد." + group_footer_text())
        bump("unwatch_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_mywatches(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        con = db()
        rows = con.execute("SELECT query,max_price FROM watches WHERE user_id=? ORDER BY id DESC LIMIT 10", (u.effective_user.id,)).fetchall()
        con.close()
        if not rows:
            await u.message.reply_text("هنوز زنگوله‌ای نداری. مثال: /watch شاهین زیر 3200" + group_footer_text())
            return
        lines = ["زنگوله‌های تو:"]
        for qq, mm in rows:
            lines.append(str(qq) + " زیر " + fa(mm))
        txt = chr(10).join(lines)
        await u.message.reply_text(txt[:4000] + group_footer_text())
        bump("mywatches_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_league(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        top = get_league_top(10)
        if HAS_GX and GX:
            txt = GX.format_league(top)
        else:
            txt = "لیگ دیدبان"
        await u.message.reply_text(txt[:4000] + group_footer_text())
        bump("league_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_invite(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        link = get_invite_link(u.effective_user.id)
        inv = get_invites_count(u.effective_user.id)
        if HAS_GX and GX:
            txt = GX.format_invite(link if link else str(CHANNEL_ID), inv, 5)
        else:
            txt = link if link else str(CHANNEL_ID)
        await u.message.reply_text(txt[:4000] + group_footer_text())
        bump("invite_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_trust(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        cnt = get_user_ads_count(u.effective_user.id)
        if HAS_GX and GX:
            txt = GX.trust_text(cnt)
        else:
            txt = str(cnt)
        msg = "وضعیت اعتماد تو: " + txt + chr(10) + "با 3 آگهی سالم نشان میگیری."
        await u.message.reply_text(msg[:4000] + group_footer_text())
        bump("trust_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def cmd_budget(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        arg = " ".join(c.args) if c.args else ""
        b = 2000
        if arg:
            digits = ""
            for ch in arg:
                if ch.isdigit():
                    digits = digits + ch
            if digits:
                b = int(digits)
                if b < 100:
                    b = b * 1
                if b > 100000:
                    b = b // 1000000
                if b < 500:
                    b = 2000
        items = get_all_prices()
        if HAS_GX and GX:
            opts = GX.build_budget_options(items, b)
            if not opts:
                await u.message.reply_text("بودجه‌ای پیدا نشد. مثال: /budget 2000" + group_footer_text())
                return
            import tempfile, os
            fd, out = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            try:
                GX.render_budget_card(b, opts, out)
                cap = "با " + fa(b) + " میلیون چی میشه خرید؟" + chr(10) + "کارت بودجه دیدبان" + group_footer_text()
                await u.message.reply_photo(open(out, "rb"), caption=cap[:1000])
            finally:
                try:
                    os.remove(out)
                except Exception:
                    pass
        else:
            await u.message.reply_text("کارت بودجه آماده نیست.")
        bump("budget_cmd")
    except Exception as e:
        await u.message.reply_text("خطا: " + str(e))

async def on_poll_answer(u: Update, c: ContextTypes.DEFAULT_TYPE):
    try:
        pa = u.poll_answer
        if not pa:
            return
        uid = pa.user_id
        pid = str(pa.poll_id)
        oids = list(pa.option_ids or [])
        if not oids:
            return
        polls = load_polls()
        info = polls.get(pid)
        if not info:
            return
        typ = info.get("type", "")
        try:
            nm = ""
            try:
                nm = (u.effective_user.full_name or "")[:40]
            except Exception:
                nm = ""
            ensure_score(int(uid), nm)
        except Exception:
            pass
        if typ == "guess":
            try:
                correct = int(info.get("answer_index", -1))
            except Exception:
                correct = -1
            if oids[0] == correct:
                add_points(int(uid), 10, "", "guess_ok")
            else:
                add_points(int(uid), 1, "", "")
        elif typ == "duel":
            add_points(int(uid), 2, "", "duels")
        elif typ == "best":
            add_points(int(uid), 2, "", "duels")
        else:
            add_points(int(uid), 1, "", "")
    except Exception as e:
        log.warning("poll answer failed")

async def job_poll(c: ContextTypes.DEFAULT_TYPE):
    try:
        with open(BASE / "questions.json", encoding="utf-8") as f: qs = json.load(f)
        q = random.choice(qs)
        target = GROUP_ID or CHANNEL_ID
        await c.bot.send_poll(target, q["q"], q["opts"], is_anonymous=False)
    except Exception as e: log.error(f"poll: {e}")

async def job_finance_morning(c: ContextTypes.DEFAULT_TYPE):
    # V12: طلا/دلار/یورو/سکه — ظهر بلافاصله بعد اعلام رسمی (۱۲:۱۵)
    try:
        if not (HAS_FIN and FIN):
            return
        import asyncio
        loop = asyncio.get_running_loop()
        d = await loop.run_in_executor(None, FIN.fetch_finance)
        if not d or not (d.get("dollar") or d.get("gold18")):
            log.warning("finance morning empty")
            return
        txt = FIN.build_finance_text(d, "ظهر — بلافاصله بعد اعلام رسمی ⏰") + "\n\n#طلا_ارز_ظهر" + group_footer_text()
        for _ch in split_long(txt):
            await c.bot.send_message(CHANNEL_ID, _ch[:4000])
        bump("finance")
    except Exception as e:
        log.error(f"finance morning: {e}")

async def job_finance_night(c: ContextTypes.DEFAULT_TYPE):
    # V12: طلا/دلار/یورو/سکه — شب (۲۱:۳۰)
    try:
        if not (HAS_FIN and FIN):
            return
        import asyncio
        loop = asyncio.get_running_loop()
        d = await loop.run_in_executor(None, FIN.fetch_finance)
        if not d or not (d.get("dollar") or d.get("gold18")):
            return
        txt = FIN.build_finance_text(d, "شب 🌙") + "\n\n#طلا_ارز_شب" + group_footer_text()
        for _ch in split_long(txt):
            await c.bot.send_message(CHANNEL_ID, _ch[:4000])
        bump("finance_night")
    except Exception as e:
        log.error(f"finance night: {e}")

async def job_carnews(c: ContextTypes.DEFAULT_TYPE):
    # V12: روزی ۵ خبر خودرویی (فقط خودرو/اقتصاد خودرو)
    try:
        if not (HAS_CN and CN):
            return
        import asyncio
        loop = asyncio.get_running_loop()
        items = await loop.run_in_executor(None, lambda: CN.fetch_car_news(limit=1))
        if not items:
            return
        txt = CN.build_news_one(items[0]) + group_footer_text()
        await c.bot.send_message(CHANNEL_ID, txt[:3800])
        bump("carnews")
    except Exception as e:
        log.error(f"carnews: {e}")

async def job_bot_promo(c: ContextTypes.DEFAULT_TYPE):
    # V12: معرفی ربات تو کانال تا بیننده گیج نشود (بیو + لینک مستقیم)
    try:
        txt = bot_promo_text() + group_footer_text()
        await c.bot.send_message(CHANNEL_ID, txt[:3500])
        bump("bot_promo")
    except Exception as e:
        log.error(f"bot_promo: {e}")

async def job_stats(c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID:
        try:
            con = db(); n = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]; con.close()
            await c.bot.send_message(ADMIN_ID, f"📊 کل آگهی‌ها تا امروز: {n}\nقیمت: {get_prices_updated_str()}")
        except Exception: pass

def keep_alive():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    port = int(os.getenv("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers()
            self.wfile.write(b"bot is alive v12")
        def log_message(self, *a): pass
    try:
        HTTPServer(("0.0.0.0", port), H).serve_forever()
    except Exception as e:
        print("keep_alive:", e)

def main():
    import asyncio, threading
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    migrate_from_json()
    def _bg():
        try:
            if is_prices_stale(12):
                n = refresh_prices(force=False)
                log.info(f"startup refresh: {n}")
        except Exception as e:
            log.error(f"startup refresh: {e}")
    threading.Thread(target=_bg, daemon=True).start()
    threading.Thread(target=keep_alive, daemon=True).start()
    print(f"CHECK ENV | CHANNEL={CHANNEL_ID} | GROUP={GROUP_ID} | ADMIN={'set' if ADMIN_ID else 'NOT-SET'} | BOT_USERNAME={BOT_USERNAME or 'NOT-SET'} | TOKEN={'set('+str(len(BOT_TOKEN))+' chars)' if BOT_TOKEN else 'MISSING!'}", flush=True)
    if not BOT_TOKEN:
        print("BOT_TOKEN missing - set it in Render Environment", flush=True)
        raise SystemExit("BOT_TOKEN missing - set it in Render Environment")
    app = Application.builder().token(BOT_TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(entry_menu, pattern="^(sell|search|price|finance|news|bot|hunt|tip|duel|program|watch|league|invite|budget)$"),
                      CommandHandler("start", start),
                      CommandHandler("sell", cmd_sell),
                      CommandHandler("search", cmd_search)],
        states={MODEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_model)],
                YEAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_year)],
                COLOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_color)],
                KM: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_km)],
                TECH: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_tech)],
                INSUR: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_insur)],
                DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_desc)],
                PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_price)],
                CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_city)],
                PHOTOS: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, s_photos)],
                CONTACT: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_contact)],
                CONFIRM: [CallbackQueryHandler(s_confirm, pattern="^(ok|no)$")],
                SEARCH: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_search)]},
        fallbacks=[CommandHandler("cancel", cancel)],
        per_message=False)
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("price", cmd_price))
    app.add_handler(CommandHandler("analysis", cmd_analysis))
    app.add_handler(CommandHandler("dollar", cmd_dollar))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("update_prices", cmd_update_prices))
    app.add_handler(CommandHandler("listprices", cmd_listprices))
    app.add_handler(CommandHandler("setprice", cmd_setprice))
    app.add_handler(CommandHandler("delprice", cmd_delprice))
    app.add_handler(CommandHandler("hunt", cmd_hunt))
    app.add_handler(CommandHandler("tip", cmd_tip))
    app.add_handler(CommandHandler("duel", cmd_duel))
    app.add_handler(CommandHandler("guess", cmd_guess))
    app.add_handler(CommandHandler("program", cmd_program))
    app.add_handler(CommandHandler("week", cmd_program))
    app.add_handler(CommandHandler("watch", cmd_watch))
    app.add_handler(CommandHandler("unwatch", cmd_unwatch))
    app.add_handler(CommandHandler("mywatches", cmd_mywatches))
    app.add_handler(CommandHandler("watches", cmd_mywatches))
    app.add_handler(CommandHandler("league", cmd_league))
    app.add_handler(CommandHandler("invite", cmd_invite))
    app.add_handler(CommandHandler("trust", cmd_trust))
    app.add_handler(CommandHandler("budget", cmd_budget))
    app.add_handler(CommandHandler("region", cmd_region))
    app.add_handler(CommandHandler("north", cmd_region))
    app.add_handler(CommandHandler("setregion", cmd_setregion))
    app.add_handler(CommandHandler("listregion", cmd_listregion))
    app.add_handler(CommandHandler("delregion", cmd_delregion))
    app.add_handler(CommandHandler("bot", cmd_bot))
    app.add_handler(CommandHandler("tela", cmd_finance))
    app.add_handler(CommandHandler("arz", cmd_finance))
    app.add_handler(CommandHandler("tala", cmd_finance))
    app.add_handler(CommandHandler("finance", cmd_finance))
    app.add_handler(CommandHandler("gold", cmd_finance))
    app.add_handler(CommandHandler("news", cmd_news))
    app.add_handler(CommandHandler("khabar", cmd_news))
    app.add_handler(PollAnswerHandler(on_poll_answer))
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(report_cb, pattern="^report_"))
    jq = app.job_queue
    if jq is None:
        log.error("job_queue is None! APScheduler missing. continuing without scheduler...")
    def _safe_daily(fn, tm, **kw):
        try:
            if jq is None:
                log.warning(f"skip schedule {getattr(fn,'__name__',str(fn))} (no job_queue)")
                return
            jq.run_daily(fn, time=tm, **kw)
        except Exception as e:
            log.error(f"schedule {getattr(fn,'__name__',str(fn))} failed: {e}")
    _safe_daily(job_analysis_morning, dtime(8, 30, tzinfo=TEHRAN), name="analysis_morning")
    _safe_daily(job_week_forecast, dtime(9, 0, tzinfo=TEHRAN), days=(5,), name="week_forecast")
    _safe_daily(job_price_morning, dtime(11, 45, tzinfo=TEHRAN), name="price_morning")
    _safe_daily(job_tip_noon, dtime(13, 0, tzinfo=TEHRAN), name="tip_noon")
    _safe_daily(job_wed_compare, dtime(17, 0, tzinfo=TEHRAN), days=(2,), name="wed_compare")
    _safe_daily(job_thu_best, dtime(18, 0, tzinfo=TEHRAN), days=(3,), name="thu_best")
    _safe_daily(job_fri_summary, dtime(18, 30, tzinfo=TEHRAN), days=(4,), name="fri_summary")
    _safe_daily(job_duel_1930, dtime(19, 30, tzinfo=TEHRAN), name="duel_1930")
    _safe_daily(job_analysis_night, dtime(20, 0, tzinfo=TEHRAN), name="analysis_night")
    _safe_daily(job_price_night, dtime(21, 0, tzinfo=TEHRAN), name="price_night")
    _safe_daily(job_guess_answer, dtime(22, 0, tzinfo=TEHRAN), name="guess_answer")
    _safe_daily(job_stats, dtime(23, 0, tzinfo=TEHRAN), name="stats")
    _safe_daily(job_meme, dtime(12, 0, tzinfo=TEHRAN), days=(5,), name="meme_sat")
    _safe_daily(job_budget_card, dtime(18, 0, tzinfo=TEHRAN), days=(1,), name="budget_tue")
    _safe_daily(job_league_monday, dtime(9, 0, tzinfo=TEHRAN), days=(0,), name="league_mon")
    # --- V12: طلا/ارز ظهر+شب ---
    _safe_daily(job_finance_morning, dtime(12, 15, tzinfo=TEHRAN), name="finance_morning")
    _safe_daily(job_finance_night, dtime(21, 30, tzinfo=TEHRAN), name="finance_night")
    # --- V12: روزی ۵ خبر خودرویی (فقط خودرو/اقتصاد خودرو) ---
    _safe_daily(job_carnews, dtime(10, 0, tzinfo=TEHRAN), name="carnews_1")
    _safe_daily(job_carnews, dtime(12, 30, tzinfo=TEHRAN), name="carnews_2")
    _safe_daily(job_carnews, dtime(15, 0, tzinfo=TEHRAN), name="carnews_3")
    _safe_daily(job_carnews, dtime(17, 30, tzinfo=TEHRAN), name="carnews_4")
    _safe_daily(job_carnews, dtime(19, 0, tzinfo=TEHRAN), name="carnews_5")
    # --- V12: معرفی ربات تو کانال (رفع گیجی بیننده) ---
    _safe_daily(job_bot_promo, dtime(9, 0, tzinfo=TEHRAN), name="bot_promo_morning")
    _safe_daily(job_bot_promo, dtime(18, 0, tzinfo=TEHRAN), name="bot_promo_evening")
    async def _on_error(u, c):
        try:
            log.error(f"telegram error: {c.error}")
        except Exception:
            pass
    try:
        app.add_error_handler(_on_error)
    except Exception:
        pass
    print("ربات v13 FIXED روشن شد", flush=True)
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()