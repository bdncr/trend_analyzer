"""Трендийн таамаглал — SQLite-д цугласан түүхэн өгөгдөлд суурилна.

Түлхүүр үг/сэдвийн өдөр тутмын дурдагдлын цуваанд Holt-Winters (statsmodels)
загвар тааруулж ирэх 7-30 хоногийг таамаглана. statsmodels суулгаагүй эсвэл
өгөгдөл цөөн бол шугаман хандлагад (numpy) автоматаар шилжинэ.
"""
import history

MIN_DAYS_HW = 10   # Holt-Winters-т хамгийн багадаа энэ хэмжээний түүх хэрэгтэй
MIN_DAYS_ANY = 4   # үүнээс бага бол таамаглал гаргахгүй


def _holt_winters(values: list[float], horizon: int) -> list[float] | None:
    try:
        import warnings

        import numpy as np
        from statsmodels.tsa.holtwinters import ExponentialSmoothing
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            seasonal = "add" if len(values) >= 15 else None
            model = ExponentialSmoothing(
                np.asarray(values, dtype=float),
                trend="add", damped_trend=True,
                seasonal=seasonal, seasonal_periods=7 if seasonal else None,
                initialization_method="estimated",
            ).fit(optimized=True)
            fc = model.forecast(horizon)
        return [max(0.0, float(v)) for v in fc]
    except Exception:
        return None


def _linear(values: list[float], horizon: int) -> list[float]:
    import numpy as np
    x = np.arange(len(values), dtype=float)
    slope, intercept = np.polyfit(x, np.asarray(values, dtype=float), 1)
    return [max(0.0, float(slope * (len(values) + i) + intercept)) for i in range(horizon)]


def forecast_keyword(keyword: str, horizon: int = 14, lookback: int = 60) -> dict:
    """Түлхүүр үгийн ирэх `horizon` хоногийн дурдагдлын таамаглал.

    direction: "өснө" | "буурна" | "тогтвортой" — сүүлийн 7 хоногийн дундажийг
    таамагласан 7 хоногийн дундажтай харьцуулсан дүгнэлт.
    """
    keyword = keyword.strip()
    if not keyword:
        return {"available": False, "note": "Түлхүүр үг оруулна уу."}

    span = history.history_span_days()
    days = min(lookback, max(int(span) + 1, 1))
    series = history.daily_keyword_counts(keyword, days=days)
    values = [p["count"] for p in series]
    total_mentions = sum(values)

    if span < MIN_DAYS_ANY:
        return {
            "available": False,
            "history": series,
            "note": (f"Түүхэн бааз {span:.1f} хоног — таамаглалд багадаа {MIN_DAYS_ANY} хоног "
                     "хэрэгтэй. Апп ажиллах тусам өгөгдөл хуримтлагдаж таамаглал идэвхжинэ."),
        }
    if total_mentions < 3:
        return {
            "available": False,
            "history": series,
            "note": f"'{keyword}' үг түүхэн баазад хэт цөөн ({total_mentions}) дурдагдсан тул "
                    "найдвартай таамаглал гаргах боломжгүй.",
        }

    method = "holt-winters"
    fc = _holt_winters(values, horizon) if len(values) >= MIN_DAYS_HW else None
    if fc is None:
        fc = _linear(values, horizon)
        method = "linear"

    recent_avg = sum(values[-7:]) / max(len(values[-7:]), 1)
    future_avg = sum(fc[:7]) / max(len(fc[:7]), 1)
    change_pct = round(100 * (future_avg - recent_avg) / max(recent_avg, 0.1), 1)
    if change_pct > 15:
        direction = "өснө"
    elif change_pct < -15:
        direction = "буурна"
    else:
        direction = "тогтвортой"

    import time
    last_day = series[-1]["date"] if series else time.strftime("%Y-%m-%d")
    base = time.mktime(time.strptime(last_day, "%Y-%m-%d"))
    fc_points = [{"date": time.strftime("%Y-%m-%d", time.localtime(base + (i + 1) * 86400)),
                  "count": round(v, 2)} for i, v in enumerate(fc)]

    return {
        "available": True,
        "keyword": keyword,
        "method": method,
        "history": series,
        "forecast": fc_points,
        "direction": direction,
        "change_pct": change_pct,
        "history_days": round(span, 1),
        "note": ("Богино түүхтэй тул шугаман хандлага ашиглав — өгөгдөл нэмэгдэх тусам "
                 "Holt-Winters загварт шилжинэ." if method == "linear" else
                 "Holt-Winters exponential smoothing (7 хоногийн улирлын мөчлөгтэй)."),
    }
