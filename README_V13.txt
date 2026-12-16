ربات آگهی‌ماشین — نسخه V13 FIXED (تعمیر V12 برای Render)

فرق با V12 که فرستادی:
1) APScheduler به requirements اضافه شد تا job_queue روی رندر None نشود (علت اصلی کرش)
2) render.yaml از env: به runtime: تغییر کرد + healthCheckPath اضافه شد
3) GROUP_ID پیش‌فرض شد @gapmashinbazar (قبلا خالی بود و ته آگهی ناقص می‌افتاد)
4) همه زمان‌بندی‌ها با _safe_daily محافظت شدند (اگر زمان‌بند نباشد ربات باز بالا می‌آید)
5) run_polling با drop_pending_updates=True (رفع Conflict بعد از Redeploy)
6) لاگ شروع CHECK ENV اضافه شد تا توی Logs رندر بفهمی کدام متغیر missing است
7) آگهی V11 حفظ شده: تمیز بدون گرونه/مبنا، قیمت کامل عدد+حروف، تک‌خط 📢 @AgahiMashin | 💬 @gapmashinbazar

نصب روی گیت‌هاب (ریپوی mashin-bot):
- فقط محتویات همین پوشه را آپلود کن (bot.py + 5 فایل ext + prices.json + region_prices.json + questions.json + requirements.txt + render.yaml + Procfile + runtime.txt)
- Commit message: v13 fixed render

تنظیمات Render > Environment (مهم!):
BOT_TOKEN = توکن بات‌فادر
CHANNEL_ID = @AgahiMashin
GROUP_ID = @gapmashinbazar
ADMIN_ID = آیدی عددی تو
BOT_USERNAME = MashinDidbanBot
بعد Manual Deploy > Clear build cache

شرط کار کردن:
- ربات باید ادمین کانال @AgahiMashin باشد (Post Messages)
- ربات باید عضو گروه @gapmashinbazar باشد
- اگر قبلا دو سرویس روشن است یکی را Suspend کن تا Conflict نگیری

تست:
1) Logs باید بگوید: ربات v13 FIXED روشن شد
2) توی تلگرام /start بعد /sell با قیمت 2750
3) /price و /region مازندران

اگر باز بالا نیامد، متن کامل Logs رندر را بفرست.
