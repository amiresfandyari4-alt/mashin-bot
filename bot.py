#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ربات خرید فروش ماشین — نسخه ۲: قیمت روزی ۲ بار + ارزش خرید زیر هر آگهی"""
import os, json, sqlite3, logging, random
from datetime import time as dtime
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
BASE = Path(__file__).parent
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import (Application, CommandHandler, MessageHandler,
    ConversationHandler, CallbackQueryHandler, ContextTypes, filters)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@AgahiMashin")
GROUP_ID = os.getenv("GROUP_ID", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
TEHRAN = ZoneInfo("Asia/Tehran")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("mashin-bot")

MODEL, YEAR, COLOR, KM, TECH, PRICE, CITY, PHOTOS, CONTACT, CONFIRM, SEARCH = range(11)
FORBIDDEN = ["حواله", "سرمایه‌گذاری", "سرمایه گذاری", "دایرکت", "بدون سند"]
DB = "ads.db"

def db():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS ads(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, model TEXT, year TEXT,
      color TEXT, km TEXT, tech TEXT, price INTEGER, city TEXT, contact TEXT,
      date DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("CREATE TABLE IF NOT EXISTS reports(msg_id INTEGER PRIMARY KEY, count INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY, val INTEGER DEFAULT 0)")
    return c

def bump(key):
    c = db(); c.execute("INSERT OR IGNORE INTO stats(key,val) VALUES(?,0)", (key,))
    c.execute("UPDATE stats SET val=val+1 WHERE key=?", (key,)); c.commit(); c.close()

def price_band(p: int) -> str:
    if p < 300: return "زیر300میلیون"
    if p < 500: return "300تا500میلیون"
    if p < 800: return "500تا800میلیون"
    return "بالای800میلیون"

def fa(n):
    try: s = f"{int(n):,}".replace(",", "٬")
    except: return str(n)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

# ---------- قیمت کارخانه / بازار ----------
def load_prices():
    try:
        with open(BASE / "prices.json", encoding="utf-8") as f:
            return json.load(f).get("items", [])
    except: return []

_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
def norm(s: str) -> str:
    return str(s).translate(_DIG)

def find_info(model_text: str):
    items = load_prices()
    mt = norm(model_text)
    best = None
    for it in items:
        key = norm((it.get("key") or "").strip())
        if key and key in mt:
            if best is None or len(key) > len(norm(best.get("key",""))):
                best = it
    return best

def value_line(price: int, model: str) -> str:
    info = find_info(model)
    if not info or not info.get("market"):
        return "⚖️ ارزش خرید: نامشخص — مدل تو لیست قیمت امروز نیست"
    try: m = int(info.get("market") or 0)
    except: return "⚖️ ارزش خرید: نامشخص"
    try: f = int(info.get("factory") or 0)
    except: f = 0
    if m <= 0:
        return "⚖️ ارزش خرید: نامشخص"
    diff_m = round((price - m) / m * 100)
    if price <= m * 0.97:
        verdict = f"✅ ارزش خرید عالی — {fa(abs(diff_m))}٪ زیر بازار"
    elif price <= m * 1.03:
        verdict = f"🟢 قیمت منصفانه — حدود بازار"
    elif price <= m * 1.10:
        verdict = f"🟡 متوسط — {fa(diff_m)}٪ بالای بازار، چانه بزن"
    else:
        verdict = f"🔴 گرونه — {fa(diff_m)}٪ بالای بازار"
    if f > 0:
        diff_f = round((price - f) / f * 100)
        sign = "+" if diff_f >= 0 else ""
        return f"{verdict}\n🏭 کارخانه {fa(f)} | بازار {fa(m)} ({sign}{fa(abs(diff_f))}٪ با کارخانه)"
    return f"{verdict}\n🛒 قیمت بازار امروز: {fa(m)}"

def ad_text(d):
    tag = f"#{str(d['model']).replace(' ','')}"
    v = value_line(int(d['price']), str(d['model']))
    t = (f"🚗 {d['model']} | {d['year']}\n"
         f"💰 {fa(d['price'])} میلیون تومان\n"
         f"🛣 {d['km']} هزارتا | 🎨 {d['color']} | 📍 {d['city']}\n"
         f"🔧 {d['tech']}\n"
         f"{v}\n"
         f"📞 {d['contact']}\n\n"
         f"{tag} #مدل{d['year']} #{d['city']} #{price_band(int(d['price']))}")
    return t[:950]

MAIN_KB = InlineKeyboardMarkup([
    [InlineKeyboardButton("📩 ثبت آگهی فروش", callback_data="sell")],
    [InlineKeyboardButton("🔍 جست‌وجوی ماشین", callback_data="search")],
])

async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text(
        "🚗 به ربات خرید فروش ماشین خوش اومدی\n\n"
        "📩 ثبت آگهی رایگان (خودکار تو کانال میره)\n"
        "🔍 جست‌وجو بین آگهی‌ها\n\nیکی رو انتخاب کن:",
        reply_markup=MAIN_KB)

async def entry_menu(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    if q.data == "sell":
        c.user_data.clear(); c.user_data["photos"] = []
        await q.message.reply_text("مدل ماشین چیه؟\nمثلا: شاهین G ، ۲۰۶ تیپ ۲\n(لغو: /cancel)")
        return MODEL
    else:
        await q.message.reply_text("🔍 مدل یا شهر رو بنویس (مثلا: شاهین یا تهران)\n(لغو: /cancel)")
        return SEARCH

async def cmd_sell(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data.clear(); c.user_data["photos"] = []
    await u.message.reply_text("مدل ماشین؟ (لغو: /cancel)")
    return MODEL

async def cmd_search(u: Update, c: ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text("🔍 چی می‌خوای؟ بنویس:")
    return SEARCH

async def s_model(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ مجاز نیست. دوباره بنویس:"); return MODEL
    c.user_data["model"] = t
    await u.message.reply_text("سال تولید؟ (مثلا 1402)"); return YEAR

async def s_year(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    for a, b in [("۰","0"),("۱","1"),("۲","2"),("۳","3"),("۴","4"),("۵","5"),("۶","6"),("۷","7"),("۸","8"),("۹","9")]:
        t = t.replace(a, b)
    if not t.isdigit() or not (1370 <= int(t) <= 1405):
        await u.message.reply_text("سال درست نیست. مثلا 1401:"); return YEAR
    c.user_data["year"] = t
    await u.message.reply_text("رنگ؟"); return COLOR

async def s_color(u: Update, c: ContextTypes.DEFAULT_TYPE):
    c.user_data["color"] = u.message.text.strip()
    await u.message.reply_text("کارکرد چند هزارتا؟ فقط عدد (مثلا 80)"); return KM

async def s_km(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if not t.isdigit(): await u.message.reply_text("فقط عدد (مثلا 80):"); return KM
    c.user_data["km"] = t
    await u.message.reply_text("وضعیت فنی و بدنه؟ (مثلا: موتور سالم، بدون رنگ)"); return TECH

async def s_tech(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if any(w in t for w in FORBIDDEN):
        await u.message.reply_text("❌ کلمه غیرمجاز. ساده بنویس:"); return TECH
    c.user_data["tech"] = t
    await u.message.reply_text("قیمت به میلیون؟ فقط عدد (مثلا 450). «توافقی» قبول نیست."); return PRICE

async def s_price(u: Update, c: ContextTypes.DEFAULT_TYPE):
    t = u.message.text.strip()
    if not t.isdigit() or int(t) < 10:
        await u.message.reply_text("قیمت باید عدد باشه (مثلا 450):"); return PRICE
    c.user_data["price"] = int(t)
    await u.message.reply_text("شهر؟"); return CITY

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
    d = c.user_data
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ تایید و انتشار", callback_data="ok"),
                                InlineKeyboardButton("❌ انصراف", callback_data="no")]])
    await u.message.reply_text("پیش‌نمایش:\n\n" + ad_text(d), reply_markup=kb)
    if d["photos"]:
        await u.message.reply_photo(d["photos"][0], caption="عکس اول 👆")
    return CONFIRM

async def s_confirm(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    if q.data == "no":
        await q.message.reply_text("لغو شد. /start"); return ConversationHandler.END
    d = c.user_data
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
            await c.bot.send_message(CHANNEL_ID, f"☝️ {d['model']} | {fa(d['price'])} میلیون | 📞 {d['contact']}",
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
    con.execute("INSERT INTO ads(user_id,model,year,color,km,tech,price,city,contact) VALUES(?,?,?,?,?,?,?,?,?)",
        (q.from_user.id, d["model"], d["year"], d["color"], d["km"], d["tech"], d["price"], d["city"], d["contact"]))
    con.commit(); con.close(); bump("ads")
    await q.message.reply_text("✅ رفت تو کانال! /start")
    if ADMIN_ID:
        try: await c.bot.send_message(ADMIN_ID, f"📝 آگهی جدید:\n{ad_text(d)}")
        except: pass
    return ConversationHandler.END

async def s_search(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.message.text.strip()
    con = db()
    rows = con.execute("SELECT model,year,price,city,tech,contact FROM ads WHERE model LIKE ? OR city LIKE ? ORDER BY id DESC LIMIT 5",
        (f"%{q}%", f"%{q}%")).fetchall(); con.close()
    if not rows:
        await u.message.reply_text("چیزی پیدا نشد. /start"); return ConversationHandler.END
    out = "🔍 نتایج:\n\n"
    for m, y, p, ci, t, co in rows:
        v = value_line(int(p), m).split("\n")[0]
        out += f"🚗 {m} • {y}\n💰 {fa(p)} میلیون • 📍 {ci}\n{v}\n📞 {co}\n\n"
    await u.message.reply_text(out)
    return ConversationHandler.END

async def report_cb(u: Update, c: ContextTypes.DEFAULT_TYPE):
    q = u.callback_query; await q.answer()
    try: mid = int(q.data.split("_")[1])
    except: await q.answer("ثبت شد", show_alert=True); return
    if mid == 0: await q.answer("گزارش ثبت شد 🙏", show_alert=True); return
    con = db()
    con.execute("INSERT OR IGNORE INTO reports(msg_id,count) VALUES(?,0)", (mid,))
    con.execute("UPDATE reports SET count=count+1 WHERE msg_id=?", (mid,))
    n = con.execute("SELECT count FROM reports WHERE msg_id=?", (mid,)).fetchone()[0]
    con.commit(); con.close()
    if n >= 3:
        try: await c.bot.delete_message(CHANNEL_ID, mid)
        except: pass
        if ADMIN_ID:
            try: await c.bot.send_message(ADMIN_ID, f"🚨 پست {mid} با ۳ گزارش پاک شد.")
            except: pass
        await q.answer("پست حذف شد.", show_alert=True)
    else:
        await q.answer(f"گزارش ثبت شد ({n}/۳)", show_alert=True)

async def cancel(u: Update, c: ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text("لغو شد. /start")
    return ConversationHandler.END

async def cmd_stats(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and u.effective_user.id != ADMIN_ID: return
    con = db(); n = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]; con.close()
    await u.message.reply_text(f"کل آگهی‌ها: {n}")

# ---------- لیست قیمت روزی ۲ بار ----------
def build_price_text(label: str) -> str:
    items = load_prices()
    lines = [f"💰 قیمت روز ماشین — {label}"]
    if not items:
        return "💰 قیمت امروز هنوز ثبت نشده."
    for it in items[:15]:
        name = it.get("model", "?")
        try: f = int(it.get("factory", 0) or 0)
        except: f = 0
        try: mk = int(it.get("market", 0) or 0)
        except: mk = 0
        if f > 0 and mk > 0:
            hobab = round((mk - f) / f * 100)
            lines.append(f"• {name}\n  🏭 {fa(f)} | 🛒 {fa(mk)} (حباب {fa(hobab)}٪)")
        elif mk > 0:
            lines.append(f"• {name}\n  🛒 بازار {fa(mk)}")
        else:
            lines.append(f"• {name}: {it.get('price','؟')}")
    lines.append("\n⚠️ کارخانه / بازار حدودیه. زیر هر آگهی هم ارزش خریدش نوشته میشه.")
    return "\n".join(lines)

async def job_price_morning(c: ContextTypes.DEFAULT_TYPE):
    try:
        await c.bot.send_message(CHANNEL_ID, build_price_text("صبح ☀️")); bump("price")
    except Exception as e: log.error(f"price morning: {e}")

async def job_price_night(c: ContextTypes.DEFAULT_TYPE):
    try:
        await c.bot.send_message(CHANNEL_ID, build_price_text("شب 🌙")); bump("price")
    except Exception as e: log.error(f"price night: {e}")

async def job_news(c: ContextTypes.DEFAULT_TYPE):
    try:
        import feedparser
        feed = feedparser.parse("https://www.isna.ir/rss")
        if not feed.entries: return
        e = feed.entries[0]
        await c.bot.send_message(CHANNEL_ID, f"🚨 خبر خودرو\n{e.title}\n👈 {e.link}")
    except Exception as e: log.error(f"news: {e}")

async def job_poll(c: ContextTypes.DEFAULT_TYPE):
    try:
        with open(BASE / "questions.json", encoding="utf-8") as f: qs = json.load(f)
        q = random.choice(qs)
        target = GROUP_ID or CHANNEL_ID
        await c.bot.send_poll(target, q["q"], q["opts"], is_anonymous=False)
    except Exception as e: log.error(f"poll: {e}")

async def job_stats(c: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID:
        try:
            con = db(); n = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]; con.close()
            await c.bot.send_message(ADMIN_ID, f"📊 کل آگهی‌ها تا امروز: {n}")
        except: pass

def keep_alive():
    """برای هاست رایگان: یه وب‌سرور کوچیک تا UptimeRobot بیدارش نگه داره"""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    port = int(os.getenv("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers()
            self.wfile.write(b"bot is alive")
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
    threading.Thread(target=keep_alive, daemon=True).start()
    if not BOT_TOKEN: raise SystemExit("اول BOT_TOKEN را در .env بگذار")
    app = Application.builder().token(BOT_TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(entry_menu, pattern="^(sell|search)$"),
                      CommandHandler("sell", cmd_sell),
                      CommandHandler("search", cmd_search)],
        states={MODEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_model)],
                YEAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_year)],
                COLOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_color)],
                KM: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_km)],
                TECH: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_tech)],
                PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_price)],
                CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_city)],
                PHOTOS: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, s_photos)],
                CONTACT: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_contact)],
                CONFIRM: [CallbackQueryHandler(s_confirm, pattern="^(ok|no)$")],
                SEARCH: [MessageHandler(filters.TEXT & ~filters.COMMAND, s_search)]},
        fallbacks=[CommandHandler("cancel", cancel)],
        per_message=False)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(report_cb, pattern="^report_"))
    jq = app.job_queue
    jq.run_daily(job_price_morning, time=dtime(9, 0, tzinfo=TEHRAN), name="price_morning")
    jq.run_daily(job_price_night, time=dtime(21, 0, tzinfo=TEHRAN), name="price_night")
    jq.run_daily(job_news, time=dtime(12, 0, tzinfo=TEHRAN), name="news1")
    jq.run_daily(job_news, time=dtime(18, 0, tzinfo=TEHRAN), name="news2")
    jq.run_daily(job_poll, time=dtime(20, 0, tzinfo=TEHRAN), name="poll")
    jq.run_daily(job_stats, time=dtime(23, 0, tzinfo=TEHRAN), name="stats")
    print("ربات روشن شد")
    app.run_polling()

if __name__ == "__main__":
    main()
