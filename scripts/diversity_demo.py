"""Compare local ranking budgets and employer coverage without sending any data."""

import json

from career_agent import results, storage
from career_agent.profile import Profile


def main():
    profile = Profile(
        skills=["Python", "SQL", "REST", "Git", "Docker"],
        roles=["backend developer", "software engineer"],
        locations=["India"],
        level="entry",
        years=0,
    )
    indexed, _, revision = storage.overview()
    for size in [200, 500, None]:
        ranked = results.cached({}, profile, revision, size is None, size, 0)
        coverage = {}
        for cap in [0, 1, 2, 5]:
            main, groups = results.diversify(ranked.matches, cap)
            coverage[cap or "pure"] = len({m.job.company.casefold() for m in main[:25]})
        print(
            json.dumps(
                dict(
                    per_pass=size or "exhaustive",
                    indexed=indexed,
                    evaluated=ranked.evaluated,
                    eligible=ranked.eligible,
                    matches=len(ranked.matches),
                    employers=len(groups),
                    employers_first_25=coverage,
                )
            )
        )


if __name__ == "__main__":
    main()
