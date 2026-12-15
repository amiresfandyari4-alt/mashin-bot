#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V12: طلا / دلار / یورو / سکه — بدون کلید، هر ۳۰ دقیقه تازه
منبع اصلی: iran-market (tgju) -> popular.json
fallback: alanchand homepage + nobitex
"""
import re, logging, json
from datetime import datetime
try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN = None

log = logging.getLogger("finance-v12")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MashinBot/12.0"}

POP_URLS = [
    "https://raw.githubusercontent.com/iran-market/iran-market.github.io/main/data/popular.json",
    "https://raw.githubusercontent.com/hidevs/tabloo/main/data/popular.json",
]

def fa(n):
    try:
        s = f"{int(n):,}".replace(",", "٬")
    except Exception:
        return str(n)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

def _to_toman(price, currency):
    try:
        p = float(price)
    except Exception:
        return 0
    c = str(currency or "").upper()
    # IRT = تومان، IRR = ریال
    if c in ("IRT", "TOMAN", "T"):
        return int(p)
    if c in ("IRR", "RIAL", "R"):
        return int(p // 10)
    # حدس: اگر خیلی بزرگ بود ریال است
    if p > 5000000:
        return int(p // 10)
    return int(p)

def fetch_finance():
    """برمی‌گرداند dict: dollar, euro, gold18, coin, tether, updated"""
    out = {"dollar": 0, "euro": 0, "gold18": 0, "coin": 0, "tether": 0, "updated": ""}
    # ۱) iran-market popular.json
    for url in POP_URLS:
        try:
            import requests
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            j = r.json()
            items = j.get("data") if isinstance(j, dict) and "data" in j else j
            if isinstance(j, dict):
                meta = j.get("meta", {})
                out["updated"] = str(meta.get("published_at", "") or meta.get("publishedAt", "") or "")
            if not isinstance(items, list):
                continue
            mp = {}
            for it in items:
                try:
                    sym = str(it.get("symbol", ""))
                    mp[sym] = it
                except Exception:
                    continue
            def pick(*syms):
                for s in syms:
                    if s in mp:
                        d = mp[s]
                        try:
                            return _to_toman(d.get("price"), d.get("currency"))
                        except Exception:
                            continue
                return 0
            out["dollar"] = pick("USD_IRR_FREE")
            out["euro"] = pick("EUR_IRR_FREE")
            out["gold18"] = pick("GOLD_18K_IRR")
            out["coin"] = pick("COIN_EMAMI_IRR")
            out["tether"] = pick("USDT_IRR", "USDT_IRT")
            if out["dollar"] > 0:
                return out
        except Exception as e:
            log.warning(f"finance {url} fail: {e}")
            continue
    # ۲) fallback: nobitex فقط دلار/تتر
    try:
        import requests
        r = requests.get("https://apiv2.nobitex.ir/v3/orderbook/USDTIRT", headers=HEADERS, timeout=12)
        if r.status_code == 200:
            j = r.json()
            p = j.get("lastTradePrice") or j.get("last_price")
            if p:
                p = float(str(p).replace(",", ""))
                toman = int(p // 10) if p > 200000 else int(p)
                if 50000 < toman < 500000:
                    if not out["dollar"]:
                        out["dollar"] = toman
                    if not out["tether"]:
                        out["tether"] = toman
    except Exception as e:
        log.warning(f"nobitex fallback fail: {e}")
    return out

def build_finance_text(d, label="امروز"):
    try:
        now_hm = datetime.now(TEHRAN).strftime("%H:%M") if TEHRAN else ""
    except Exception:
        now_hm = ""
    lines = [f"💰 طلا و ارز — {label}"]
    if now_hm:
        lines.append(f"🕘 ساعت {now_hm} (لحظه‌ای)")
    lines.append("⛲️ منابع: بازار آزاد (tgju) + تتر نوبیتکس — هر ۳۰ دقیقه تازه می‌شود")
    lines.append("")
    def L(emoji, name, v, per="تومان"):
        if v and v > 0:
            return f"{emoji} {name}: {fa(v)} {per}"
        return f"{emoji} {name}: اعلام نشد"
    lines.append(L("💵", "دلار آزاد", d.get("dollar", 0)))
    lines.append(L("💶", "یورو آزاد", d.get("euro", 0)))
    lines.append(L("🪙", "طلای ۱۸ عیار (گرم)", d.get("gold18", 0)))
    lines.append(L("🏅", "سکه امامی", d.get("coin", 0)))
    if d.get("tether"):
        lines.append(L("💲", "تتر", d.get("tether", 0)))
    lines.append("")
    lines.append("📌 دلار بالا = فروشنده خودرو سفت‌تر. قبل از معامله، قیمت روز خودرو را هم ببین: /price")
    if d.get("updated"):
        lines.append(f"🕓 به‌روزرسانی منبع: {d.get('updated')[:16]}")
    return "\n".join(lines)
