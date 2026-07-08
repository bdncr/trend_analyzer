"""LLM-д суурилсан "Бизнес боломжийн тайлан".

Gemini / OpenAI / Anthropic-ийн аль нэг API түлхүүр тохируулагдсан бол
трендийн өгөгдлийг нэгтгэн бизнес, маркетингийн зөвлөмж гаргана.
SDK шаардахгүй — бүгд шууд REST дуудлага (requests).
"""
import json
import time

import requests

import config

_cache: dict[str, tuple[float, dict]] = {}

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-4-5-20251001",
}

SYSTEM_PROMPT = (
    "Чи Монголын зах зээлийн туршлагатай бизнес стратегич. Өгөгдсөн трендийн "
    "өгөгдөлд үндэслэн ЗӨВХӨН монголоор, товч бөгөөд хэрэгжүүлэхүйц зөвлөмж бич. "
    "Таамаг зохиож болохгүй — зөвхөн өгөгдөлд байгаа баримтад тулгуурла."
)


def provider() -> str:
    """Идэвхтэй LLM provider (тохиргоо эсвэл түлхүүрээс авто-илрүүлнэ)."""
    if config.LLM_PROVIDER:
        return config.LLM_PROVIDER.lower()
    if config.GEMINI_API_KEY:
        return "gemini"
    if config.OPENAI_API_KEY:
        return "openai"
    if config.ANTHROPIC_API_KEY:
        return "anthropic"
    return ""


def available() -> bool:
    p = provider()
    return bool(p and {
        "gemini": config.GEMINI_API_KEY,
        "openai": config.OPENAI_API_KEY,
        "anthropic": config.ANTHROPIC_API_KEY,
    }.get(p))


def _model(p: str) -> str:
    return config.LLM_MODEL or DEFAULT_MODELS.get(p, "")


def _call_gemini(prompt: str) -> str:
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{_model('gemini')}:generateContent",
        params={"key": config.GEMINI_API_KEY},
        json={
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": prompt}]}],
            # thinkingBudget=0 — 2.5 моделийн "бодох" токен тайланг идэхээс сэргийлнэ
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1200,
                                 "thinkingConfig": {"thinkingBudget": 0}},
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _call_openai(prompt: str) -> str:
    r = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
        json={
            "model": _model("openai"),
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}],
            "temperature": 0.4,
            "max_tokens": 1200,
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_anthropic(prompt: str) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": config.ANTHROPIC_API_KEY,
                 "anthropic-version": "2023-06-01"},
        json={
            "model": _model("anthropic"),
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1200,
            "temperature": 0.4,
        },
        timeout=60,
    )
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"])


def _complete(prompt: str) -> str:
    p = provider()
    return {"gemini": _call_gemini, "openai": _call_openai, "anthropic": _call_anthropic}[p](prompt)


def _build_prompt(topics: list[dict], categories: list[dict],
                  sentiment: dict, global_trends: list[dict]) -> str:
    lines = ["## Сүүлийн 24 цагийн Монголын трендийн өгөгдөл\n"]

    if topics:
        lines.append("### Тренд сэдвүүд (өсөлтийн эрч x = өмнөх 7 хоногийн суурьтай харьцуулсан):")
        for t in topics[:8]:
            flag = " [ШИНЭ СЭДЭВ]" if t.get("is_new") else ""
            lines.append(f"- {t.get('label') or t.get('keyword')}: {t.get('count')} мэдээ, "
                         f"өсөлт x{t.get('burst', 1)}{flag}")

    if categories:
        lines.append("\n### Салбарын идэвх:")
        for c in categories[:6]:
            lines.append(f"- {c['category']}: {c['article_count']} мэдээ ({c['share_pct']}%)")

    if sentiment and sentiment.get("total"):
        lines.append(f"\n### Мэдээний өнгө аяс: эерэг {sentiment['positive_pct']}%, "
                     f"сөрөг {sentiment['negative_pct']}%, саармаг {sentiment['neutral_pct']}%")

    gb = [t.get("title", "") for t in global_trends[:8] if t.get("title")]
    if gb:
        lines.append("\n### Олон улсад өсөж буй хайлтууд: " + ", ".join(gb))

    lines.append(
        "\n## Даалгавар\n"
        "Дээрх өгөгдөлд үндэслэн дараах бүтэцтэй хариул (markdown):\n"
        "1. **Өнөөдрийн дүр зураг** — 2-3 өгүүлбэрт нэгтгэсэн дүгнэлт.\n"
        "2. **Бизнесийн боломжууд** — хамгийн боломжтой 3 чиглэл, тус бүрд яагаад "
        "одоо, ямар алхам хийхийг 1-2 өгүүлбэрээр.\n"
        "3. **Маркетингийн зөвлөмж** — өнөөдөр контент/зар түлхэхэд тохирох 2 сэдэв.\n"
        "4. **Анхаарах эрсдэл** — сөрөг өнгө аястай эсвэл унаж буй 1-2 сэдэв.\n"
        "Товч бай: нийт 250 үгээс хэтрэхгүй."
    )
    return "\n".join(lines)


def business_report(topics: list[dict], categories: list[dict],
                    sentiment: dict, global_trends: list[dict]) -> dict:
    """Трендийн өгөгдлөөс AI бизнес боломжийн тайлан гаргана (кэштэй)."""
    if not available():
        return {
            "available": False,
            "note": ("LLM түлхүүр тохируулаагүй байна. GEMINI_API_KEY (үнэгүй tier-тэй), "
                     "OPENAI_API_KEY эсвэл ANTHROPIC_API_KEY-ийн аль нэгийг тохируулбал "
                     "AI бизнес зөвлөмж идэвхжинэ."),
        }

    prompt = _build_prompt(topics, categories, sentiment, global_trends)
    key = f"report:{hash(prompt)}"
    now = time.time()
    if key in _cache and now - _cache[key][0] < config.LLM_CACHE_TTL:
        return _cache[key][1]

    try:
        text = _complete(prompt)
        result = {"available": True, "provider": provider(), "model": _model(provider()),
                  "report": text.strip(), "generated_at": now}
        _cache[key] = (now, result)
        return result
    except requests.HTTPError as e:
        body = ""
        try:
            body = json.dumps(e.response.json(), ensure_ascii=False)[:200]
        except Exception:
            pass
        return {"available": False, "note": f"LLM API алдаа ({provider()}): {e} {body}"}
    except Exception as e:
        return {"available": False, "note": f"LLM алдаа: {e}"}


def ask(question: str, context_lines: list[str]) -> dict:
    """Чөлөөт асуулт — дашбордын өгөгдлийг контекст болгон LLM-ээс асууна."""
    if not available():
        return {"available": False, "note": "LLM түлхүүр тохируулаагүй байна."}
    prompt = ("## Өнөөдрийн трендийн өгөгдөл\n" + "\n".join(context_lines[:60]) +
              f"\n\n## Хэрэглэгчийн асуулт\n{question}\n\nМонголоор товч хариул.")
    try:
        return {"available": True, "answer": _complete(prompt).strip()}
    except Exception as e:
        return {"available": False, "note": f"LLM алдаа: {e}"}
