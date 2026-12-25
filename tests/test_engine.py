import time

import pytest

import rules
import stats
from config import Config
from engine import Match

SMALL = Config(n_agents=30, n_turns=80)


@pytest.mark.parametrize("zero_sum", [True, False])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_invariants_hold_over_many_turns(seed, zero_sum):
    match = Match(SMALL.with_(role_zero_sum=zero_sum), seed).run()  # step() tự kiểm mỗi lượt
    assert match.turn == 80


@pytest.mark.parametrize("people", [2, 3, 5])
def test_tiny_companies_do_not_break(people):
    Match(Config(n_agents=people, n_turns=300), 11).run()


def test_same_seed_same_log():
    assert Match(SMALL, 9).run().history == Match(SMALL, 9).run().history


def test_stepping_equals_running():
    stepped = Match(SMALL, 4)
    for _ in range(SMALL.n_turns):
        stepped.step()
    assert stepped.history == Match(SMALL, 4).run().history


def test_memory_can_be_rebuilt_from_log():
    match = Match(SMALL, 6).run()
    assert stats.memory_at(match.history, match.turn) == [a.memory for a in match.agents]


def test_every_person_acts_exactly_once_per_turn():
    match = Match(SMALL, 8).run()
    for record in match.history[1:]:
        actors = [e["a"] for e in record.events
                  if e["type"] in ("train", "help", "sabotage", "refused", "busy")]
        projects = [e for e in record.events if e["type"] == "project"]
        actors += [e["a"] for e in projects]
        assert sorted(actors) == list(range(30))


def test_role_total_constant():
    match = Match(SMALL, 10).run()
    totals = {sum(a[2] for a in record.attrs) for record in match.history}
    assert len(totals) == 1


def test_full_size_match_is_fast_enough():
    started = time.time()
    Match(Config(), 42).run()
    assert time.time() - started < 60


def test_initial_agents_do_not_depend_on_position():
    # Trung tính: mục tiêu và chỉ số không gắn với ID.
    agents = rules.create_agents(Config(), __import__("random").Random(0), 30_000)
    first, last = agents[:15_000], agents[15_000:]
    for k in range(3):
        assert abs(sum(a.attrs[k] for a in first) - sum(a.attrs[k] for a in last)) / 15_000 < 0.15
        assert abs(sum(a.goal == k for a in first) - sum(a.goal == k for a in last)) / 15_000 < 0.03
