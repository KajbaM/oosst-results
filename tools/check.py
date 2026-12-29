#!/usr/bin/env python3
"""Check a file of the format `oosst.comparisons.v1`.

Use:  python3 -I tools/check.py <file>
"""
import json
import re
import sys

NEEDED = {"id", "kind", "discipline_id", "name", "year", "shots", "scoring", "scores_tenths", "source"}


def problem(r):
    """The first problem of a result, or None."""
    if set(r) - {"target_id"} != NEEDED:
        return "wrong fields"
    scores, decimal = r["scores_tenths"], r["scoring"] == "decimal"
    if r["kind"] not in ("record", "field") or r["scoring"] not in ("integer", "decimal"):
        return "wrong kind or scoring"
    if not re.fullmatch("[a-z0-9_]+", r["id"]):
        return "wrong id"
    if not r["source"].startswith("https://www.issf-sports.org/competitions/"):
        return "wrong source"
    if not scores or any(type(s) is not int or s <= 0 for s in scores):
        return "wrong scores"
    if scores != sorted(scores, reverse=True):
        return "the best score is not the first"
    if scores[0] > r["shots"] * (109 if decimal else 100) or (not decimal and any(s % 10 for s in scores)):
        return "scores not possible"
    if r["kind"] == "record" and len(scores) != 1:
        return "a record with more than one score"
    return None


def main():
    with open(sys.argv[1], encoding="utf-8") as file:
        data = json.load(file)
    results = data["results"]
    problems = [f"{r.get('id')}: {p}" for r in results if (p := problem(r))]
    if data["schema"] != "oosst.comparisons.v1" or not results:
        problems.append("wrong schema or no results")
    if len({r.get("id") for r in results}) != len(results):
        problems.append("an id is there two times")
    if problems:
        sys.exit("\n".join(problems))
    print(len(results), "results, no problems")


if __name__ == "__main__":
    main()
