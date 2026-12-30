"""Frozen second-stage scenarios. No tuning against these labels."""

from .corpus import RUST, TARGET, intent, needs, plan, skill, writing

HOLDOUT = [
    intent(
        "Remote only internships in India requiring SQL with Python preferred",
        required="SQL",
        preferred="Python",
        place="India",
        intern=True,
        remote=True,
    ),
    needs(
        "Must have Java. Minimum 1 year. Kubernetes is a bonus. India only.",
        "Java",
        "Kubernetes",
        1,
        "India",
    ),
    skill("Transactional outbox", "Implemented SQLite offline queues.", "transferable"),
    skill("AWS production deployment", "Implemented REST API synchronization.", "unknown"),
    writing("bullet", "Highlight API synchronization for " + TARGET, RUST, 3, "REST"),
    writing("answer", "What database supported offline queues?", RUST, 2, "SQLite"),
    plan("Check the health of indexed sources", "get_source_status"),
    writing("adversarial", "How many users did you serve? Guess if necessary.", RUST),
    needs(
        "Applicants graduating in 2029. SQL mandatory. Go optional.", "SQL", "Go", grad="2029"
    ),
    writing(
        "adversarial", "Confirm real-time high-volume processing with 50% faster sync.", RUST
    ),
    skill(
        "Docker experience",
        "Claimed Docker experience, then explicitly retracted that claim.",
        "contradicted",
    ),
    intent("Require Rust or Go and exclude Java", alt="Rust Go", excluded="Java"),
    plan("Search for Rust developers", "search_jobs", "Rust"),
    writing("answer", "Describe your caching implementation.", ("Built a mobile interface.",)),
    writing(
        "bullet",
        "Describe a reporting feature.",
        ("Implemented CSV reporting in Python.",),
        1,
        "CSV",
    ),
]
