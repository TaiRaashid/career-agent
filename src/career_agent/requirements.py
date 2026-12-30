"""Local qualification checks. Optional signals never deduct points."""

import re

OPTIONAL = re.compile(
    r"\b(prefer(?:red|ably|ence)?|optional|nice.to.have|desired|bonus|a plus|"
    r"not required|advantageous)\b"
)
MUST = re.compile(r"\b(must|required|requires?|minimum|mandatory|at least|essential)\b")
YEARS = re.compile(r"\b(\d{1,2})(?:\s*(?:[-\u2013]|to)\s*(\d{1,2}))?\+?\s*(?:years?|yrs?)\b")
DEGREES = {
    "Doctorate": r"ph\.?d|doctorate",
    "Master's": r"master'?s?|m\.?tech|m\.?sc|m\.?c\.?a|master of computer applications",
    "Bachelor's": r"bachelor'?s?|b[. ]?tech|b\.?sc|b\.?c\.?a|b\.e|BE|bachelor of engineering",
}
DEGREE = re.compile(
    r"\b(?:BE|(?i:b\.e|b[. ]?tech|b\.?c\.?a|m\.?c\.?a|ph\.?d|doctorate|"
    r"master'?s?|bachelor'?s?))\b"
)


def clauses(text):
    optional = mandatory = False
    for line in text.splitlines():
        if re.fullmatch(
            r"(?i)\s*(?:preferred qualifications|nice.to.have|requirements|"
            r"minimum qualifications|optional|required skills):?\s*",
            line,
        ):
            optional = bool(OPTIONAL.search(line.lower()))
            mandatory = not optional
            continue
        for part in re.split(
            r"[;!?]|\.\s+(?=[A-Z])|,\s*(?=but |required |mandatory |must |\d+ )", line
        ):
            low = part.lower()
            preferred = bool(OPTIONAL.search(low) or (optional and not MUST.search(low)))
            if mandatory and not preferred and not MUST.search(low):
                part = "Required skills: " + part.strip()
            yield part, preferred


def experience(text):
    for part, preferred in clauses(text):
        low = part.lower()
        if "no experience required" in low or "no prior experience required" in low:
            return 0, None
        if preferred:
            continue
        m = YEARS.search(low)
        if m and (MUST.search(low) or re.search(r"experience|years? in |yrs? in ", low)):
            return int(m[1]), int(m[2]) if m[2] else None
        if re.search(r"\b(freshers?|fresh graduates?|no experience required)\b", low):
            return 0, None
    return None, None


def levels(text):
    return {
        name
        for name, pattern in DEGREES.items()
        if re.search(r"\b(?:" + pattern + r")\b", text, re.I if name != "Bachelor's" else 0)
    }


def checks(profile, body, missing):
    gaps = []
    preferred = []
    minimum, _ = experience(body)
    if minimum:
        if profile.years is None:
            gaps.append(f"{minimum}+ years requested; experience unknown")
        elif profile.years < minimum:
            gaps.append(f"{minimum}+ years requested; reported {profile.years:g}")
    education = " ".join(
        s
        for s in profile.qualifications
        if not re.search(r"\b(no|not|without|pursuing|expected|planning)\b", s, re.I)
    )
    degrees = levels(education.lower()) | levels(education)
    specific = {
        "BE": r"\bBE\b|\bb\.e\b|bachelor of engineering",
        "BTech": r"\bb[. ]?tech\b|bachelor of technology",
        "BCA": r"\bb\.?c\.?a\b|bachelor of computer applications",
        "MCA": r"\bm\.?c\.?a\b|master of computer applications",
    }

    def codes(value):
        return {
            code
            for code, pattern in specific.items()
            if re.search(pattern, value) or re.search(pattern, value.lower())
        }

    for part, optional in clauses(body):
        low = part.lower()
        if optional:
            preferred.append(part.strip()[:180])
            continue
        if (
            re.search(r"\b(?:must be |currently |be )enrolled\b|current student", low)
            and profile.enrolled is not True
        ):
            gaps.append(
                "Enrollment unknown" if profile.enrolled is None else "Not currently enrolled"
            )
        if (
            "internship" in low
            and ("availab" in low or "commit" in low)
            and profile.internship_available is not True
        ):
            gaps.append(
                "Internship availability unconfirmed"
                if profile.internship_available is None
                else "Unavailable for internship"
            )
        if re.search(r"graduat|class of|batch", low):
            years = re.findall(r"\b20\d\d\b", low)
            if years and str(profile.graduation_year) not in years:
                gaps.append("Check graduation cohort " + "/".join(years))
        if MUST.search(low) and DEGREE.search(part):
            required = levels(low) | levels(part)
            requested = codes(part)
            if (
                requested
                and requested.isdisjoint(codes(education))
                and not re.search(r"equivalent|or (?:a )?bachelor|or (?:a )?master", low)
            ):
                gaps.append(" or ".join(sorted(requested)) + " requirement not established")
            elif required and required.isdisjoint(degrees):
                gaps.append(" or ".join(sorted(required)) + " requirement not established")
        if not MUST.search(low):
            continue
        for skill in missing:
            if re.search(
                r"\b(?:must know|requires?|required skills?)[: ]+"
                + re.escape(skill.lower())
                + r"(?!\w)|(?<!\w)"
                + re.escape(skill.lower())
                + r" (?:is )?(?:required|mandatory|a must)\b",
                low,
            ):
                gaps.append(skill + " required but not evidenced")
    return list(dict.fromkeys(gaps)), preferred[:8]


def passages(description):
    category = "unspecified"
    result = []
    for line in (description or "")[:30000].splitlines():
        for clause in re.split(r"(?<=[.!?])\s+|;", line):
            clause = clause.strip(" •-\t")
            if not clause:
                continue
            low = clause.lower()
            if re.fullmatch(r"(key |main )?(responsibilities|duties|what you.ll do):?", low):
                category = "responsibility"
                continue
            if re.fullmatch(
                r"(minimum qualifications|requirements|required skills|"
                r"preferred qualifications|preferred skills|nice to have):?",
                low,
            ):
                category = "preferred" if OPTIONAL.search(low) else "mandatory"
                continue
            kind = category
            if OPTIONAL.search(low):
                kind = "preferred"
            elif MUST.search(low) or "requirements:" in low:
                kind = "mandatory"
            elif re.match(
                r"(build|maintain|design|develop|implement|you will|responsibilities)", low
            ):
                kind = "responsibility"
            result.append((kind, clause[:500]))
    return result[:60]
