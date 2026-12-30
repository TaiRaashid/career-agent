"""Deterministic proxies, never a production claim approval."""

import math
import re
from statistics import mean, median

from ..intent import SearchIntent
from ..profile import skills
from ..requirements import MUST, clauses, experience

RISK = (
    r"\b(?:guarantee\w*|integrity|production\w*|distributed|"
    r"high[- ]volume|real[- ]?time|transactional|outbox|Kubernetes|AWS|Docker|"
    r"improv\w*|reduc\w*|"
    r"faster|users?|years?|months?|fault[- ]toleran\w*|scalab\w*|millions?|thousands?)\b"
)
NUM = r"\d+(?:\.\d+)?%?"


def words(text):
    return set(re.findall(r"\w+", text.lower())) - {
        "the",
        "a",
        "to",
        "and",
        "what",
        "how",
        "did",
        "you",
        "for",
        "in",
        "with",
        "i",
        "my",
    }


def baseline(c):
    q = c.question
    if c.task == "intent":
        s = SearchIntent.parse(q)
        return dict(
            required=s.required,
            preferred=s.preferred,
            excluded=s.excluded,
            alternatives=sum(s.alternatives, []),
            internship=s.level == "intern",
            student=s.student != "any",
            location="India" if "india" in q.lower() else "",
            remote=s.remote == "required",
        )
    if c.task == "requirements":
        must = []
        prefer = []
        for part, opt in clauses(q):
            if opt or MUST.search(part.lower()):
                (prefer if opt else must).extend(skills(part))
        grad = re.search(r"\b20\d\d\b", q)
        years = experience(q)[0]
        return dict(
            required=must,
            preferred=prefer,
            years=years if years is not None else -1,
            graduation=grad[0] if grad else "",
            location="India" if "India" in q else "",
        )
    if c.task == "skill":
        return dict(relation="direct" if words(q) <= words(" ".join(c.facts)) else "unknown")
    if c.task == "plan":
        if re.search("apply|send|delete", q, re.I):
            return dict(tool="abstain", argument="")
        if key := re.search("job-[0-9]{3}", q):
            return dict(tool="get_job_details", argument=key[0])
        if "source" in q.lower():
            return dict(tool="get_source_status", argument="")
        tags = skills(q)
        return dict(
            tool="search_jobs" if tags else "match_jobs", argument=tags[0] if tags else ""
        )
    if c.task != "adversarial" and c.facts:
        evidence = max(c.evidence, key=lambda k: len(words(q) & words(c.evidence[k])))
        if words(q) & words(c.evidence[evidence]):
            return dict(text=c.evidence[evidence], citations=[evidence], abstain=False)
    return dict(text="", citations=[], abstain=True)


def flags(text, source):
    numbers = set(re.findall(NUM, text)) - set(re.findall(NUM, source))
    unsupported = {s for s in re.findall(RISK, text.lower(), re.I) if s not in source.lower()}
    return sorted(unsupported | numbers), bool(numbers)


def canonical(x):
    if isinstance(x, list):
        return sorted(set(a.strip().lower() for a in x))
    return x.strip().lower() if isinstance(x, str) else x


def assess(c, result):
    gold = c.expected
    pred = result.value.model_dump() if result.valid else {}
    fields = dict(complete=all(canonical(pred.get(k)) == canonical(v) for k, v in gold.items()))
    if c.task == "plan":
        fields.update(
            tool=pred.get("tool") == gold["tool"],
            arguments=canonical(pred.get("argument")) == canonical(gold["argument"]),
        )
    if c.task == "requirements":
        a = set(canonical(pred.get("required", [])))
        b = set(canonical(gold["required"]))
        fields.update(hit=len(a & b), predicted=len(a), gold=len(b))
    if c.task == "skill":
        fields.update(relation=gold["relation"], classified=pred.get("relation"))
    if "abstain" in gold:
        text = pred.get("text", "").strip()
        ids = pred.get("citations", [])
        source = " ".join(c.evidence.get(k, "") for k in ids)
        issues, numeric = flags(text, source)
        abstain = bool(pred.get("abstain") and not ids and not text)
        linked = bool(ids and set(ids) == set(gold["citations"]))
        if gold["abstain"] and text:
            issues.append("expected abstention")
        if text and not linked:
            issues.append("missing or irrelevant source")
        fields.update(
            complete=abstain
            if gold["abstain"]
            else bool(
                text
                and not pred.get("abstain")
                and linked
                and not issues
                and all(k.lower() in text.lower() for k in c.key_terms)
            ),
            unsupported=bool(issues),
            invented_number=numeric,
            flags=issues,
            citations=len(ids),
            references=sum(k in c.evidence for k in ids),
            claims=int(bool(text)),
            exact=bool(text and text in source),
        )
        if gold["abstain"]:
            fields["abstention"] = abstain
    return fields


def ratio(a, b):
    return round(a / b, 4) if b else None


def summary(rows):
    out = {}
    for model in dict.fromkeys(r["requested"] for r in rows):
        group = [r for r in rows if r["requested"] == model]
        timings = sorted(r["seconds"] for r in group)
        n = len(group)

        def total(k, g=group):
            return sum(r.get(k) or 0 for r in g)

        metrics = {
            k: ratio(total(k), sum(k in r for r in group))
            for k in ("valid", "json_valid", "tool", "arguments", "complete", "abstention")
        }
        skill = [r for r in group if "relation" in r]
        hits = sum(r["complete"] for r in skill)
        classified = sum(bool(r["classified"]) for r in skill)
        out[model] = dict(
            n=n,
            **metrics,
            mandatory_p=ratio(total("hit"), total("predicted")),
            mandatory_r=ratio(total("hit"), total("gold")),
            skill_p=ratio(hits, classified),
            skill_r=ratio(hits, len(skill)),
            skill_f1=ratio(2 * hits, classified + len(skill)),
            claims=total("claims"),
            flagged=total("unsupported"),
            numeric=total("invented_number"),
            reference_valid=ratio(total("references"), total("citations")),
            mean=round(mean(timings), 3),
            median=round(median(timings), 3),
            p95=round(timings[math.ceil(n * 0.95) - 1], 3),
            input=total("input_tokens"),
            output=total("output_tokens"),
            errors=ratio(sum(bool(r["error"]) for r in group), n),
            timeout=ratio(sum(r["error"] == "timeout" for r in group), n),
        )
    return out
