import argparse
import asyncio

from career_agent.agent_eval import evaluate, metrics

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    rows = asyncio.run(evaluate(parser.parse_args().live))
    for row in rows:
        print(row)
    print(metrics(rows))
