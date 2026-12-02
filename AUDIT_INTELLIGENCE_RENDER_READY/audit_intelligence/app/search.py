from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def search_documents(question: str, documents: list, limit: int = 5):
    usable = [d for d in documents if (d.title or d.text)]
    if not usable:
        return []
    corpus = [f"{d.title}\n{d.category}\n{d.number}\n{d.text}" for d in usable]
    try:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), max_features=50000)
        matrix = vectorizer.fit_transform(corpus + [question])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    except ValueError:
        return []
    ranked = sorted(zip(usable, scores), key=lambda x: x[1], reverse=True)[:limit]
    return [{"document": d, "score": float(score)} for d, score in ranked if score >= 0.05]
