# ربات خرید فروش ماشین — نسخه ۲

## چی عوض شد؟
- قیمت روز روزی ۲ بار: ساعت ۹ صبح + ۹ شب
- زیر هر آگهی ارزش خرید خودکار:
  ✅ عالی / 🟢 منصفانه / 🟡 متوسط / 🔴 گرونه
  + مقایسه کارخانه و بازار

## اجرا
pip install -r requirements.txt
cp config.example.env .env
# .env را پر کن: BOT_TOKEN / CHANNEL_ID / GROUP_ID / ADMIN_ID
python bot.py

## قیمت‌ها
فایل prices.json را ویرایش کن (به میلیون):
{"key": "شاهین", "model": "شاهین G", "factory": 580, "market": 625}
key باید داخل اسم آگهی باشه. اگه factory نداری بذار 0.
