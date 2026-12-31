#!/usr/bin/env python3
"""Summarise results/t3_burst.csv: mean, spread and 95% confidence interval.

    python3 scripts/summarize.py results/t3_burst.csv
    python3 scripts/summarize.py results/t3_burst.csv --compare coalesce_50ms priority_50ms
"""
import argparse
import csv
import math
import sys
from collections import defaultdict

# two-sided 95% Student t values for 1..30 degrees of freedom
T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
       2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
       2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def t_value(df):
    df = int(round(df))
    if df < 1:
        return float("nan")
    return T95[df - 1] if df <= len(T95) else 1.96


def describe(values):
    n = len(values)
    mean = sum(values) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0
    half = t_value(n - 1) * sd / math.sqrt(n) if n > 1 else float("nan")
    ordered = sorted(values)
    median = (ordered[n // 2] if n % 2 else
              (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0)
    return {"n": n, "mean": mean, "sd": sd, "ci": half, "median": median,
            "min": ordered[0], "max": ordered[-1]}


def compare(a, b):
    """Welch comparison: difference of means (b - a) with a 95% interval."""
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0:
        return {"diff": mb - ma, "low": mb - ma, "high": mb - ma,
                "percent": 100.0 * (mb - ma) / ma if ma else float("nan")}
    df = (va / len(a) + vb / len(b)) ** 2 / (
        (va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
    half = t_value(df) * se
    return {"diff": mb - ma, "low": mb - ma - half, "high": mb - ma + half,
            "percent": 100.0 * (mb - ma) / ma if ma else float("nan")}


def load(path, column):
    groups = defaultdict(list)
    with open(path) as handle:
        for row in csv.DictReader(handle):
            if row.get(column) in (None, ""):
                continue
            key = (row["policy"], int(row["failures"]),
                   int(row["groups_per_service"]))
            groups[key].append(float(row[column]))
    return groups


def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv_file")
    p.add_argument("--column", action="append",
                   help="column to summarise (default: p1_outage_ms, p3_outage_ms)")
    p.add_argument("--compare", nargs=2, metavar=("POLICY_A", "POLICY_B"))
    args = p.parse_args()
    for column in args.column or ["p1_outage_ms", "p3_outage_ms"]:
        groups = load(args.csv_file, column)
        if not groups:
            continue
        print("\n%s (ms)" % column)
        print("| policy | failures | groups | n | mean | sd | 95% CI | median | min-max |")
        print("|---|---|---|---|---|---|---|---|---|")
        for key in sorted(groups, key=lambda k: (k[1], k[2], k[0])):
            d = describe(groups[key])
            print("| %s | %d | %d | %d | %.0f | %.0f | +/-%.0f | %.0f | %.0f-%.0f |"
                  % (key[0], key[1], key[2], d["n"], d["mean"], d["sd"],
                     d["ci"], d["median"], d["min"], d["max"]))
        if args.compare:
            name_a, name_b = args.compare
            for key in sorted(groups):
                if key[0] != name_a:
                    continue
                other = (name_b, key[1], key[2])
                if other in groups and len(groups[key]) > 1 and len(groups[other]) > 1:
                    c = compare(groups[key], groups[other])
                    print("  %s vs %s, failures=%d groups=%d: %+.0f ms (%+.0f%%), 95%% CI %.0f to %.0f"
                          % (name_b, name_a, key[1], key[2], c["diff"],
                             c["percent"], c["low"], c["high"]))


if __name__ == "__main__":
    sys.exit(main())
