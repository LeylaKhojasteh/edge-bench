# ruff: noqa: E501, F601
"""Small English/Persian translation layer for the Streamlit UI."""

from __future__ import annotations

from typing import Any

import pandas as pd

FA: dict[str, str] = {
    "Dashboard": "داشبورد",
    "New run": "اجرای جدید",
    "Runs": "اجراها",
    "Data": "داده",
    "Settings": "تنظیمات",
    "🏠 Dashboard": "🏠 داشبورد",
    "🧪 New run": "🧪 اجرای جدید",
    "🧾 Runs": "🧾 اجراها",
    "🗄️ Data": "🗄️ داده",
    "⚙️ Settings": "⚙️ تنظیمات",
    "🧩 Strategies": "🧩 استراتژی‌ها",
    "Strategy library": "کتابخانهٔ استراتژی‌ها",
    "All strategies": "همهٔ استراتژی‌ها",
    "Candidate spotlight": "کاندیدهای برتر",
    "Research pipeline": "قیف پژوهش",
    "Risk / return map": "نقشهٔ ریسک و بازده",
    "Needs more data": "نیاز به داده بیشتر",
    "Strategy view": "نمای استراتژی",
    "No runs match this view.": "هیچ اجرایی در این نما وجود ندارد.",
    "Import strategy (.py)": "ایمپورت استراتژی (.py)",
    "Import strategy": "ایمپورت استراتژی",
    "Download template": "دانلود قالب",
    "Plugin errors": "خطاهای پلاگین",
    "Source": "منبع",
    "Built-in": "داخلی",
    "Plugin": "پلاگین",
    "Imported": "ایمپورت شد",
    "Import failed:": "ایمپورت نشد:",
    "Strategy file must be UTF-8 encoded.": "فایل استراتژی باید با کدگذاری UTF-8 باشد.",
    "Strategy file is larger than 200 KB.": "حجم فایل استراتژی از ۲۰۰ کیلوبایت بیشتر است.",
    "Language": "زبان",
    "Navigation": "ناوبری",
    "Workspace": "میز کار",
    "Candidates": "کاندیدها",
    "Rejected": "ردشده‌ها",
    "Latest report": "آخرین گزارش",
    "No runs": "بدون اجرا",
    "PyBroker research desk": "میز پژوهش PyBroker",
    "PyBroker research · chronological test folds · cost-aware verdicts": "پژوهش PyBroker · فولدهای تست زمانی · تصمیم‌های هزینه‌آگاه",
    "Local research only. No broker, no live orders, no investment advice.": "فقط پژوهش محلی. بدون بروکر، بدون سفارش زنده و بدون توصیهٔ سرمایه‌گذاری.",
    "Stored runs": "اجراهای ذخیره‌شده",
    "PyBroker / local only": "PyBroker / فقط محلی",
    "Latest:": "آخرین:",
    "Latest research run": "آخرین اجرای پژوهش",
    "Latest trades": "معاملات آخرین اجرا",
    "Latest net": "سود/زیان آخرین اجرا",
    "Decision": "تصمیم",
    "Latest equity": "دارایی آخرین اجرا",
    "Recent runs": "اجراهای اخیر",
    "Stored data": "داده‌های ذخیره‌شده",
    "local Parquet datasets · no live market feed": "دیتاست‌های Parquet محلی · بدون فید زنده",
    "Name": "نام",
    "ID": "شناسه",
    "Date": "تاریخ",
    "Created": "تاریخ ایجاد",
    "Trades": "معاملات",
    "Net": "سود/زیان",
    "Run detail": "جزئیات اجرا",
    "Why": "چرا",
    "Equity and drawdown": "دارایی و افت سرمایه",
    "Cost decomposition": "تفکیک هزینه‌ها",
    "Spread": "اسپرد",
    "Slippage": "اسلیپیج",
    "Commission": "کمیسیون",
    "Carry": "هزینهٔ نگهداری",
    "Funding": "هزینهٔ تأمین مالی",
    "Ledger reconciliation: max difference": "مغایرت دفتر: حداکثر اختلاف",
    "Test folds": "تعداد فولدهای تست",
    "Fold": "فولد",
    "Start": "شروع",
    "End": "پایان",
    "Base net": "سود پایه",
    "Stressed net": "سود با هزینهٔ استرس",
    "Positive": "مثبت",
    "Active days": "روزهای فعال",
    "Max gap (h)": "حداکثر شکاف (ساعت)",
    "Trade ledger": "دفتر معاملات",
    "Canonical trade ledger": "دفتر معاملات استاندارد",
    "Download trades CSV": "دانلود CSV معاملات",
    "Download HTML report": "دانلود گزارش HTML",
    "PyBroker artifacts": "خروجی‌های PyBroker",
    "Signals": "سیگنال‌ها",
    "Portfolio": "پرتفوی",
    "Stops": "حدود ضرر/سود",
    "Positions": "پوزیشن‌ها",
    "Orders": "سفارش‌ها",
    "CSV reports — open in Excel or any spreadsheet.": "گزارش‌های CSV — قابل باز شدن در Excel یا هر صفحه‌گسترده‌ای.",
    "Optimization": "بهینه‌سازی",
    "Best score": "بهترین امتیاز",
    "Best train score": "بهترین امتیاز آموزش",
    "Test PF": "PF تست",
    "Trials": "تعداد تلاش",
    "Training fraction": "نسبت آموزش",
    "Score": "معیار امتیاز",
    "Windows": "پنجره‌ها",
    "Best parameters:": "بهترین پارامترها:",
    "Per-window optimization results": "نتایج بهینه‌سازی هر پنجره",
    "Bootstrap confidence intervals": "بازه‌های اطمینان Bootstrap",
    "Drawdown confidence intervals": "بازه‌های اطمینان افت سرمایه",
    "No runs yet. Start with New run to execute a PyBroker backtest.": "هنوز اجرایی نیست. با اجرای جدید یک بک‌تست PyBroker اجرا کن.",
    "The latest run index entry is missing its run.json.": "فایل run.json آخرین اجرا پیدا نشد.",
    "No equity curve stored for this run.": "برای این اجرا منحنی دارایی ذخیره نشده است.",
    "No closed trades, so there is no equity curve.": "معاملهٔ بسته‌شده‌ای نیست، بنابراین منحنی دارایی وجود ندارد.",
    "Equity and drawdown over the run": "دارایی و افت سرمایه در طول اجرا",
    "Trades": "معاملات",
    "Max drawdown": "حداکثر افت سرمایه",
    "Profit Factor": "ضریب سود",
    "Win rate": "نرخ برد",
    "Walkforward windows": "پنجره‌های واک‌فوروارد",
    "Window": "پنجره",
    "Train start": "شروع آموزش",
    "Train end": "پایان آموزش",
    "Test start": "شروع تست",
    "Test end": "پایان تست",
    "Bars": "کندل",
    "Max DD": "حداکثر افت",
    "No trades to decompose.": "معامله‌ای برای تفکیک هزینه‌ها نیست.",
    "This mode has no guarded test folds.": "این حالت فولد تست گارددار ندارد.",
    "No closed trades.": "معاملهٔ بسته‌شده‌ای نیست.",
    "Configure a run": "تنظیم یک اجرا",
    "Symbol": "نماد",
    "Status": "وضعیت",
    "Successful": "موفق",
    "Failed": "ناموفق",
    "Profitable": "سودده",
    "Unprofitable": "ضررده",
    "Median PF": "میانهٔ PF",
    "Open batch": "باز کردن بچ",
    "No multi symbol batches yet.": "هنوز بچ چندنمادی ندارید.",
    "Symbols": "نمادها",
    "Select at least one symbol.": "حداقل یک نماد انتخاب کن.",
    "Select at least two symbols.": "حداقل دو نماد انتخاب کن.",
    "The selected symbols do not share a timeframe.": "نمادهای انتخاب‌شده تایم‌فریم مشترک ندارند.",
    "No common timeframe for the selected symbols.": "این نمادها تایم‌فریم مشترک ندارند.",
    "Batch report": "گزارش دسته‌ای",
    "Single runs": "ران‌های تک‌نمادی",
    "Multi symbol runs": "ران‌های چندنمادی",
    "Runs view": "نمای ران‌ها",
    "Timeframe": "تایم‌فریم",
    "Strategy": "استراتژی",
    "Mode": "حالت",
    "Period": "بازه",
    "Backtest": "بک‌تست",
    "Optimize": "بهینه‌سازی",
    "Walkforward": "واک‌فوروارد",
    "Batch Backtest": "بک‌تست دسته‌ای",
    "Parameters": "پارامترها",
    "Display": "نام نمایشی",
    "Fast": "سریع",
    "Slow": "کند",
    "Notional per entry": "ارزش اسمی هر ورود",
    "Position mode": "حالت پوزیشن",
    "Execution limits": "محدودیت‌های اجرا",
    "Cap long positions": "محدودیت پوزیشن خرید",
    "Max long positions": "حداکثر پوزیشن خرید",
    "Cap short positions": "محدودیت پوزیشن فروش",
    "Max short positions": "حداکثر پوزیشن فروش",
    "Enable rotation": "فعال‌سازی چرخش",
    "Worst rank held": "بدترین رتبهٔ نگه‌داشته‌شده",
    "Leverage": "اهرم",
    "Interest rate": "نرخ بهره",
    "Stop loss %": "حد ضرر (%)",
    "Take profit %": "حد سود (%)",
    "Trailing stop %": "حد ضرر متحرک (%)",
    "Hold bars": "نگه‌داری (کندل)",
    "Entry order": "سفارش ورود",
    "Exit order": "سفارش خروج",
    "Limit offset bps": "آفست لیمیت (bps)",
    "Timeout bars": "تایم‌اوت (کندل)",
    "Sampler": "نمونه‌گیر",
    "Train fraction": "نسبت آموزش",
    "Max tolerable loss": "حداکثر ضرر قابل تحمل",
    "Optimization windows": "پنجره‌های بهینه‌سازی",
    "Run PyBroker": "اجرای PyBroker",
    "Optimize this setup": "بهینه‌سازی این ستاپ",
    "Walkforward this setup": "واک‌فوروارد این ستاپ",
    "Copied from": "کپی‌شده از",
    "Backtest is descriptive. Optimize is the guarded train + test-fold workflow.": "بک‌تست فقط توصیفی است. Optimize جریان آموزش و فولد تست گارددار است.",
    "Start must be before end.": "شروع باید قبل از پایان باشد.",
    "Rotation requires at least one position cap.": "چرخش حداقل به یک سقف پوزیشن نیاز دارد.",
    "No runs yet. Start with New run.": "هنوز اجرایی نیست. با اجرای جدید شروع کن.",
    "No runs match this filter.": "هیچ اجرایی با این فیلتر مطابقت ندارد.",
    "Open run": "باز کردن اجرا",
    "Find run": "یافتن اجرا",
    "Show filters": "نمایش فیلترها",
    "Hide filters": "بستن فیلترها",
    "Local data": "دادهٔ محلی",
    "No Parquet datasets found in data/bars.": "هیچ دیتاست Parquet در data/bars پیدا نشد.",
    "Local Parquet datasets": "دیتاست‌های Parquet محلی",
    "Local Parquet bar store. No live data provider is connected.": "مخزن محلی کندل‌های Parquet. هیچ ارائه‌دهندهٔ دادهٔ زنده متصل نیست.",
    "No local datasets found in data/bars.": "هیچ دیتاست محلی در data/bars پیدا نشد.",
    "Optimize searches the ranges in config/strategies.json over the selected training fraction.": "بهینه‌سازی بازه‌های config/strategies.json را روی نسبت آموزش انتخاب‌شده جستجو می‌کند.",
    "Loaded configuration and data bounds.": "تنظیمات و محدودهٔ داده بارگذاری شد.",
    "Run failed:": "اجرا شکست خورد:",
    "Run complete:": "اجرا کامل شد:",
    "Running ": "در حال اجرا ",
    " on ": " روی ",
    "No verdict: this is a single full-range backtest. It describes what happened in this range, but it does not test the setup on unseen data. Run Optimize to score it on the 25% train + 3 test folds.": "بدون حکم: این فقط یک بک‌تست کامل است. می‌گوید در این بازه چه شد، ولی ستاپ را روی دادهٔ دیده‌نشده نمی‌سنجد. برای حکم، Optimize را روی ۲۵٪ آموزش + ۳ فولد تست اجرا کن.",
    "No verdict: this is PyBroker's native walkforward output for fixed parameters. It is a useful method check, but it is not the guarded decision. Run Optimize for the 25% train + 3 test-fold decision.": "بدون حکم: این خروجی واک‌فوروارد خود PyBroker با پارامترهای ثابت است. بررسی روش است، ولی تصمیم گارددار نیست. برای تصمیم، Optimize را اجرا کن.",
    "The evidence is not admissible for a decision yet; see the failed safeguards.": "شواهد هنوز برای تصمیم قابل قبول نیست؛ گاردهای ردشده را ببین.",
    "The evidence is admissible and the setup fails an economic or loss criterion.": "شواهد قابل قبول است، ولی ستاپ یکی از معیارهای اقتصادی یا ریسک را رد کرده.",
    "Admissible. Pooled chronological test expectancy is positive under base and stressed costs.": "قابل قبول. انتظار تجمیعی تست زمانی تحت هزینهٔ پایه و استرس مثبت است.",
    "Descriptive run; no verdict was scored.": "اجرای توصیفی؛ حکمی صادر نشد.",
    "No summary was recorded.": "خلاصه‌ای ثبت نشده است.",
    "PAPER-TEST": "کاندید",
    "REJECT": "ردشده",
    "INCONCLUSIVE": "نیاز به داده بیشتر",
    "UNSCORED": "بدون حکم",
    "CANDIDATE": "کاندید",
    "REJECTED": "ردشده",
    "NEEDS MORE DATA": "نیاز به داده بیشتر",
    "NO VERDICT": "بدون حکم",
    "Gross P&L (": "سود ناخالص (",
    "Net P&L (": "سود/زیان (",
    "Costs (": "هزینه‌ها (",
    "Expectancy (": "انتظار (",
    "This is one full-range backtest. It shows what happened in this range, but it does not test the setup on unseen data. Run Optimize to score it on the 25% train + 3 test folds.": "این فقط یک بک‌تست کامل است. می‌گوید در این بازه چه شد، ولی ستاپ را روی دادهٔ دیده‌نشده نمی‌سنجد. برای حکم، Optimize را روی ۲۵٪ آموزش + ۳ فولد تست اجرا کن.",
    "target_percent": "درصد سرمایه",
    "value": "ارزش ثابت",
    "amount": "تعداد ثابت",
    "long": "خرید",
    "short": "فروش",
    "signal": "سیگنال",
    "stop": "حد ضرر",
    "window_end": "پایان بازه",
    "stored runs": "اجرای ذخیره‌شده",
    "trades": "معامله",
    "net": "سود/زیان",
    "backtest": "بک‌تست",
    "optimize": "بهینه‌سازی",
    "walkforward": "واک‌فوروارد",
    "yes": "بله",
    "no": "خیر",
    "market": "بازار",
    "limit": "محدود",
    "default": "هر دو (پیش‌فرض)",
    "long_only": "فقط خرید",
    "short_only": "فقط فروش",
    "tpe": "TPE",
    "grid": "شبکه‌ای",
    "random": "تصادفی",
    "return_drawdown": "بازده / دراودان",
    "profit_factor": "ضریب سود",
    "sharpe": "شارپ",
    "sortino": "سورتینو",
    "expectancy": "انتظار",
    "total_return": "بازده کل",
    "Global research defaults": "پیش‌فرض‌های سراسری پژوهش",
    "These values prefill new runs and are snapshotted into each run. Existing runs are never rewritten.": "این مقادیر برای Runهای جدید استفاده می‌شوند و در هر Run ذخیره می‌شوند. Runهای قبلی هرگز تغییر نمی‌کنند.",
    "Execution & risk": "اجرا و ریسک",
    "Capture": "ثبت خروجی‌ها",
    "Portfolio bars": "کندل‌های پرتفوی",
    "Position bars": "کندل‌های پوزیشن",
    "Sizing": "حجم معامله",
    "Sizing mode": "حالت حجم",
    "Target % of equity": "درصد سرمایه",
    "Fixed value": "ارزش ثابت",
    "Fixed quantity": "تعداد ثابت",
    "Initial cash": "سرمایهٔ اولیه",
    "Default notional": "ارزش اسمی پیش‌فرض",
    "Quantity step": "گام حجم",
    "Quantity precision": "دقت اعشار حجم",
    "Decision & validation": "تصمیم و اعتبارسنجی",
    "Min trades per fold": "حداقل معامله در هر فولد",
    "Min positive folds": "حداقل فولدهای مثبت",
    "Min active days": "حداقل روزهای فعال",
    "Max single-day share": "حداکثر سهم یک روز",
    "Max best-trade share": "حداکثر سهم بهترین معامله",
    "Max gap hours": "حداکثر شکاف زمانی (ساعت)",
    "Stress spread x": "ضریب استرس اسپرد",
    "Stress slippage x": "ضریب استرس اسلیپیج",
    "Stress commission x": "ضریب استرس کمیسیون",
    "Stress carry x": "ضریب استرس هزینهٔ نگهداری",
    "Stress funding x": "ضریب استرس هزینهٔ تأمین مالی",
    "Optimize & walkforward": "بهینه‌سازی و واک‌فوروارد",
    "Min train trades": "حداقل معاملهٔ آموزش",
    "Seed": "Seed",
    "Walkforward windows": "پنجره‌های واک‌فوروارد",
    "Walkforward train fraction": "نسبت آموزش واک‌فوروارد",
    "Costs": "هزینه‌ها",
    "Advanced execution & risk": "اجرا و ریسک پیشرفته",
    "Advanced sizing": "حجم پیشرفته",
    "Validation guards": "گاردهای اعتبارسنجی",
    "Advanced optimization": "بهینه‌سازی پیشرفته",
    "Currency": "ارز",
    "Spread bps": "اسپرد (bps)",
    "Slippage bps": "اسلیپیج (bps)",
    "Commission bps": "کمیسیون (bps)",
    "Carry bps/day": "هزینهٔ نگهداری (bps/روز)",
    "Material spread": "اسپرد مهم",
    "Material slippage": "اسلیپیج مهم",
    "Material commission": "کمیسیون مهم",
    "Material carry": "هزینهٔ نگهداری مهم",
    "Strategy parameter ranges": "بازهٔ پارامترهای استراتژی",
    "Strategies JSON": "JSON استراتژی‌ها",
    "Advanced editor. Invalid JSON or invalid ranges block the save.": "ویرایشگر پیشرفته. JSON نامعتبر یا بازهٔ نامعتبر مانع ذخیره می‌شود.",
    "Save global configuration": "ذخیرهٔ تنظیمات سراسری",
    "Global configuration saved. New runs will use it; existing runs are unchanged.": "تنظیمات سراسری ذخیره شد. Runهای جدید از آن استفاده می‌کنند؛ Runهای قبلی تغییری نمی‌کنند.",
    "Strategies JSON must be an object.": "JSON استراتژی‌ها باید یک شیء باشد.",
    "Simple": "ساده",
    "Advanced": "پیشرفته",
    "If you do not know a value, leave it as it is.": "اگر چیزی را نمی‌دانی، همین مقادیر را دست نزن.",
    "These are conservative defaults. Only change them if you know what they mean.": "این‌ها پیش‌فرض‌های محافظه‌کارانه دارند. فقط اگر معنی‌شان را می‌دانی عوض کن.",
    "Trials in Optimize": "تعداد Trial در Optimize",
    "Could not save:": "ذخیره نشد:",
}

EN: dict[str, str] = {value: key for key, value in FA.items()}
EN.update(
    {
        "default": "Both (default)",
        "long_only": "Long only",
        "short_only": "Short only",
    }
)

MARKUP_KEYS = (
    "PyBroker research · chronological test folds · cost-aware verdicts",
    "Local research only. No broker, no live orders, no investment advice.",
    "Decision",
    "Run detail",
    "Why",
    "Latest research run",
    "Equity and drawdown",
    "Cost decomposition",
    "Ledger reconciliation: max difference",
    "Test folds",
    "Trade ledger",
    "PyBroker artifacts",
    "Bootstrap confidence intervals",
    "Drawdown confidence intervals",
    "Optimization",
    "Best score",
    "Best train score",
    "Test PF",
    "Walkforward windows",
    "Training fraction",
    "Score",
    "Windows",
    "Best parameters:",
    "Per-window optimization results",
    "Latest trades",
    "Latest net",
    "Latest equity",
    "Recent runs",
    "Stored data",
    "stored runs",
    "Latest:",
    "Backtest",
    "Optimize",
    "Walkforward",
    "CANDIDATE",
    "REJECTED",
    "NEEDS MORE DATA",
    "NO VERDICT",
    "Gross P&L (",
    "Net P&L (",
    "Costs (",
    "Expectancy (",
    "This is one full-range backtest. It shows what happened in this range, but it does not test the setup on unseen data. Run Optimize to score it on the 25% train + 3 test folds.",
    "backtest",
    "trades",
    "net",
    "local Parquet datasets · no live market feed",
    "Running ",
    "Run complete:",
    "Run failed:",
    "Loaded configuration and data bounds.",
    "No runs yet. Start with New run to execute a PyBroker backtest.",
    "No equity curve stored for this run.",
    "No closed trades, so there is no equity curve.",
    "No trades to decompose.",
    "No closed trades.",
    "No local datasets found in data/bars.",
    "No Parquet datasets found in data/bars.",
    "No verdict: this is a single full-range backtest. It describes what happened in this range, but it does not test the setup on unseen data. Run Optimize to score it on the 25% train + 3 test folds.",
    "No verdict: this is PyBroker's native walkforward output for fixed parameters. It is a useful method check, but it is not the guarded decision. Run Optimize for the 25% train + 3 test-fold decision.",
    "The evidence is not admissible for a decision yet; see the failed safeguards.",
    "The evidence is admissible and the setup fails an economic or loss criterion.",
    "Admissible. Pooled chronological test expectancy is positive under base and stressed costs.",
    "Descriptive run; no verdict was scored.",
    "No summary was recorded.",
    "Global research defaults",
    "Strategy library",
    "Capture",
    "Copied from",
    "Could not save:",
)
MARKUP_FA = {key: FA[key] for key in MARKUP_KEYS if key in FA}
MARKUP_EN = {value: key for key, value in MARKUP_FA.items()}

HELP: dict[str, tuple[str, str]] = {
    "Language": ("زبان رابط کاربری.", "Interface language."),
    "Training fraction": (
        "درصد اول داده برای انتخاب پارامتر؛ بقیه برای تست.",
        "First slice is used to choose parameters; the rest is test data.",
    ),
    "Test folds": (
        "بازه تست به چند دوره تقسیم می‌شود؛ باید در چند دوره خوب باشد.",
        "The test range is split into this many periods; the setup should work across them.",
    ),
    "Trials": (
        "تعداد ترکیب پارامتری که Optuna امتحان می‌کند.",
        "Number of parameter combinations Optuna tries.",
    ),
    "Max tolerable loss": (
        "سقف افت حساب از قلهٔ ارزش روز؛ در حالت درصدی، بیشتر از آن یعنی رد.",
        "Maximum peak-to-trough drawdown allowed; in percent mode, above it is a reject.",
    ),
    "Notional per entry": (
        "ارزش دلاری هر پوزیشن، نه کل سرمایه.",
        "Dollar value of each position, not the whole account.",
    ),
    "Initial cash": ("سرمایهٔ فرضی شروع بک‌تست.", "Starting simulated account cash."),
    "Sizing mode": (
        "روش تعیین تعداد: درصد سرمایه، ارزش ثابت یا تعداد ثابت.",
        "How quantity is chosen: equity percent, fixed value, or fixed quantity.",
    ),
    "Target % of equity": (
        "چند درصد از سرمایهٔ قابل استفاده وارد معامله شود.",
        "Percent of deployable equity used per entry.",
    ),
    "Fixed value": (
        "ارزش دلاری ثابت هر ورود.",
        "Fixed quote value per entry.",
    ),
    "Fixed quantity": (
        "تعداد واحد ثابت برای هر ورود.",
        "Fixed quantity per entry.",
    ),
    "Position mode": ("فقط خرید، فقط فروش یا هر دو.", "Long only, short only, or both."),
    "Stop loss %": (
        "اگر هر معامله این درصد ضرر کرد بسته می‌شود.",
        "Close a trade if it loses this percent.",
    ),
    "Take profit %": (
        "اگر سود به این درصد رسید بسته می‌شود.",
        "Close a trade after this percent profit.",
    ),
    "Trailing stop %": ("حد ضرر متحرک از سقف سود.", "Trailing stop from the best price reached."),
    "Hold bars": ("حداکثر تعداد کندل نگه‌داری پوزیشن.", "Maximum bars to hold a position."),
    "Leverage": ("ضریب اهرم؛ ۱ بدون اهرم.", "Leverage multiplier; 1 means no leverage."),
    "Interest rate": ("هزینهٔ استفاده از پول/اهرم.", "Financing cost for borrowed cash/leverage."),
    "Entry order": (
        "بازار سریع پر می‌شود؛ محدود فقط با قیمت مشخص.",
        "Market fills fast; limit fills only at the chosen price.",
    ),
    "Exit order": (
        "بازار سریع پر می‌شود؛ محدود فقط با قیمت مشخص.",
        "Market fills fast; limit fills only at the chosen price.",
    ),
    "Limit offset bps": (
        "فاصلهٔ قیمت سفارش محدود از Close.",
        "Limit price distance from the close.",
    ),
    "Timeout bars": (
        "چند کندل سفارش محدود زنده بماند.",
        "How many bars a limit order stays alive.",
    ),
    "Sampler": ("روش جستجوی Optuna.", "Optuna search method."),
    "Score": ("معیار انتخاب بهترین پارامتر.", "Metric used to pick the best parameters."),
    "Optimization windows": ("بهینه‌سازی در چند پنجره.", "Number of rolling optimization windows."),
    "Max long positions": ("حداکثر پوزیشن خرید هم‌زمان.", "Maximum simultaneous long positions."),
    "Max short positions": ("حداکثر پوزیشن فروش هم‌زمان.", "Maximum simultaneous short positions."),
    "Enable rotation": (
        "سرمایه بین نمادها بر اساس رتبه بچرخد.",
        "Rotate capital across symbols by rank.",
    ),
    "Worst rank held": (
        "چند پوزیشن با رتبهٔ بدتر نگه داشته شود.",
        "How many lower-ranked held positions are tolerated.",
    ),
    "Currency": ("ارز تسویه.", "Settlement currency."),
    "Spread bps": (
        "اختلاف خرید/فروش؛ نصف آن هر طرف.",
        "Full bid/ask spread; half is charged per side.",
    ),
    "Slippage bps": ("لغزش قیمت اجرا.", "Execution price slippage."),
    "Commission bps": ("کارمزد هر طرف.", "Commission charged per side."),
    "Carry bps/day": ("هزینهٔ نگهداری روزانه.", "Daily holding/financing cost."),
    "Quantity step": ("کوچک‌ترین گام حجم.", "Smallest quantity increment."),
    "Quantity precision": ("تعداد اعشار حجم.", "Quantity decimal precision."),
    "Min trades per fold": ("حداقل معامله در هر فولد.", "Minimum trades in each test fold."),
    "Min positive folds": ("حداقل تعداد فولد سودده.", "Minimum number of profitable test folds."),
    "Min active days": ("حداقل روزهای دارای معامله.", "Minimum number of active trading days."),
    "Max single-day share": (
        "حداکثر تمرکز سود روی یک روز.",
        "Maximum share of activity from one day.",
    ),
    "Max best-trade share": (
        "حداکثر سهم یک معامله از سود.",
        "Maximum share of profit from the best trade.",
    ),
    "Max gap hours": ("بیشترین فاصلهٔ مجاز بین کندل‌ها.", "Maximum allowed gap between bars."),
    "Stress spread x": ("ضریب اسپرد در سناریوی بدتر.", "Spread multiplier in the stress scenario."),
    "Stress slippage x": (
        "ضریب اسلیپیج در سناریوی بدتر.",
        "Slippage multiplier in the stress scenario.",
    ),
    "Stress commission x": (
        "ضریب کمیسیون در سناریوی بدتر.",
        "Commission multiplier in the stress scenario.",
    ),
    "Stress carry x": (
        "ضریب هزینهٔ نگهداری در سناریوی بدتر.",
        "Carry multiplier in the stress scenario.",
    ),
    "Stress funding x": (
        "ضریب هزینهٔ تأمین مالی در سناریوی بدتر.",
        "Funding multiplier in the stress scenario.",
    ),
    "Min train trades": (
        "حداقل معاملهٔ آموزش برای معتبر بودن Trial.",
        "Minimum training trades for a valid trial.",
    ),
    "Seed": ("عدد تکرارپذیری.", "Random seed for reproducibility."),
    "Walkforward windows": ("تعداد پنجره‌های Walkforward.", "Number of walkforward windows."),
    "Walkforward train fraction": (
        "درصد آموزش هر پنجره.",
        "Training fraction inside each walkforward window.",
    ),
    "Strategies JSON": (
        "فقط بازهٔ پارامترها؛ کد استراتژی نیست.",
        "Only parameter ranges; this is not strategy code.",
    ),
    "Symbols": ("یک یا چند نماد برای یک پرتفوی.", "One or more symbols in one portfolio."),
    "Timeframe": ("تایم‌فریم کندل‌ها.", "Bar timeframe."),
    "Strategy": ("استراتژی مورد تست.", "Strategy to test."),
    "Mode": (
        "Backtest توصیفی؛ Optimize حکم‌دار.",
        "Backtest is descriptive; Optimize is the guarded decision.",
    ),
    "Fast": ("طول EMA سریع.", "Fast EMA length."),
    "Slow": ("طول EMA کند.", "Slow EMA length."),
    "Train fraction": ("درصد آموزش برای Optimize.", "Training fraction used by Optimize."),
}


def help_for(label: Any) -> str | None:
    if not isinstance(label, str):
        return None
    key = label if label in HELP else EN.get(label, label)
    if key == "Trials in Optimize":
        key = "Trials"
    entry = HELP.get(key)
    if entry is None:
        return None
    return entry[0] if current_lang() == "fa" else entry[1]


def help_labels() -> dict[str, str]:
    lang = current_lang()
    labels: dict[str, str] = {}
    for key, (fa_text, en_text) in HELP.items():
        label = key if lang == "en" else FA.get(key, key)
        labels[label] = en_text if lang == "en" else fa_text
    if lang == "fa":
        labels["تعداد Trial در Optimize"] = HELP["Trials"][0]
    else:
        labels["Trials in Optimize"] = HELP["Trials"][1]
    return labels


def current_lang() -> str:
    try:
        import streamlit as st

        return str(st.session_state.get("lang", "fa"))
    except Exception:
        return "fa"


def translate_text(text: Any) -> Any:
    if not isinstance(text, str):
        return text
    mapping = FA if current_lang() == "fa" else EN
    return mapping.get(text, text)


def translate_markup(text: Any) -> Any:
    if not isinstance(text, str):
        return text
    if "<style" in text.lower():
        return text
    exact = translate_text(text)
    if exact != text:
        return exact
    mapping = MARKUP_FA if current_lang() == "fa" else MARKUP_EN
    for key in sorted(mapping, key=len, reverse=True):
        if key in text:
            text = text.replace(key, mapping[key])
    return text


def t(text: Any) -> Any:
    return translate_text(text)


def _translated_dataframe(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame = frame.rename(columns=lambda column: translate_text(str(column)))
    for column in frame.select_dtypes(include=["object", "string"]).columns:
        frame[column] = frame[column].map(
            lambda value: translate_text(value) if isinstance(value, str) else value
        )
    return frame


def install_streamlit(st: Any) -> None:
    if getattr(st, "_edge_i18n_installed", False):
        return

    def wrap_label(function):
        def wrapper(*args, **kwargs):
            if args:
                args = list(args)
                args[0] = translate_text(args[0])
            if "label" in kwargs:
                kwargs["label"] = translate_text(kwargs["label"])
            return function(*args, **kwargs)

        return wrapper

    def wrap_text(function):
        def wrapper(*args, **kwargs):
            if args:
                args = list(args)
                args[0] = translate_text(args[0])
            if "body" in kwargs:
                kwargs["body"] = translate_text(kwargs["body"])
            return function(*args, **kwargs)

        return wrapper

    def wrap_markup(function):
        def wrapper(*args, **kwargs):
            if args:
                args = list(args)
                args[0] = translate_markup(args[0])
            if "body" in kwargs:
                kwargs["body"] = translate_markup(kwargs["body"])
            return function(*args, **kwargs)

        return wrapper

    def wrap_input(function):
        def wrapper(*args, **kwargs):
            original_label = args[0] if args else kwargs.get("label")
            if args:
                args = list(args)
                args[0] = translate_text(args[0])
            if "label" in kwargs:
                kwargs["label"] = translate_text(kwargs["label"])
            if "help" not in kwargs:
                help_text = help_for(original_label)
                if help_text:
                    kwargs["help"] = help_text
            return function(*args, **kwargs)

        return wrapper

    def wrap_options(function):
        def wrapper(*args, **kwargs):
            original_label = args[0] if args else kwargs.get("label")
            if args:
                args = list(args)
                args[0] = translate_text(args[0])
            if "label" in kwargs:
                kwargs["label"] = translate_text(kwargs["label"])
            if "format_func" not in kwargs:
                kwargs["format_func"] = lambda value: translate_text(str(value))
            if "help" not in kwargs:
                help_text = help_for(original_label)
                if help_text:
                    kwargs["help"] = help_text
            return function(*args, **kwargs)

        return wrapper

    def wrap_tabs(function):
        def wrapper(*args, **kwargs):
            labels = [translate_text(label) for label in args]
            return function(*labels, **kwargs)

        return wrapper

    def wrap_metric(function):
        def wrapper(label, value, *args, **kwargs):
            return function(
                translate_markup(label),
                translate_text(value),
                *args,
                **kwargs,
            )

        return wrapper

    def wrap_dataframe(function):
        def wrapper(data=None, *args, **kwargs):
            if isinstance(data, pd.DataFrame):
                data = _translated_dataframe(data)
                config = kwargs.get("column_config")
                if isinstance(config, dict):
                    kwargs["column_config"] = {
                        translate_text(key): value for key, value in config.items()
                    }
            return function(data, *args, **kwargs)

        return wrapper

    for name in (
        "write",
        "info",
        "success",
        "warning",
        "subheader",
        "header",
        "title",
        "button",
        "download_button",
        "form_submit_button",
        "expander",
    ):
        setattr(st, name, wrap_text(getattr(st, name)))
    for name in ("text_input", "text_area", "number_input", "checkbox"):
        setattr(st, name, wrap_input(getattr(st, name)))
    for name in ("markdown", "caption", "status", "error"):
        setattr(st, name, wrap_markup(getattr(st, name)))
    for name in ("selectbox", "multiselect", "radio", "segmented_control"):
        setattr(st, name, wrap_options(getattr(st, name)))
    st.tabs = wrap_tabs(st.tabs)
    st.metric = wrap_metric(st.metric)
    st.dataframe = wrap_dataframe(st.dataframe)
    st._edge_i18n_installed = True
