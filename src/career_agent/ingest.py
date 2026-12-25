"""Run only explicit refreshes. Report counts, skipped sources, errors and timing."""

import argparse
import asyncio
import json
from typing import get_args

from .feeds import Region, Role
from .ingestion import refresh


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=get_args(Role), default="software engineer")
    parser.add_argument("--region", choices=get_args(Region), default="India")
    parser.add_argument("--source", action="append", help="Repeat for each source key")
    args = parser.parse_args()
    result = asyncio.run(refresh(args.source, args.role, args.region))
    print(json.dumps(result, indent=2))
    if result["errors"] or (args.source and not result["counts"]):
        raise SystemExit(1)
