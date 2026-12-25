"""Optional local latent semantic analysis (TF-IDF projected onto corpus topics)."""

import re
from collections import Counter


def similarities(query, documents):
    import numpy as np

    def words(s):
        return Counter(re.findall(r"\b[a-z][a-z0-9+#]{2,}\b", s.casefold()))

    docs = [words(d[:6000]) for d in documents]
    frequency = Counter(w for d in docs for w in d)
    vocab = [w for w, n in frequency.most_common(1500) if 1 < n < len(docs) * 0.8][:512]
    if len(vocab) < 4 or len(docs) < 5:
        raise ValueError("Insufficient shared terms")
    idf = np.log((len(docs) + 1) / np.array([1 + frequency[w] for w in vocab]))

    def vector(d):
        return np.log1p([d[w] for w in vocab]) * idf

    matrix = np.array([vector(d) for d in docs])
    target = vector(words(query))
    if not target.any():
        raise ValueError("No shared terms")
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)
    _, _, vt = np.linalg.svd(matrix, full_matrices=False)
    basis = vt[: min(24, len(vt) // 2)].T
    jobs = matrix @ basis
    candidate = target @ basis
    norm = np.linalg.norm(jobs, axis=1) * np.linalg.norm(candidate)
    return np.clip(jobs @ candidate / np.maximum(norm, 1e-9), 0, 1).tolist()
