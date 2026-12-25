import random

import pytest

import rules
from agent import HELP, TRAIN, Agent, Learner, context_of, select
from config import BAD, NICE, ROLE, SKILL, Config
from engine import Action, InvariantError, Match
from preflight import ScriptedPolicy


def make_world(cfg, *specs, seed=0):
    agents = [Agent(i, list(spec), 10.0, 0) for i, spec in enumerate(specs)]
    return rules.World(cfg, random.Random(seed), agents)


def test_context_boundaries():
    assert [context_of(0, d) for d in (-2, -1, 0, 1, 2)] == [0, 1, 1, 1, 2]
    assert context_of(BAD, 2) == 8


def test_no_role_gain_when_nobody_can_give():
    world = make_world(Config(), (1, 1, 3), (1, 1, 0))
    assert not rules.gain_point(world, world.agents[0], ROLE)
    assert [a.role for a in world.agents] == [3, 0]


def test_tradeoff_keeps_role_when_nobody_can_take_it():
    # Người còn lại đã kịch trần nên không hạ vai trò được: phải hạ giao tiếp.
    for seed in range(20):
        world = make_world(Config(), (6, 7, 9), (1, 1, 10), seed=seed)
        rules.gain_point(world, world.agents[0], SKILL)
        assert world.agents[0].attrs == [7, 6, 9]
        assert sum(a.role for a in world.agents) == 19


def test_help_with_nothing_to_teach_still_remembered():
    world = make_world(Config(), (1, 1, 1), (5, 5, 5))
    rules.do_help(world, world.agents[0], world.agents[1])
    rules.flush_memory(world)
    assert world.events[0]["attr"] is None
    assert world.agents[1].memory[0] == NICE


def test_memory_changes_only_at_end_of_turn():
    world = make_world(Config(), (9, 1, 1), (1, 1, 1))
    rules.do_help(world, world.agents[0], world.agents[1])
    assert world.agents[1].memory == {}


def test_cannot_pay_fee_without_money():
    cfg = Config(eps_start=1.0, eps_end=1.0)
    agents = [Agent(i, [3, 3, 0], 0.0, 0) for i in range(6)]
    match = Match(cfg, 5, agents=agents)
    record = match.step()
    assert not [e for e in record.events if e["type"] in ("train", "sabotage")]


def test_invariant_violation_reports_seed_and_turn():
    agents = [Agent(0, [3, 3, 3], 10.0, 0), Agent(1, [3, 3, 3], 10.0, 0)]
    policy = ScriptedPolicy({0: Action(TRAIN, attr=0), 1: Action(HELP, target=0)})
    match = Match(Config(), 77, policy=policy, agents=agents)
    match.step()
    agents[0].attrs[:] = [9, 9, 9]
    with pytest.raises(InvariantError) as error:
        match.step()
    assert error.value.seed == 77 and error.value.turn == 2
    assert "seed 77" in str(error.value) and "lượt 2" in str(error.value)


def test_ties_are_broken_at_random():
    rng = random.Random(0)
    picks = [select([0.0, 0.0, 0.0], (0, 1, 2), 0.0, rng) for _ in range(3000)]
    assert all(800 < picks.count(i) < 1200 for i in range(3))


def test_learner_uses_discounted_return():
    q = [0.0]
    learner = Learner(horizon=3, gamma=0.5, alpha=1.0)
    for reward in (1.0, 2.0):
        learner.observe([(q, 0)], reward)
    assert q == [0.0]
    learner.observe([], 4.0)
    assert q[0] == 1.0 + 0.5 * 2.0 + 0.25 * 4.0


@pytest.mark.parametrize("bad", [{"n_agents": 1}, {"noise": 1.5}, {"high": 11}, {"money_scale": 0}])
def test_config_rejects_nonsense(bad):
    with pytest.raises(ValueError):
        Config(**bad)


def test_help_fee_is_charged_and_gates_the_action():
    cfg = Config(help_cost=1.0, eps_start=1.0, eps_end=1.0)
    world = make_world(cfg, (9, 1, 1), (1, 1, 1))
    rules.do_help(world, world.agents[0], world.agents[1])
    assert world.agents[0].money == 9.0
    broke = [Agent(i, [i, 3, 0], 0.0, 0) for i in range(6)]
    record = Match(cfg, 5, agents=broke).step()
    assert not [e for e in record.events if e["type"] in ("help", "train", "sabotage")]


def test_free_help_still_allowed_when_in_debt():
    cfg = Config(eps_start=1.0, eps_end=1.0)
    broke = [Agent(i, [i, 3, 0], -5.0, 0) for i in range(6)]
    record = Match(cfg, 5, agents=broke).step()
    assert [e for e in record.events if e["type"] == "help"]


def test_rest_only_offered_when_enabled():
    def kinds(allow_rest):
        cfg = Config(n_agents=30, n_turns=20, allow_rest=allow_rest, eps_start=1.0, eps_end=1.0)
        return [e["type"] for r in Match(cfg, 3).run().history for e in r.events]

    assert "rest" not in kinds(False)
    assert "rest" in kinds(True)
