"""Opt-in synthetic local planning benchmark."""

import asyncio
from statistics import mean
from time import perf_counter

from career_agent.local_model import Planner, Settings


async def main():
    planner = Planner(Settings())
    if not await planner.healthy():
        raise SystemExit("Local model unavailable")
    for native in (True, False):
        times = []
        valid = correct = 0
        for goal, target in [
            ("Find backend internships in India by keyword", "search_jobs"),
            ("Rank all jobs against my resume", "match_jobs"),
            ("Search for FastAPI by keyword", "search_jobs"),
            ("Match my profile to suitable openings", "match_jobs"),
            ("Search for Java developer by keyword", "search_jobs"),
        ]:
            start = perf_counter()
            try:
                action, tokens = await planner.choose(goal, [], 0, native)
                valid += 1
                correct += action.tool == target
                print(action, tokens)
            except Exception as exc:
                print(type(exc).__name__)
            times.append(round(perf_counter() - start, 2))
        print("native" if native else "schema", valid, correct, times, mean(times))


if __name__ == "__main__":
    asyncio.run(main())
