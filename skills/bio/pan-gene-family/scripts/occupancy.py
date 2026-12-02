"""Summarize one physical endpoint from explicit calls on an independent target panel."""
import argparse
import csv
from fractions import Fraction
from pathlib import Path
import sys


def summarize(materials, rows):
    if not materials or "" in materials or len(set(materials)) != len(materials):
        raise ValueError("panel requires unique, nonempty material IDs")
    panel = set(materials)
    calls = {}
    for row in rows:
        material, locus, state = (row[key] for key in ("material", "locus", "state"))
        if material not in panel or not locus or state not in {"present", "absent", "unknown"}:
            raise ValueError(f"invalid call: {row}")
        states = calls.setdefault(locus, {})
        if material in states:
            raise ValueError(f"duplicate call: {material} {locus}")
        states[material] = state
    if not calls:
        raise ValueError("empty locus registry in calls")
    for locus, states in sorted(calls.items()):
        if states.keys() != panel:
            raise ValueError(f"incomplete panel for {locus}; explicitly mark unknowns")
        n = len(panel)
        present = sum(value == "present" for value in states.values())
        callable_count = n - sum(value == "unknown" for value in states.values())
        yield (locus, present, callable_count, n,
               Fraction(present, callable_count) if callable_count else "NA",
               Fraction(present, n), Fraction(present + n - callable_count, n))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path, help="One target ID per line, no header")
    parser.add_argument("calls", type=Path, help="TSV: material, locus, state")
    args = parser.parse_args()
    with args.calls.open() as handle:
        rows = list(summarize(args.panel.read_text().splitlines(), csv.DictReader(handle, delimiter="\t")))
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("locus", "P", "C", "N", "callable_frequency", "lower_bound", "upper_bound"))
    writer.writerows(rows)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError) as error:
        sys.exit(str(error))
