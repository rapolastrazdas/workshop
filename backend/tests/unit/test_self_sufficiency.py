"""Kortos savarankiškumas (FR-34): reikalaujamos būsenos, kurias patenkina pati korta."""

import pytest

from app.domain.vectorizer import mark_self_sufficiency

DEATH, LIFE, OTHER = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
NEAR_DEATH = [0.8, 0.6, 0.0]          # panašumas su DEATH – 0,8


def state(kind: str, mana_only: bool = False, rule: bool = False) -> dict:
    return {"kind": kind, "mana_only": mana_only, "rule_self_satisfied": rule}


@pytest.mark.ta("TA-156")
@pytest.mark.req("FR-34")
def test_card_satisfying_all_requirements_except_mana_is_self_sufficient():
    records = [state("requires", mana_only=True), state("requires"), state("creates")]
    mark_self_sufficiency(records, [OTHER, DEATH, NEAR_DEATH], threshold=0.75)
    assert [r["self_satisfied"] for r in records] == [False, True, False]
    assert all(r["card_self_sufficient"] for r in records)    # manos reikalavimas nevertinamas


@pytest.mark.ta("TA-156")
@pytest.mark.req("FR-34")
def test_requirement_below_the_threshold_makes_the_card_dependent():
    records = [state("requires"), state("creates")]
    mark_self_sufficiency(records, [DEATH, NEAR_DEATH], threshold=0.85)
    assert records[0]["self_satisfied"] is False
    assert not any(r["card_self_sufficient"] for r in records)


@pytest.mark.ta("TA-156")
@pytest.mark.req("FR-34")
def test_rule_based_self_satisfaction_counts_and_cards_without_requirements_need_nothing():
    rule = [state("requires", rule=True), state("creates")]
    mark_self_sufficiency(rule, [DEATH, LIFE], threshold=0.9)
    assert rule[0]["self_satisfied"] and rule[0]["card_self_sufficient"]

    no_needs = [state("requires", mana_only=True), state("creates")]
    mark_self_sufficiency(no_needs, [OTHER, LIFE], threshold=0.9)
    assert all(r["card_self_sufficient"] for r in no_needs)
