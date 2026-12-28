# TEHRAN SCHOOL

سامانه پایش خبرها و وضعیت مدارس **شهر تهران** از MANSOURI GAME.

## قابلیت‌ها
- رابط فارسی، واکنش‌گرا و تم مشکی با سبز و قرمز نئونی
- صفحه بارگذاری ۵ ثانیه‌ای و ساعت/تاریخ تهران
- خبرها بدون نمایش نام یا لینک منتشرکننده در کارت‌های عمومی
- جست‌وجو، فیلتر، تاریخچه و تنظیمات نمایش
- جداسازی گزارش رسانه‌ای از اطلاعیه رسمی
- جمع‌آوری خودکار هر ۵ دقیقه با GitHub Actions

## روش جمع‌آوری
- چند جست‌وجوی مستقل Google News RSS برای خبرهای مرتبط با مدارس شهر تهران
- بررسی مستقیم صفحه عمومی کانال اطلاع‌رسانی وزارت آموزش‌وپرورش در تلگرام
- تلاش مجدد با مکث در خطاهای موقت، محدودیت نرخ درخواست و خطاهای سرور
- حذف خبرهای تکراری و فیلتر سخت‌گیرانه خبرهای غیرمرتبط با شهر تهران
- استفاده از زمان انتشار و منطقه زمانی تهران
- ثبت خطاها و درصد سلامت دریافت

## محدودیت‌ها و صحت
- این روش همه وب‌سایت‌ها، تلویزیون زنده یا کانال خصوصی «پیام فرهنگ» در شاد را پوشش نمی‌دهد.
- هر ۵ دقیقه زمان‌بندی اجراست، نه تضمین دریافت در همان ثانیه؛ ممکن است سرویس میزبان یا منبع بیرونی موقتاً در دسترس نباشد.
- خبر رسانه‌ای یا حتی خلاصه یک نتیجه رسمی به‌تنهایی وضعیت مدارس را تغییر نمی‌دهد.
- وضعیت تعطیلی تا وقتی متن کامل اطلاعیه، تاریخ اجرا و محدوده جغرافیایی آن به‌طور معتبر بررسی نشود، «نامشخص» باقی می‌ماند.
- نام و لینک منتشرکننده از داده عمومی حذف می‌شود؛ برای جلوگیری از نمایش ناخواسته در کارت‌ها، اطلاعات ناشر صرفاً هنگام پردازش داخلی استفاده می‌شود.

## فعال‌سازی GitHub Pages
در Settings → Pages، منبع را روی Deploy from a branch و شاخه main / پوشه root قرار دهید. در Settings → Actions → General، اجازه اجرای workflowها و مجوز نوشتن محتوا برای Actions باید فعال باشد.

ساخته‌شده توسط **MANSOURI GAME**.


## Tehran air-quality panel

The dashboard reads the shared `data/air-quality.json` snapshot published by the TEHRAN AIR project. It prefers the TEHRAN AIR GitHub Pages URL and uses the matching public repository file as a fallback. The shared snapshot is refreshed every 15 minutes by the TEHRAN AIR workflow. TEHRAN SCHOOL refuses to display snapshots older than 90 minutes as current data.

The displayed US AQI, European AQI, PM2.5 and PM10 are model-based Open-Meteo values for central Tehran, not direct readings from municipal monitoring stations. The panel links back to TEHRAN AIR for the full dashboard.


## Publisher display policy

- External news publishers are used internally for collection and verification; their names, domains, and article links are not included in public news cards or the public feed.
- Only the user's own published projects may be identified and linked in the dashboard: **TEHRAN AIR** and **MANSOURI GAME**.
- First-party labels and links are allowlisted to the exact GitHub Pages project paths. Similar-looking or unrelated domains are not treated as first-party.
- The Tehran air-quality panel separately identifies and links to the user's TEHRAN AIR project.
