"""Семантик хайлт — түүхэн мэдээн дундаас утгаар ижил төстэйг олно.

Мэдээ бүрийн embedding-ийг SQLite-ийн `embeddings` хүснэгтэд (float32 BLOB)
хадгална — тусдаа vector DB шаардахгүй, хэдэн арван мянган мэдээнд numpy
cosine хайлт секундын дотор ажиллана. sentence-transformers суулгаагүй бол
энгийн үгэн (substring) хайлтад автоматаар шилжинэ.

Индексжүүлэлтийг scheduler background-д хийдэг тул хайлт хурдан.
"""
import time

import history
import topic_model

_state = {"matrix": None, "keys": None, "loaded_count": -1}


def _embedder():
    try:
        return topic_model._get_embedder()  # ижил загварыг дахин ашиглана (~500MB нэг л удаа)
    except Exception:
        return None


def index_pending(batch: int = 300) -> int:
    """Embedding хийгдээгүй мэдээнүүдийг индексжүүлнэ. Хийсэн тоог буцаана."""
    emb = _embedder()
    if emb is None:
        return 0
    pending = history.embeddings_missing_keys(limit=batch)
    if not pending:
        return 0
    import numpy as np
    vectors = emb.encode([p["title"] for p in pending], show_progress_bar=False)
    vectors = np.asarray(vectors, dtype=np.float32)
    # Нормчилж хадгална — хайлтад dot product = cosine болно
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.maximum(norms, 1e-9)
    history.embeddings_save(
        [(p["key"], vectors[i].tobytes(), vectors.shape[1]) for i, p in enumerate(pending)])
    _state["loaded_count"] = -1  # кэш хүчингүй
    return len(pending)


def _load_matrix():
    """Бүх embedding-ийг санах ойд матриц болгон ачаална (кэштэй)."""
    import numpy as np
    count = history.embeddings_count()
    if _state["loaded_count"] == count and _state["matrix"] is not None:
        return _state["matrix"], _state["keys"]
    rows = history.embeddings_all()
    if not rows:
        return None, None
    keys = [r[0] for r in rows]
    matrix = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
    _state.update(matrix=matrix, keys=keys, loaded_count=count)
    return matrix, keys


def search(query: str, top_n: int = 20) -> dict:
    """Утгаар ижил төстэй түүхэн мэдээг хайна."""
    query = query.strip()
    if not query:
        return {"available": False, "note": "Хайх үг оруулна уу.", "results": []}

    emb = _embedder()
    matrix, keys = (None, None)
    if emb is not None:
        matrix, keys = _load_matrix()

    if emb is None or matrix is None:
        # Fallback: энгийн substring хайлт
        q = query.lower()
        hits = [a for a in history.get_all_articles(limit=3000) if q in a["title"].lower()]
        return {
            "available": True, "method": "keyword",
            "note": ("Embedding индекс бэлэн биш тул үгэн хайлт хийв. "
                     "sentence-transformers суусан бол хэдэн минутын дараа "
                     "семантик хайлт идэвхжинэ."),
            "results": [_fmt(a, None) for a in hits[:top_n]],
        }

    import numpy as np
    qv = emb.encode([query], show_progress_bar=False)[0].astype(np.float32)
    qv = qv / max(float(np.linalg.norm(qv)), 1e-9)
    sims = matrix @ qv
    order = np.argsort(-sims)[:top_n * 2]
    picked_keys = [keys[i] for i in order if sims[i] >= 0.35][:top_n]
    sim_by_key = {keys[i]: float(sims[i]) for i in order}
    arts = history.articles_by_keys(picked_keys)
    return {
        "available": True, "method": "semantic",
        "indexed": history.embeddings_count(),
        "results": [_fmt(a, round(sim_by_key.get(a["key"], 0), 3)) for a in arts],
    }


def _fmt(a: dict, similarity) -> dict:
    return {
        "title": a["title"], "link": a["link"], "source": a["source"],
        "date": time.strftime("%Y-%m-%d", time.localtime(a.get("first_seen", 0))),
        "similarity": similarity,
    }


def status() -> dict:
    total = len(history.get_all_articles(limit=100000))
    return {
        "indexed": history.embeddings_count(),
        "total_articles": total,
        "model_ready": _state["matrix"] is not None or history.embeddings_count() > 0,
    }
