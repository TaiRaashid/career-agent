"""Compare job retrieval on Phase 9's frozen labels, without touching the job index."""

import time
from collections import defaultdict
from statistics import mean

from . import semantic
from .evidence import Evidence, Library
from .personal_eval import CASES, POSTINGS, fixture, score
from .rag_eval import peak_mb
from .recommend import Memory, rank
from .retrieval import retrieve


def compare():
    metrics = defaultdict(list)
    times = defaultdict(list)
    cache = Library()
    for i, (_, title, body, _) in enumerate(POSTINGS, 1):
        cache.put(Evidence(id=f"job-{i:03}", original=title + " " + body, status="verified"))
    for case in CASES:
        journal, pool = fixture(case, "cold")
        query = " ".join([case[3], "Engineer", *case[1]])
        start = time.perf_counter()
        base = rank(pool, Memory.read(journal, mode="baseline"))
        times["rules"].append(time.perf_counter() - start)
        lookup = {p.match.job.job_id: p for p in base}
        texts = {e.id: e.original for e in cache.records()}
        metrics["rules"].append(score(base, case[-1]))
        start = time.perf_counter()
        sims = semantic.similarities(query, [texts[k] for k in lookup])
        ordered = sorted(
            zip(sims, base, strict=True),
            key=lambda pair: -(pair[1].score + round(0.1 * (100 * pair[0] - pair[1].score))),
        )
        times["lsa"].append(time.perf_counter() - start)
        metrics["lsa"].append(score([p for _, p in ordered], case[-1]))
        for mode in ("bm25", "semantic", "hybrid"):
            start = time.perf_counter()
            hits, used = retrieve(cache, query, mode=mode, limit=len(POSTINGS))
            if mode != used:
                raise RuntimeError("MiniLM unavailable")
            times[mode].append(time.perf_counter() - start)
            metrics[mode].append(
                score([lookup[h.eid] for h in hits if h.eid in lookup], case[-1])
            )
        journal.db.close()
    for mode, rows in metrics.items():
        print(
            mode,
            {k: round(mean(r[k] for r in rows), 4) for k in ("precision", "recall", "ndcg")},
            "ms",
            [round(t * 1000, 1) for t in times[mode]],
        )
    print(
        "vectors",
        cache.db.execute("select count(*) from vectors").fetchone()[0],
        "peak MiB",
        peak_mb(),
    )
    cache.db.close()


if __name__ == "__main__":
    compare()
