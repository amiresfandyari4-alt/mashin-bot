#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""رشد V8 — دیدبان آگهی‌ماشین: زنگوله، لیگ، دعوت، قفل شکار، اعتماد، کارت، مدرک اجتماعی"""
import re
from datetime import datetime
from pathlib import Path
try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN = None

_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def fa(n):
    try:
        s = f"{int(n):,}".replace(",", "٬")
    except Exception:
        return str(n)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

def today_seed():
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN) if TEHRAN else jdatetime.datetime.now()
        return jd.year*372 + jd.month*31 + jd.day + jd.weekday()*13
    except Exception:
        return datetime.now().toordinal()

def date_fa():
    try:
        import jdatetime
        jd = jdatetime.datetime.now(TEHRAN) if TEHRAN else jdatetime.datetime.now()
        months = ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند']
        days = ["شنبه","یکشنبه","دوشنبه","سه‌شنبه","چهارشنبه","پنجشنبه","جمعه"]
        return f"{days[jd.weekday()]} {jd.day} {months[jd.month-1]}"
    except Exception:
        return ""

# ---------- ۱) زنگوله ----------
def parse_watch_args(text: str):
    t = (text or "").translate(_DIG)
    t = t.replace("ي","ی").replace("ك","ک")
    nums = re.findall(r"\d+", t)
    if not nums:
        raise ValueError("عدد پیدا نشد. مثال: /watch شاهین زیر 3200")
    max_price = int(nums[-1])
    if max_price < 50:
        raise ValueError("عدد باید به میلیون باشد. مثال: 3200")
    if max_price > 100000:
        max_price = max_price // 1000000 if max_price > 1000000 else max_price
    q = t
    q = re.sub(r"^/watch\s*", "", q)
    q = q.replace(str(nums[-1]), " ")
    for w in ["زیر","کمتر","تا","<","حداکثر","میلیون","تومان"]:
        q = q.replace(w, " ")
    q = re.sub(r"\s+", " ", q).strip()
    if len(q) < 2:
        raise ValueError("مدل را هم بنویس. مثال: /watch شاهین زیر 3200")
    return q, max_price

def group_url(group_id: str):
    g = (group_id or "").strip()
    if not g:
        return ""
    if g.startswith("http"):
        return g
    if g.startswith("@"):
        return "https://t.me/" + g[1:]
    return g

# ---------- ۴) تیزر شکار (قفل) ----------
def build_hunt_teaser(deals):
    if not deals:
        return ""
    d = deals[0]
    try:
        pct = abs(int(d.get("below_pct", 0)))
    except Exception:
        pct = 0
    return (
        f"🏆 شکار امشب دیدبان لو رفت!\n#شکار_دیدبان\n\n"
        f"🥇 {d.get('model','')} {d.get('year','')} — ✅ حدود {fa(pct)}٪ زیر قیمت منصفانه\n"
        f"📍 {d.get('city','')} | 🛣 {d.get('km','')} هزارتا\n\n"
        f"🔒 شماره تماس و جزئیات کامل فقط در گروه است.\n"
        f"👇 برای دیدن بزن روی دکمه زیر و عضو گروه شو."
    )

# ---------- ۶) میم شنبه ----------
MEMES = [
    "فروشنده: «در حد صفر... فقط ۲۰۰ هزارتا کار کرده!» 😅",
    "«بدون رنگ» یعنی: سپر جلو تعویض، دو تا در رنگ! 😂",
    "مشتری: فقط ۵۰ میلیون تخفیف؟ فروشنده: داداش ضرر می‌کنم! (حباب ۴۰٪ 😎)",
    "«فروشی فوری به‌خاطر مهاجرت» — ۶ ماهه هر روز فوریه! ✈️",
    "کیلومتر ۸۰ هزار؟ پدال گاز داد می‌زند ۳۰۰ هزار! 😅",
    "«ماشین خوابیده» — ۳ سال زیر آفتاب خوابیده! ☀️",
    "قولنامه بدون کارشناسی = قرعه‌کشی با جایزه ضرر! 🎰",
    "دلار بالا رفت: فروشنده‌ها غیب شدند! دلار پایین آمد: خریدارها غیب شدند! 👻",
    "«تک‌برگ سند» ولی ۴ تا قولنامه دست‌نویس! 📄",
    "شنبه‌ها همه می‌خرند، پنجشنبه‌ها همه می‌فروشند! 📊",
]
def build_meme(seed=None):
    s = today_seed() if seed is None else seed
    m = MEMES[s % len(MEMES)]
    return (f"😂 لبخند شنبه دیدبان | {date_fa()}\n#طنز_بازار\n\n{m}\n\n"
            f"✦ جدی‌اش در #قیمت_۱۱ و #تحلیل_شبانه است. فوروارد کن بخندیم 😄")

# ---------- ۶) کارت بودجه ----------
def build_budget_options(items, budget):
    try:
        b = int(budget)
    except Exception:
        return []
    cands = [x for x in items if (x.get("market") or 0) > 0]
    near = [x for x in cands if b*0.7 <= x["market"] <= b*1.25]
    near = sorted(near, key=lambda z: abs(z["market"]-b))[:12]
    # تنوع: یکی ایرانی، یکی مونتاژی، یکی خارجی اگر ممکن
    out, seen = [], set()
    for x in near:
        k = (x.get("model","") or "")[:6]
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
        if len(out) >= 4:
            break
    return out

def _fa_shape(s):
    return s

def render_budget_card(budget, options, out_path):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1350
    bg = Image.new("RGB", (W, H), (18, 24, 38))
    dr = ImageDraw.Draw(bg)
    # قاب
    dr.rounded_rectangle([24,24,W-24,H-24], radius=36, outline=(255,193,7), width=6)
    fr = "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Regular.ttf"
    fb = "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf"
    try:
        f_title = ImageFont.truetype(fb, 62)
        f_big = ImageFont.truetype(fb, 54)
        f_mid = ImageFont.truetype(fr, 42)
        f_small = ImageFont.truetype(fr, 36)
    except Exception:
        f_title = ImageFont.load_default(); f_big = f_title; f_mid = f_title; f_small = f_title
    def ct(y, txt, font, fill=(255,255,255)):
        bb = dr.textbbox((0,0), txt, font=font, direction="rtl", language="fa")
        dr.text(((W-(bb[2]-bb[0]))/2, y), txt, font=font, fill=fill, direction="rtl", language="fa")
    ct(80, f"با {fa(budget)} میلیون چی میشه خرید؟", f_title, (255,193,7))
    ct(170, date_fa(), f_small, (170,180,200))
    y = 270
    for x in options[:4]:
        nm = x.get("model","")[:28]
        mk = int(x.get("market") or 0)
        fc = int(x.get("factory") or 0)
        gap = f"{fa(round((mk-fc)/fc*100))}٪ حباب" if fc>0 else "بازار آزاد"
        dr.rounded_rectangle([60,y,W-60,y+210], radius=24, fill=(28,36,56))
        dr.text((W-90, y+20), nm, font=f_mid, fill=(255,255,255), anchor="ra", direction="rtl", language="fa")
        dr.text((W-90, y+80), f"{fa(mk)} میلیون", font=f_big, fill=(255,193,7), anchor="ra", direction="rtl", language="fa")
        dr.text((W-90, y+140), gap, font=f_small, fill=(150,200,160), anchor="ra", direction="rtl", language="fa")
        y += 240
    ct(y-15, "دیدبان آگهی‌ماشین | #کارت_بودجه", f_small, (255,193,7))
    ct(y+25, "قیمت صفر امروز | عددها میلیون تومان", f_small, (170,180,200))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "PNG")
    return out_path

# ---------- لیگ / دعوت / اعتماد / مدرک اجتماعی ----------
def format_league(top):
    if not top:
        return "🏆 لیگ دیدبان\n#لیگ_دیدبان\n\nهنوز امتیازی ثبت نشده. با حدس درست و دعوت، اول شو!"
    lines = ["🏆 لیگ دیدبان — Top 10", "#لیگ_دیدبان", ""]
    medals = ["🥇","🥈","🥉"]
    for i, (uid, name, pts, inv, gk, hu) in enumerate(top[:10], 1):
        m = medals[i-1] if i<=3 else f"{fa(i)}."
        nm = (name or "کاربر")[:18]
        lines.append(f"{m} {nm} — {fa(pts)} امتیاز (🎯{fa(gk)} | 🎁{fa(inv)} | 🏆{fa(hu)})")
    lines += ["", "🎯 حدس درست=۱۰ | 🎁 دعوت=۲۰ | 🏆 شکار=۳۰ | ⚔️ دوئل=۲",
              "👑 آخر ماه نفر اول نشان «🧠 خریدار زرنگ دیدبان» می‌گیرد."]
    return "\n".join(lines)

def format_invite(link, invites, need=5):
    left = max(0, need-invites)
    if left == 0:
        return (f"🎁 دعوت دیدبان\n#دعوت_دیدبان\n\nلینک اختصاصی تو:\n{link}\n\n"
                f"✅ تبریک! {fa(invites)} نفر آوردی — آگهی بعدی‌ات 🌟 ویژه می‌شود.")
    return (f"🎁 دعوت دیدبان | {date_fa()}\n#دعوت_دیدبان\n\nلینک اختصاصی تو:\n{link}\n\n"
            f"👥 تا حالا {fa(invites)} نفر با لینک تو آمدند.\n"
            f"🎯 با {fa(need)} دعوت، آگهی بعدی‌ات 🌟 ویژه + کارشناسی رایگان می‌شود.\n"
            f"📩 فقط مانده {fa(left)} نفر — برای ۳ نفر فوروارد کن!")

def trust_text(count):
    if count >= 3:
        return "✅ فروشنده تأییدشده دیدبان"
    return f"🛡 {fa(count)} آگهی ثبت شده — {fa(max(0,3-count))} آگهی دیگر تا نشان اعتماد ✅"

def social_line(views, hunts, ads_today):
    return (f"👁️ امروز {fa(views)} نفر قیمت گرفتند | 🏆 {fa(hunts)} شکار معرفی شد | 📝 {fa(ads_today)} آگهی تازه")

def build_best_vote(cands):
    if not cands:
        return None
    lines = [f"📸 تمیزترین آگهی هفته؟ | {date_fa()}", "#منتخب_هفته", "",
             "👇 در گروه رای بده — برنده جمعه معرفی می‌شود:", ""]
    opts = []
    for i, d in enumerate(cands[:3], 1):
        lines.append(f"{fa(i)}. {d.get('model','')} {d.get('year','')} | {fa(d.get('price',0))} میلیون | 📍 {d.get('city','')}")
        opts.append(f"{d.get('model','')[:20]} {d.get('year','')}")
    return {"q": "📸 تمیزترین آگهی هفته کدام است؟", "opts": opts, "text": "\n".join(lines)}
