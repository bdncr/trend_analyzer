# Бизнес тренд шинжилгээ

Олон улсын (Google Trends) болон Монголын (мэдээний сайт, YouTube, зарын сайт)
трендийг нэгтгэн бизнесийн шинжилгээ хийдэг веб апп: AI тайлан, сэнтимент,
таамаглал, сонордуулга, 7 хоногийн digest, семантик хайлттай.

## Ажиллуулах

```bash
pip install -r requirements.txt
python app.py
```

Дараа нь хөтчөөр **http://127.0.0.1:8000** нээнэ.

Background worker автоматаар асч 30 мин тутам мэдээ цуглуулж, цаг тутам
сонордуулга шалгаж, Даваа гараг бүр digest илгээдэг (`SCHEDULER_ENABLED=0`
гэвэл унтарна).

## Дашбордын хэсгүүд

| Хэсэг | Юу харуулдаг |
|---|---|
| Тойм | KPI, AI бизнес тайлан, өнгө аяс, өсөж буй сэдвүүд, салбарын идэвх |
| Монгол тренд | BERTopic сэдвүүд, түлхүүр үгийн үүл, сэдвийн хамаарлын сүлжээ граф |
| Дэлхий ба сошиал | Google Trends, YouTube MN + сэтгэгдлийн шинжилгээ, TikTok/Instagram/Facebook |
| Эрэлт | Unegui.mn, Shoppy.mn зэрэг зарын сайтын эрэлтийн дохио (scraping) |
| Харьцуулалт | Брэнд/өрсөлдөгчийн мэдээн дэх дурдагдал + Google хайлтын хандлага (pytrends) |
| Таамаглал | Holt-Winters загвараар сэдвийн ирэх 7-30 хоногийн хандлага |
| Утгын хайлт | Түүхэн мэдээнээс embedding-ээр семантик хайлт |
| Сонордуулга | Watchlist — өсөлт босго давбал Telegram/Email мэдэгдэл |
| Тайлан | 7 хоногийн Trend Digest (хэвлэх/PDF/имэйл) + CSV/JSON экспорт |

## Эх сурвалжууд

| Эх сурвалж | Юу өгдөг | Тохиргоо |
|---|---|---|
| Google Trends RSS | Олон улсын өдөр тутмын тренд (US, JP, KR...) | Шаардлагагүй |
| Монголын мэдээний RSS | МН-д тренд болж буй сэдэв, салбарын идэвх | Шаардлагагүй. `config.py`-д feed нэмнэ |
| pytrends харьцуулалт | 1-5 түлхүүр үгийн хандлага, geo=MN боломжтой | Шаардлагагүй |
| YouTube Trending + Comments | МН-ийн тренд видео, сэтгэгдлийн шинжилгээ | `YOUTUBE_API_KEY` (үнэгүй) |
| Unegui.mn / Shoppy.mn | Зарын гарчгаас эрэлтийн дохио (scraping) | Шаардлагагүй |
| TikTok hashtag | Тренд hashtag (албан бус, best-effort) | `TIKTOK_HASHTAGS` (заавал биш) |
| Instagram Graph API | Hashtag-ийн шилдэг постууд | `IG_ACCESS_TOKEN` + `IG_USER_ID` |
| Facebook Graph API | Өөрийн хуудсын engagement | `FACEBOOK_ACCESS_TOKEN` + `FACEBOOK_PAGE_IDS` |

## AI боломжууд

### LLM бизнес тайлан (заавал биш, маш их зөвлөе)

Аль нэг түлхүүрийг тохируулахад "Тойм" хэсэгт AI бизнес боломжийн тайлан идэвхжинэ:

```powershell
$env:GEMINI_API_KEY="..."      # https://aistudio.google.com (үнэгүй tier-тэй)
# эсвэл
$env:OPENAI_API_KEY="..."
# эсвэл
$env:ANTHROPIC_API_KEY="..."
```

`LLM_PROVIDER`/`LLM_MODEL`-оор provider, загварыг хүчээр сонгож болно.
Түлхүүргүй үед дүрэмд суурилсан insight автоматаар гардаг.

### Сэнтимент шинжилгээ

Монгол хэлний язгуурт суурилсан (lexicon) арга — сан шаардахгүй, оффлайн.
Мэдээний гарчиг, YouTube сэтгэгдлийг эерэг/сөрөг/саармаг гэж ангилна.
Үгсийн санг `sentiment.py`-ийн `POSITIVE_STEMS`/`NEGATIVE_STEMS`-д нэмж болно.

### Таамаглал

SQLite-д цугласан түүхэн өгөгдөлд Holt-Winters (statsmodels) загвар тааруулна.
Түүх 10+ хоног болоход бүрэн идэвхжиж, түүнээс өмнө шугаман хандлага ашиглана.

### Семантик хайлт

Мэдээ бүрийн embedding SQLite-д (float32 BLOB) хадгалагдаж, утгаар ижил төстэй
хуучин трендийг хайдаг. `sentence-transformers` суулгаагүй бол үгэн хайлтад шилжинэ.
Индексжүүлэлтийг background worker хийдэг тул хайлт хурдан.

## Сонордуулга (Telegram / Email)

"Сонордуулга" хэсэгт үгээ бүртгээд босго (%) тохируулна. Цаг тутам шалгаж,
сүүлийн 24ц-ийн өсөлт босго давбал мэдэгдэнэ (24ц cooldown-той).

```powershell
# Telegram: @BotFather-оос бот үүсгэж токен авна
$env:TELEGRAM_BOT_TOKEN="123:ABC..."
$env:TELEGRAM_CHAT_ID="123456789"

# Email (Gmail бол App Password ашиглана)
$env:SMTP_HOST="smtp.gmail.com"
$env:SMTP_USER="you@gmail.com"
$env:SMTP_PASSWORD="app-password"
$env:EMAIL_TO="you@gmail.com,partner@gmail.com"
```

Digest мөн адил SMTP-ээр Даваа гараг бүр 09:00-д автоматаар илгээгдэнэ.

## Сэдэв илрүүлэлт (BERTopic)

"Тренд сэдвүүд" хэсэг BERTopic + олон хэлний embedding
(`paraphrase-multilingual-MiniLM-L12-v2`) ашиглан гарчгуудыг утгаар нь кластерладаг.

- **Анхны ажиллуулалтад** ~500MB загвар татагдана (1-3 минут) — дараа нь хурдан.
- Сангууд суулгаагүй бол давтамж+burst аргад автоматаар шилждэг (эвдэрдэггүй).
- Өсөлтийн эрч: сүүлийн 24ц-ийг өмнөх 7 хоногийн суурьтай (SQLite `trends.db`) харьцуулна.

## Чухал хязгаарлалтууд

- **Google Trends Монголын өдөр тутмын трендийг дэмждэггүй** — МН-ийн realtime
  трендийг мэдээний сайтуудаас тооцдог.
- **TikTok/Instagram нээлттэй тренд API олгодоггүй.** TikTok модуль албан бус
  endpoint ашигладаг тул түр тасалдаж болно; Instagram нь business account +
  Graph API токентой үед л ажиллана.
- **E-commerce scraping** сайтын бүтэц өөрчлөгдөхөд тухайн эх сурвалж түр унтарна
  (апп эвдрэхгүй, бусад нь ажиллана).
- **Facebook** нээлттэй тренд API олгодоггүй (CrowdTangle 2024 онд хаагдсан).
- pytrends албан бус клиент тул Google түр хориглох тохиолдол гардаг.

## YouTube API түлхүүр авах (5 минут, үнэгүй)

1. https://console.cloud.google.com → шинэ project
2. "APIs & Services" → "YouTube Data API v3" идэвхжүүлэх
3. "Credentials" → "Create credentials" → "API key"
4. Ажиллуулахын өмнө: `$env:YOUTUBE_API_KEY="ТҮЛХҮҮР"`

## Бүтэц

```
app.py        — FastAPI сервер, бүх API endpoint
sources.py    — RSS/YouTube/Facebook/pytrends татагч (кэштэй)
analyzer.py   — тренд илрүүлэлт, салбарын ангилал
topic_model.py— BERTopic сэдвийн кластерлал
sentiment.py  — монгол сэнтимент (lexicon)
llm.py        — AI бизнес тайлан (Gemini/OpenAI/Anthropic)
forecast.py   — Holt-Winters таамаглал
social.py     — TikTok, Instagram, YouTube comments
ecommerce.py  — зарын сайтын scraper
alerts.py     — watchlist + Telegram/Email мэдэгдэл
digest.py     — 7 хоногийн Trend Digest тайлан
semantic.py   — embedding семантик хайлт
scheduler.py  — background worker (APScheduler)
history.py    — SQLite давхарга (мэдээ, watchlist, embedding)
config.py     — тохиргоо, env хувьсагчид
static/index.html — dashboard (гэрэл/харанхуй горимтой)
```

Салбарын ангилалын түлхүүр үгсийг `analyzer.py` доторх `BUSINESS_CATEGORIES`-оос
өөрийн бизнест тааруулан өөрчилж болно.
