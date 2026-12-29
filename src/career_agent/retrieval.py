"""Local-only MiniLM and SQLite FTS5 evidence ranking."""

import hashlib
import re
from functools import lru_cache

from pydantic import BaseModel

from .evidence import ROOT, Status

REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FOLDER = ROOT / "minilm-1110a243"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": (
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"
    ),
}


def verified_file(data, filename):
    if hashlib.sha256(data).hexdigest() != FILES[filename]:
        raise ValueError("Unexpected encoder checksum")
    return data


class Encoder:
    version = REV + "/avx2-mean-256-v1"

    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer, weights = [
            verified_file((FOLDER / name.split("/")[-1]).read_bytes(), name) for name in FILES
        ]
        self.tokenizer = Tokenizer.from_str(tokenizer.decode())
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            weights, sess_options=options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        import numpy as np

        batch = self.tokenizer.encode_batch(texts)
        inputs = {
            name: np.asarray([getattr(b, attr) for b in batch], dtype=np.int64)
            for name, attr in (
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            )
        }
        hidden = self.session.run(None, inputs)[0]
        mask = inputs["attention_mask"][:, :, None].astype("float32")
        means = (hidden * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
        return means / np.maximum(np.linalg.norm(means, axis=1, keepdims=True), 1e-9)


@lru_cache(maxsize=1)
def encoder():
    return Encoder()


class Hit(BaseModel):
    eid: str
    document: str
    section: str
    body: str
    hash: str
    status: Status
    score: float = 0


def semantic(db, items, query, model):
    import numpy as np

    cache = {
        h: np.frombuffer(blob, dtype="float32")
        for h, blob in db.execute(
            "SELECT hash,data FROM vectors WHERE version=?", (model.version,)
        )
    }
    missing = list({r.hash: r for r in items if r.hash not in cache}.values())
    for start in range(0, len(missing), 12):
        block = missing[start : start + 12]
        vectors = model.encode([r.body for r in block])
        with db:
            for item, v in zip(block, vectors, strict=True):
                cache[item.hash] = v
                db.execute(
                    "INSERT OR REPLACE INTO vectors VALUES(?,?,?)",
                    (item.hash, model.version, v.astype("float32").tobytes()),
                )
    scores = np.stack([cache[r.hash] for r in items]) @ model.encode([query])[0]
    return [items[i] for i in np.argsort(-scores, kind="stable")]


def retrieve(library, query, mode="hybrid", limit=5, section=None, verified=True, model=None):
    if mode not in ("bm25", "semantic", "hybrid"):
        raise ValueError("Unknown retrieval method")
    db = library.db
    rows = db.execute(
        """SELECT c.id,c.eid,c.body,c.hash,e.section,e.document,e.status
        FROM chunks c JOIN evidence e ON c.eid=e.id
        WHERE (?=0 OR e.status='verified') ORDER BY e.id,c.id""",
        (verified,),
    )
    items = {r["id"]: Hit.model_validate(dict(r)) for r in rows}
    if not items:
        return [], mode
    words = list(dict.fromkeys(re.findall(r"\w{2,}", query.casefold())))[:60]
    pools = []
    if mode != "semantic":
        phrase = " OR ".join('"' + w + '"' for w in words)
        ids = (
            db.execute(
                "SELECT rowid FROM lex WHERE lex MATCH ? ORDER BY bm25(lex),rowid", (phrase,)
            )
            if words
            else []
        )
        pools.append([items[i] for (i,) in ids if i in items])
    if mode != "bm25":
        try:
            pools.append(semantic(db, list(items.values()), query, model or encoder()))
        except Exception:
            if mode == "semantic":
                raise
            mode = "bm25"
    candidates = {}
    for pool in pools:
        for rank, item in enumerate(pool, 1):
            item.score += 1 / (10 + rank)
            candidates[item.hash, item.eid] = item

    def weight(item):
        bonus = 1.0
        if mode == "hybrid":
            bonus *= 1.15 if item.section == section else 1
            bonus *= {"verified": 1.2, "unverified": 1, "inferred": 0.6}[item.status]
        return item.score * bonus

    result = []
    used = set()
    while candidates and len(result) < limit:
        best = max(
            candidates.values(),
            key=lambda x: weight(x) * (0.65 if mode == "hybrid" and x.section in used else 1),
        )
        result.append(best)
        used.add(best.section)
        candidates = {
            k: v for k, v in candidates.items() if v.eid != best.eid and v.hash != best.hash
        }
    return result, mode
