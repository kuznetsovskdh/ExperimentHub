"""Reproduce the Monte Carlo table in docs/DESIGN.md from the repository root."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from stats.design import allocate_strata, compare_arms, ratio_test, sequential, stratified, welch


def study(runs=10000, seed=2027):
    rng = np.random.default_rng(seed)
    looks = [50, 100, 150, 200, 250]
    counts = dict(fixed=0, peeking=0, spending=0, ratio_coverage=0, multi_fwer=0,
                  stratified_fpr=0, unbalanced=0)
    cohort = {i: i % 2 for i in range(100)}
    for _ in range(runs):
        a, b, c = rng.normal(size=(3, looks[-1]))
        counts["fixed"] += welch(a, b, .05)["reject"]
        counts["peeking"] += any(welch(a[:n], b[:n], .05)["reject"] for n in looks)
        counts["spending"] += sequential(a, b, looks)["reject"]
        arms = compare_arms(a, {"B": b, "C": c})
        counts["multi_fwer"] += any(t["reject"] for t in arms.values())

        # Independent users, repeated impressions with heterogeneous CTR.
        samples = []
        for lift in [0, .02]:
            d = rng.poisson(8, size=250)
            rate = rng.uniform(.05, .25, size=250) + lift
            samples.append(np.column_stack((rng.binomial(d, rate), d)))
        low, high = ratio_test(*samples)["ci"]
        counts["ratio_coverage"] += low <= .02 <= high

        arms = allocate_strata(cohort, int(rng.integers(2**32)))
        values = {arm: {0: [], 1: []} for arm in ("control", "treatment")}
        for i, key in cohort.items():
            values[arms[i]][key].append(float(a[i] + 5 * key))
        counts["unbalanced"] += any(len(x) != 25 for x in values["control"].values())
        counts["stratified_fpr"] += stratified(**values)["reject"]
    return dict(seed=seed, runs=runs, looks=looks,
                rates={k: round(float(v) / runs, 6) for k, v in counts.items()})


if __name__ == "__main__":
    print(json.dumps(study(), indent=2))
