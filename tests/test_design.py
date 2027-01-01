from uuid import uuid4

import httpx
import pytest
from scipy.stats import ttest_ind

from conftest import EH_BASE, EH_HEADERS
from stats.design import allocate_strata, compare_arms, ratio_test, sequential, stratified


def test_ratio_uses_totals_and_covariance():
    r = ratio_test([(1, 2), (0, 3)], [(2, 4), (0, 1)])
    assert r["effect"] == pytest.approx(.2)
    assert r["se"]**2 == pytest.approx(.24**2 + .16**2)
    with pytest.raises(ValueError):
        ratio_test([(0, 0), (0, 0)], [(1, 2), (1, 1)])


def test_sequential_spends_only_planned_alpha():
    x = [0, 1, 2, 3]
    assert not sequential(x, x, [4, 8])["stop"]
    result = sequential(x, [20, 22, 21, 20], [4, 8])
    assert result["stop"] and result["reject"]
    assert result["looks"][0]["alpha"] == .025
    with pytest.raises(ValueError):
        sequential(x, x, [3, 5])


def test_standardize_common_mix():
    a, b = {"x": [0, 2], "y": [10, 12]}, {"x": [1, 3], "y": [13, 15]}
    r = stratified(a, b, {"x": .75, "y": .25})
    assert r["effect"] == 1.5
    assert r["se"]**2 == pytest.approx(1.25)
    with pytest.raises(ValueError):
        stratified(a, {"x": [1, 2]})


def test_balanced_reproducible_assignment():
    cohort = {i: i % 3 for i in range(31)}
    mapping = allocate_strata(cohort, 42)
    assert mapping == allocate_strata(dict(reversed(list(cohort.items()))), 42)
    for k in range(3):
        diff = sum(1 if mapping[i] == "control" else -1 for i in cohort if cohort[i] == k)
        assert abs(diff) <= 1


def test_multi_welch_vs_scipy():
    a, b = [0, 1, 2, 3], [3, 5, 6]
    result = compare_arms(a, {"B": b, "C": a})
    assert result["B"]["p_adjusted"] == pytest.approx(2*ttest_ind(a, b, equal_var=False).pvalue)
    assert result["C"]["p_adjusted"] == 1


@pytest.mark.live
def test_multi_entity_sums_and_missing():
    with httpx.Client(base_url=EH_BASE, headers=EH_HEADERS) as client:
        exp = client.post("/experiments/", json={
            "name": f"test-multi-{uuid4().hex}",
            "entity_type": "user",
            "variants": [dict(name=k, allocation_pct=w) for k, w in zip("ABC", [34, 33, 33])]
        }).raise_for_status().json()
        base = f"/experiments/{exp['id']}"
        params = dict(metric_name="price", control_id=exp["variants"][0]["id"])
        counts = dict.fromkeys("ABC", 0)
        for i in range(150):
            uid = str(i)
            arm = client.get(base + "/assignment", params={"entity_id": uid}).json()["variant_name"]
            counts[arm] += 1
            if i == 0:
                assert client.get(base + "/multi-results", params=params).status_code == 400
            for j in (0, 1):
                client.post(base + "/events", json=dict(entity_id=uid, metric_name="price",
                            metric_value=i+j, event_key=f"{i}-{j}")).raise_for_status()
            if min(counts.values()) >= 5:
                break
        data = client.get(base + "/multi-results", params=params).raise_for_status().json()
        assert set(data["comparisons"]) == {"B", "C"}
        assert data["srm"]["total_assignments"] == sum(counts.values())


@pytest.mark.live
def test_calculators():
    with httpx.Client(base_url=EH_BASE) as client:
        assert client.post("/stats/ratio", json=dict(control=[[0, 1], [1, 1]],
                           treatment=[[1, 2], [1, 3]])).status_code == 200
        assert client.post("/stats/sequential", json=dict(control=[1, 2], treatment=[2, 3],
                           looks=[2, 4])).json()["stop"] is False
        assert client.post("/stats/stratified", json=dict(control={"a": [1, 2]},
                           treatment={"a": [2, 4]})).status_code == 200
        assert client.post("/stats/allocate-strata", json=dict(strata={"a": "x", "b": "x"},
                           seed=42)).status_code == 200
