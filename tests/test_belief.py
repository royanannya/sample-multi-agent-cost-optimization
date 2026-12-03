import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux.belief import BeliefMap


def test_uniform_sums_to_one():
    b = BeliefMap.uniform(["A", "B", "C"])
    assert abs(sum(b.beliefs.values()) - 1.0) < 1e-9


def test_positive_signal_increases_probability():
    b = BeliefMap.uniform(["A", "B"])
    before = b.beliefs["A"]
    b.update_on_signal("A", "positive")
    assert b.beliefs["A"] > before
    assert abs(sum(b.beliefs.values()) - 1.0) < 1e-9


def test_destroyed_zeroes_out():
    b = BeliefMap.uniform(["A", "B", "C"])
    b.update_on_signal("A", "destroyed")
    assert b.beliefs["A"] == 0.0


def test_entropy_decreases_as_belief_concentrates():
    b = BeliefMap.uniform(["A", "B", "C", "D"])
    e0 = b.entropy()
    for _ in range(5):
        b.update_on_signal("A", "positive")
    e1 = b.entropy()
    assert e1 < e0


def test_drift_moves_toward_uniform_and_keeps_sum():
    b = BeliefMap.uniform(["A", "B", "C", "D"])
    b.update_on_signal("A", "negative")
    low = b.beliefs["A"]
    b.drift(0.1)
    assert b.beliefs["A"] > low
    assert abs(sum(b.beliefs.values()) - 1.0) < 1e-9


def test_prompt_summary_is_short():
    b = BeliefMap.uniform(["A", "B", "C"])
    summary = b.to_prompt_summary()
    assert len(summary) < 100
    assert "top_targets" in summary
