"""Inference on independent randomization units, never on raw event rows."""
from math import isclose, isfinite, sqrt
from statistics import NormalDist

import numpy as np
from scipy.special import stdtr, stdtrit

NORMAL = NormalDist()


def _summary(effect, variance, alpha, df=None):
    if not 0 < alpha < 1 or not isfinite(effect) or not isfinite(variance) or variance <= 0:
        raise ValueError("Проверьте alpha и дисперсию эффекта")
    se = sqrt(variance)
    statistic = abs(effect) / se
    if df is None:
        p = 2 * NORMAL.cdf(-statistic)
        critical = -NORMAL.inv_cdf(alpha / 2)
    else:
        p = float(2 * stdtr(df, -statistic))
        critical = float(-stdtrit(df, alpha / 2))
    return dict(effect=float(effect), se=se, p_value=p, alpha=alpha,
                ci=[float(effect - critical * se), float(effect + critical * se)],
                reject=p < alpha)


def _ratio(pairs):
    x = np.asarray(pairs, dtype=float)
    if x.ndim != 2 or x.shape[1] != 2 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Нужны минимум две пары (числитель, знаменатель) на группу")
    y, d = x.T
    if np.any(d < 0) or d.mean() <= 0:
        raise ValueError("Знаменатели должны быть неотрицательными с положительной суммой")
    ratio = y.sum() / d.sum()
    influence = (y - ratio * d) / d.mean()
    return float(ratio), float(influence.var(ddof=1) / len(x))


def ratio_test(control, treatment, alpha=.05):
    a, va = _ratio(control)
    b, vb = _ratio(treatment)
    return dict(control=a, treatment=b, **_summary(b - a, va + vb, alpha))


def _mean(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Нужны минимум два конечных наблюдения на группу")
    return float(x.mean()), float(x.var(ddof=1) / len(x))


def welch(a, b, alpha):
    ma, va = _mean(a)
    mb, vb = _mean(b)
    if va + vb <= 0:
        raise ValueError("Нулевая дисперсия в обеих группах")
    df = (va + vb)**2 / (va**2 / (len(a)-1) + vb**2 / (len(b)-1))
    return _summary(mb - ma, va + vb, alpha, df)


def sequential(control, treatment, looks, alpha=.05):
    """Fixed sample sizes per arm. Spend alpha in equal Bonferroni increments."""
    if (not looks or list(looks) != sorted(set(looks)) or min(looks) < 2
            or len(control) != len(treatment) or len(control) not in looks):
        raise ValueError("Задайте возрастающие размеры групп и передайте данные до планового среза")
    history = []
    for n in looks:
        if n > len(control):
            break
        test = welch(control[:n], treatment[:n], alpha / len(looks))
        history.append(dict(n=n, **test))
        if test["reject"]:
            break
    return dict(looks=history, planned=looks, alpha=alpha, reject=history[-1]["reject"],
                stop=history[-1]["reject"] or len(control) == looks[-1])


def stratified(control, treatment, weights=None, alpha=.05):
    """Group means standardized to common fixed or pooled stratum weights."""
    if not control or control.keys() != treatment.keys():
        raise ValueError("Страты в группах должны совпадать")
    if weights is None:
        sizes = {k: len(v) + len(treatment[k]) for k, v in control.items()}
        weights = {k: n / sum(sizes.values()) for k, n in sizes.items()}
    if (weights.keys() != control.keys() or not all(w > 0 for w in weights.values())
            or not isclose(sum(weights.values()), 1)):
        raise ValueError("Нужны положительные веса страт с суммой 1")
    effect = variance = df_denominator = 0.
    for key, w in weights.items():
        a, va = _mean(control[key])
        b, vb = _mean(treatment[key])
        effect += w * (b - a)
        variance += w**2 * (va + vb)
        df_denominator += w**4 * (va**2 / (len(control[key])-1) + vb**2 / (len(treatment[key])-1))
    if not df_denominator:
        raise ValueError("Нулевая дисперсия внутри страт")
    df = variance**2 / df_denominator
    return dict(weights=weights, **_summary(effect, variance, alpha, df))


def allocate_strata(strata, seed):
    """Offline 1:1 randomization of a pre-declared cohort within each stratum."""
    if not strata:
        raise ValueError("Пустая когорта")
    rng = np.random.default_rng(seed)
    buckets = {}
    for uid, key in sorted(strata.items()):
        buckets.setdefault(key, []).append(uid)
    result = {}
    for users in buckets.values():
        rng.shuffle(users)
        start = int(rng.integers(2))
        for index, user in enumerate(users):
            result[user] = ("control", "treatment")[(index + start) % 2]
    return result


def compare_arms(control, treatments, alpha=.05):
    if not treatments:
        raise ValueError("Нет вариантов для сравнения")
    m = len(treatments)
    results = {}
    for name, sample in treatments.items():
        row = welch(control, sample, alpha / m)
        row["p_adjusted"] = min(1., m * row["p_value"])
        results[name] = row
    return results
