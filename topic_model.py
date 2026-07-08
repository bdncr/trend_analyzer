"""BERTopic + олон хэлний embedding-д суурилсан сэдэв илрүүлэлт.

Гарчгуудыг утгаар нь кластерлаж сэдэв болгоно — дагавар, үгийн хувилбарын
асуудлыг embedding загвар өөрөө шийднэ.

Анхаар: АНХНЫ дуудлагад embedding загвар (~500MB) интернэтээс татагдана
(1-3 минут). Дараа нь диск дээрээс ачаалагдаж хурдан ажиллана.
"""
import hashlib
import time

from analyzer import tokenize_mn

_state = {"embedder": None, "result": None, "result_key": "", "result_time": 0.0}
RESULT_TTL = 600
EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


def _get_embedder():
    if _state["embedder"] is None:
        from sentence_transformers import SentenceTransformer
        _state["embedder"] = SentenceTransformer(EMBED_MODEL)
    return _state["embedder"]


def extract_topics(articles: list[dict], baseline_articles: list[dict] | None = None,
                   baseline_days: float = 7.0) -> dict:
    """Мэдээнүүдийг сэдвээр кластерлаж, өсөлтийн эрчтэй нь хамт буцаана."""
    docs = [a["title"] for a in articles]
    if len(docs) < 8:
        return {"available": False,
                "note": f"Сэдэв ялгахад мэдээ цөөн байна ({len(docs)}, 8+ хэрэгтэй)."}

    # Кэш: ижил гарчгуудад дахин тооцохгүй
    key = hashlib.md5(("|".join(sorted(docs))).encode()).hexdigest()
    if _state["result_key"] == key and time.time() - _state["result_time"] < RESULT_TTL:
        return _state["result"]

    try:
        from bertopic import BERTopic
        from hdbscan import HDBSCAN
        from sklearn.feature_extraction.text import CountVectorizer
        from umap import UMAP
    except ImportError as e:
        return {"available": False,
                "note": f"Сан суулгаагүй байна: pip install bertopic sentence-transformers ({e})"}

    try:
        embedder = _get_embedder()
        embeddings = embedder.encode(docs, show_progress_bar=False)

        n = len(docs)
        umap_model = UMAP(
            n_neighbors=max(2, min(10, n - 2)),
            n_components=max(2, min(5, n - 2)),
            min_dist=0.0, metric="cosine", random_state=42,
        )
        hdbscan_model = HDBSCAN(min_cluster_size=2, metric="euclidean", prediction_data=True)
        vectorizer = CountVectorizer(tokenizer=tokenize_mn, lowercase=False,
                                     ngram_range=(1, 2), min_df=1)
        model = BERTopic(umap_model=umap_model, hdbscan_model=hdbscan_model,
                         vectorizer_model=vectorizer, calculate_probabilities=False,
                         verbose=False)
        topics, _ = model.fit_transform(docs, embeddings)

        # Суурь үеийн (өмнөх 7 хоног) мэдээг ижил сэдвүүдэд хуваарилж burst тооцно
        base_counts: dict[int, int] = {}
        base_docs = [a["title"] for a in (baseline_articles or [])]
        if base_docs:
            base_emb = embedder.encode(base_docs, show_progress_bar=False)
            base_topics, _ = model.transform(base_docs, base_emb)
            for t in base_topics:
                t = int(t)
                base_counts[t] = base_counts.get(t, 0) + 1

        out = []
        for tid in sorted(set(topics)):
            if tid == -1:  # кластерт ороогүй "шуугиан"
                continue
            idxs = [i for i, t in enumerate(topics) if t == tid]
            arts = [articles[i] for i in idxs]
            words = [w for w, _ in (model.get_topic(tid) or [])[:4] if w]
            srcs = sorted({a["source"] for a in arts})
            base_daily = base_counts.get(tid, 0) / max(baseline_days, 1.0)
            burst = (len(arts) + 1.0) / (base_daily + 1.0)
            score = len(arts) * (1 + 0.3 * (len(srcs) - 1))
            if base_docs:
                score *= burst
            out.append({
                "label": ", ".join(words) or f"Сэдэв {tid}",
                "keywords": words,
                "count": len(arts),
                "burst": round(burst, 2),
                "is_new": bool(base_docs) and base_counts.get(tid, 0) == 0,
                "sources": srcs,
                "score": round(score, 1),
                "articles": [{"title": a["title"], "link": a["link"]} for a in arts[:4]],
            })
        out.sort(key=lambda x: -x["score"])

        result = {"available": True, "topics": out, "has_baseline": bool(base_docs),
                  "noise_count": sum(1 for t in topics if t == -1)}
        _state.update(result=result, result_key=key, result_time=time.time())
        return result
    except Exception as e:
        return {"available": False, "note": f"BERTopic алдаа: {e}"}
