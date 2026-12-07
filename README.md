# Edge Bench

> **میز کار پژوهش استراتژی؛ ایده را قبل از سرمایه رد کن.**

Edge Bench یک آزمایشگاه محلی و مبتنی بر **PyBroker** است که اجرا، هزینه‌ها، جست‌وجوی پارامتر و تصمیم نهایی را در یک جا جمع می‌کند. این ابزار برای «بهترین بک‌تست» ساخته نشده؛ برای این ساخته شده که یک ایده، قبل از رسیدن به پول واقعی، زیر فشار هزینه، زمان و دادهٔ دیده‌نشده مشخص شود.

**Python 3.11+** · **PyBroker 2.x** · **Streamlit** · **MIT** · **Local-first**

---

## چرا Edge Bench

- **تصمیم، نه فقط نمودار.** هر اجرای Optimize با آزمون زمانی، هزینه‌های استرس‌دار و گاردهای نمونه/پوشش/تمرکز به یک وضعیت مشخص می‌رسد.
- **هزینه‌ها جدی گرفته می‌شوند.** اسپرد، اسلیپیج، کمیسیون و هزینهٔ نگهداری برای هر نماد جداگانه مدل می‌شوند.
- **همه‌چیز قابل تکرار است.** هر اجرا شناسه، snapshot تنظیمات و آرتیفکت‌های CSV خودش را دارد؛ گزارش HTML هم مستقل و قابل ارسال است.
- **محلی و خصوصی.** دادهٔ شما از دستگاه خارج نمی‌شود. هیچ اتصالی به بروکر، سفارش زنده یا سرویس ابری وجود ندارد.
- **دوزبانه و RTL.** رابط Streamlit به‌صورت پیش‌فرض فارسی و راست‌به‌چپ است و بدون restart به انگلیسی سوییچ می‌کند.
- **استراتژی قابل توسعه.** استراتژی‌های داخلی را می‌توان با پلاگین‌های پایتون در `strategies/` گسترش داد.

```mermaid
flowchart LR
    A[Local Parquet bars] --> B[PyBroker backtest / optimize]
    B --> C{Guarded validation}
    C -->|admissible + positive| D[Candidate]
    C -->|economic failure| E[Rejected]
    C -->|insufficient evidence| F[Needs more data]
```

## در یک نگاه

| موضوع | چه چیزی دریافت می‌کنید |
| --- | --- |
| موتور اجرا | PyBroker native: `backtest`، `walkforward`، `optimize` |
| بازار | چند نماد، long/short، سقف پوزیشن، sizing قابل تنظیم |
| هزینه | spread، slippage، commission و carry به‌ازای هر نماد |
| اعتبارسنجی | foldهای زمانی، هزینهٔ استرس‌دار، گاردهای sample/coverage/concentration/loss |
| رابط کاربری | Streamlit، فارسی/انگلیسی، داشبورد، اجرای جدید، تاریخچه، داده، تنظیمات، کتابخانهٔ استراتژی |
| خروجی | `run.json`، `trades.csv`، `equity.csv`، آرتیفکت‌های اختیاری PyBroker، گزارش HTML |
| استراتژی | سه استراتژی داخلی + پلاگین `breakout_pullback` + ایمپورت استراتژی از UI |
| مخزن داده | Parquet محلی در `data/bars` |
| مجوز | MIT |

## شروع سریع

پیش‌نیاز: Python 3.11 یا جدیدتر.

```powershell
# Windows PowerShell — از پوشهٔ پروژه
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

برای macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

سپس داده‌ها را در `data/bars` قرار دهید (قرارداد فایل در بخش [داده](#داده) آمده است) و اجرا کنید:

```powershell
python -m edgebench data
python -m edgebench serve
```

میز کار روی `http://127.0.0.1:8501` بالا می‌آید. برای اجرای سریع بدون UI:

```powershell
python -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2024-12-31
python -m edgebench optimize --symbol BTCUSDT --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2026-06-30 --trials 100 --folds 3
```

## CLI

| دستور | کار |
| --- | --- |
| `python -m edgebench serve` | اجرای میز کار Streamlit |
| `python -m edgebench backtest` | بک‌تست تک‌بازه‌ای با پارامتر ثابت |
| `python -m edgebench optimize` | جست‌وجوی Optuna + اعتبارسنجی foldهای زمانی + تصمیم |
| `python -m edgebench walkforward` | walkforward بومی PyBroker برای بررسی روش |
| `python -m edgebench list` | فهرست اجراهای ذخیره‌شده |
| `python -m edgebench show <run-id>` | نمایش خلاصهٔ یک اجرا (`--json` برای خروجی کامل) |
| `python -m edgebench report <run-id>` | ساخت/بازسازی گزارش HTML |
| `python -m edgebench data` | فهرست داده‌ها یا تایم‌فریم‌های یک نماد |

پارامترها با `--param` ارسال می‌شوند:

```powershell
python -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --param fast=9 --param slow=20
```

`--root` اجازه می‌دهد از یک workspace دیگر (با config و data خودش) استفاده کنید:

```powershell
python -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --root .\workspaces\demo
```

<details>
<summary>فلگ‌های پیشرفتهٔ اجرا</summary>

- `--position-mode default|long_only|short_only`
- `--max-long N` و `--max-short N` برای سقف پوزیشن
- `--size-mode target_percent|value|amount`
- `--size-percent N`، `--size-value N` یا `--size-amount N`
- `--leverage N` و `--interest-rate N`
- `--rotation` / `--no-rotation` و `--worst-rank-held N`
- `--stop-loss PCT`، `--take-profit PCT`، `--trailing-stop PCT`، `--hold-bars N`
- `--entry-order market|limit`، `--exit-order market|limit`
- `--limit-offset-bps N` و `--timeout-bars N`
- `--folds N`، `--train-fraction F`، `--score NAME` و `--opt-windows N` برای Optimize

اگر نمادها ارز نقل‌قول متفاوت داشته باشند، اجرا انجام می‌شود اما P&L به‌عنوان mixed-currency علامت می‌خورد.

</details>

## استراتژی‌ها و پلاگین‌ها

| استراتژی | منبع | منطق |
| --- | --- | --- |
| `ema_cross` | داخلی | کراس EMA سریع/کند برای ورود و خروج long |
| `ema_cross_ls` | داخلی | کراس EMA برای long و short |
| `rsi_reversion` | داخلی | ورود در اشباع فروش RSI و خروج پس از بازیابی |
| `breakout_pullback` | پلاگین | شکست کانال دو کندلی + پول‌بک و ادامهٔ صعودی |

پلاگین‌ها فایل‌های `.py` در `strategies/` هستند و در UI و CLI کنار استراتژی‌های داخلی انتخاب می‌شوند.

**افزودن استراتژی از UI:**

1. به صفحهٔ **استراتژی‌ها** بروید.
2. قالب `strategy_template.py` را دانلود کنید.
3. `STRATEGY` و تابع `build()` را ویرایش کنید.
4. فایل را ایمپورت کنید و استراتژی را در **New run** انتخاب کنید.

**نکتهٔ مهم:** کد پلاگین به‌صورت محلی و با دسترسی‌های پایتون اجرا می‌شود. فقط فایل‌هایی را ایمپورت کنید که به آن‌ها اعتماد دارید. اعتبارسنجی AST یک sandbox امنیتی نیست.

**نکتهٔ فنی:** پارامترهای دوره‌ای از UI به‌صورت عدد اعشاری می‌رسند؛ در اندیکاتور قبل از `rolling()` از `int(...)` استفاده کنید. قالب دانلودی همین کار را انجام می‌دهد.

## داده

برنامه فقط `data/bars` را می‌خواند و داده دانلود نمی‌کند. فایل‌ها را به این شکل نام‌گذاری کنید:

```text
data/bars/<SYMBOL>_<slug>.parquet
```

| تایم‌فریم | slug فایل |
| --- | --- |
| 1m | `1min` |
| 5m | `5m` |
| 15m | `15m` |
| 30m | `30m` |
| 1h | `1h` |
| 4h | `4h` |
| 1d | `1d` |
| 1w | `1w` |
| 1M | `1mon` |

ستون‌های اجباری: `timestamp`، `open`، `high`، `low`، `close`. ستون `volume` اختیاری است. زمان‌ها UTC در نظر گرفته می‌شوند.

`data/bars` و `data/source` در Git نادیده گرفته می‌شوند تا دادهٔ سنگین یا خصوصی وارد مخزن نشود. پوشهٔ `data/sample/` فقط یک نمونهٔ خام است و در زمان اجرا خوانده نمی‌شود؛ فقط `data/bars/` استفاده می‌شود.

## معنی وضعیت‌ها

| وضعیت | معنی |
| --- | --- |
| **CANDIDATE** (`PAPER-TEST`) | شواهد قابل قبول است و expectancy در هزینهٔ عادی و استرس‌دار مثبت است؛ کاندیدای paper trading |
| **REJECTED** (`REJECT`) | شواهد کافی است اما معیار اقتصادی یا سقف ضرر رد شده |
| **NEEDS MORE DATA** (`INCONCLUSIVE`) | شواهد قابل استناد نیست: تعداد معامله کم، پوشش ناکافی، تمرکز زیاد یا هزینهٔ ناقص |
| **NO VERDICT** (`UNSCORED`) | بک‌تست تک‌بازه‌ای یا walkforward خام؛ تصمیم محافظت‌شده محسوب نمی‌شود |

تصمیم محافظت‌شده از **Optimize** می‌آید: تقسیم زمانی آموزش/آزمون، foldهای متعدد، expectancy پایه و استرس‌دار، حد ضرر، تمرکز و کفایت نمونه. `backtest` و `walkforward` برای بررسی سریع روش هستند، نه جایگزین تصمیم.

## خروجی‌ها و تکرارپذیری

هر اجرا در `runs/` ذخیره می‌شود و گزارش آن در `reports/` ساخته می‌شود:

| مسیر | محتوا |
| --- | --- |
| `runs/index.jsonl` | فهرست سریع اجراها |
| `runs/<run-id>/run.json` | snapshot تنظیمات، پارامترها، خلاصه، تصمیم و دلایل |
| `runs/<run-id>/trades.csv` | لجر کامل معاملات با هزینه‌های تفکیک‌شده |
| `runs/<run-id>/equity.csv` | equity curve |
| `runs/<run-id>/signals_*.csv` | سیگنال‌های PyBroker (اختیاری) |
| `runs/<run-id>/orders.csv` | سفارش‌ها (اختیاری) |
| `runs/<run-id>/stops.csv` | stopها (اختیاری) |
| `runs/<run-id>/portfolio.csv` | portfolio barها (اختیاری) |
| `runs/<run-id>/positions.csv` | position barها (اختیاری) |
| `reports/<run-id>.html` | گزارش مستقل و قابل ارسال |

`runs/` و `reports/` در Git نادیده گرفته می‌شوند. برای بازسازی گزارش:

```powershell
python -m edgebench report <run-id>
```

## تنظیمات

تنظیمات از UI (تب‌های **Simple** و **Advanced**) یا مستقیم از JSON قابل ویرایش است:

| فایل | نقش |
| --- | --- |
| `config/settings.json` | sizing، execution، ریسک، order، اعتبارسنجی، Optimize و walkforward |
| `config/costs.json` | هزینه‌های هر نماد و flagهای material |
| `config/strategies.json` | بازهٔ پارامترهای استراتژی‌های داخلی |
| `config/instruments.json` | نام نمایشی، ارز، step و precision هر نماد |

نوشتن تنظیمات atomic است و قبل از هر ذخیره، یک backup با timestamp در `config/backups/` ساخته می‌شود. اجراهای قبلی snapshot تنظیمات خودشان را نگه می‌دارند و با تغییر تنظیمات عوض نمی‌شوند.

مقادیر هزینه در `config/costs.json` فرض‌های retail هستند؛ قبل از قضاوت نهایی، آن‌ها را با کارگزار یا صرافی واقعی خود جایگزین کنید.

## توسعه و کیفیت

```powershell
python -m pytest
python -m ruff check .
```

سوئیت تست شامل بک‌تست، optimize، walkforward، validation، هزینه‌ها، داده، تنظیمات، smoke test صفحات Streamlit و ایمپورت پلاگین است.

ساختار پروژه:

```text
edgebench/     اپلیکیشن، موتور اجرا، اعتبارسنجی، CLI و UI
config/        تنظیمات JSON قابل ویرایش
data/bars/     مخزن Parquet محلی (ignored)
strategies/    استراتژی‌های پلاگین
tests/         تست‌های pytest
runs/          آرتیفکت‌های اجرا (ignored)
reports/       گزارش‌های HTML (ignored)
```

## محدودیت‌ها

- این ابزار پژوهش محلی است؛ بروکر، سفارش زنده، اتصال صرافی و اجرای واقعی ندارد.
- هیچ خروجی این پروژه توصیهٔ سرمایه‌گذاری یا تضمین سود نیست.
- کیفیت داده، دقت هزینه‌ها و انتخاب پارامترها مسئولیت کاربر است.
- مقادیر هزینه و فرض‌های execution باید با شرایط واقعی بازار هم‌راستا شوند.
- پلاگین‌ها کد پایتون دلخواه اجرا می‌کنند؛ فقط منبع مورد اعتماد ایمپورت کنید.

## English at a glance

Edge Bench is a local, PyBroker-native research desk for systematic trading ideas. It combines explicit per-symbol costs, chronological validation folds, cost-stress testing, and guarded verdicts so weak ideas are rejected before paper trading.

- Runs `backtest`, `walkforward`, and `optimize` through PyBroker.
- Supports multi-symbol portfolios, long/short modes, position caps, sizing modes, risk controls, and order/fill options.
- Models spread, slippage, commission, and carry explicitly.
- Produces reproducible run artifacts, standalone HTML reports, and a bilingual Streamlit UI.
- Supports built-in strategies and trusted Python strategy plugins.
- Runs entirely locally: no broker connection, no live orders, no investment advice.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m edgebench serve
```

## License

MIT. See [LICENSE](LICENSE).
