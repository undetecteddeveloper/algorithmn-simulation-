"""Vòng lặp trận đấu. Không phụ thuộc giao diện.

Một lượt: trả lương → mọi người chọn hành động đồng thời → giải quyết theo thứ
tự ngẫu nhiên → cập nhật trí nhớ, tin đồn, học, ghi log → kiểm bất biến.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import rules
from agent import (
    HELP,
    INVITE,
    N_CONTEXTS,
    REST,
    REST_KEY,
    SABOTAGE,
    TRAIN,
    TRAIN_OFFSET,
    Learner,
    context_of,
    select,
)
from config import CHEAT, HONEST, REFUSE, ROLE, UNKNOWN, Config

RESPONSES = (REFUSE, HONEST, CHEAT)


class InvariantError(RuntimeError):
    def __init__(self, seed, turn: int, message: str):
        super().__init__(f"Vi phạm bất biến ở lượt {turn} (seed {seed}): {message}")
        self.seed, self.turn = seed, turn


@dataclass
class Action:
    kind: int  # HELP / INVITE / SABOTAGE / TRAIN / REST
    target: int | None = None
    attr: int | None = None
    context: int = 0
    key: int = 0  # khoá trong bảng hành động
    move: int = HONEST  # cách chơi của người rủ


@dataclass
class TurnRecord:
    turn: int
    attrs: list  # [(năng lực, giao tiếp, vai trò)] theo ID
    money: list
    events: list


class LearningPolicy:
    """Chọn hành động bằng bảng giá trị học được (mục 6)."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.learners = [Learner(cfg.horizon, cfg.gamma, cfg.alpha) for _ in range(cfg.n_agents)]
        self.decisions: list[list] = [[] for _ in range(cfg.n_agents)]

    def epsilon(self, turn: int) -> float:
        cfg = self.cfg
        progress = min(1.0, (turn - 1) / max(1, cfg.n_turns - 1))
        return cfg.eps_start + (cfg.eps_end - cfg.eps_start) * progress

    def act(self, world: rules.World, i: int, roles: list[int], eps: float) -> Action:
        cfg, rng = world.cfg, world.rng
        me = world.agents[i]
        my_role = roles[i]
        a0, a1, a2 = me.attrs
        memory = me.memory
        anyone: list[list[int]] = [[] for _ in range(N_CONTEXTS)]
        helpable: list[list[int]] = [[] for _ in range(N_CONTEXTS)]
        for j, other in enumerate(world.agents):
            if j == i:
                continue
            diff = roles[j] - my_role
            ctx = memory.get(j, UNKNOWN) * 3 + (0 if diff < -1 else (2 if diff > 1 else 1))
            anyone[ctx].append(j)
            b0, b1, b2 = other.attrs
            if a0 > b0 or a1 > b1 or a2 > b2:
                helpable[ctx].append(j)

        options = []
        can_help = me.money >= cfg.help_cost or cfg.help_cost == 0  # miễn phí thì nợ vẫn giúp được
        can_sabotage = me.money >= cfg.sabotage_cost
        for c in range(N_CONTEXTS):
            if can_help and helpable[c]:
                options.append(HELP * N_CONTEXTS + c)
            if anyone[c]:
                options.append(INVITE * N_CONTEXTS + c)
                if can_sabotage:
                    options.append(SABOTAGE * N_CONTEXTS + c)
        if me.money >= cfg.train_cost:
            options.extend(TRAIN_OFFSET + x for x in range(3) if me.attrs[x] < cfg.attr_max)

        if cfg.allow_rest:
            options.append(REST_KEY)

        key = select(me.q_act, options, eps, rng)
        self.decisions[i].append((me.q_act, key))
        if key == REST_KEY:
            return Action(REST, key=key)
        if key >= TRAIN_OFFSET:
            return Action(TRAIN, attr=key - TRAIN_OFFSET, key=key)
        kind, ctx = divmod(key, N_CONTEXTS)
        target = rng.choice(helpable[ctx] if kind == HELP else anyone[ctx])
        action = Action(kind, target=target, context=ctx, key=key)
        if kind == INVITE:
            chosen = select(me.q_move, (ctx * 2, ctx * 2 + 1), eps, rng)
            action.move = HONEST if chosen == ctx * 2 else CHEAT
        return action

    def respond(self, world: rules.World, j: int, inviter: int, context: int, eps: float) -> int:
        me = world.agents[j]
        base = context * 3
        key = select(me.q_resp, (base, base + 1, base + 2), eps, world.rng)
        self.decisions[j].append((me.q_resp, key))
        return RESPONSES[key - base]

    def project_started(self, world: rules.World, i: int, action: Action) -> None:
        """Chỉ học lựa chọn THẬT/GIAN của người rủ khi dự án thực sự diễn ra."""
        me = world.agents[i]
        self.decisions[i].append((me.q_move, action.context * 2 + (action.move == CHEAT)))

    def learn(self, i: int, reward: float) -> None:
        self.learners[i].observe(self.decisions[i], reward)
        self.decisions[i] = []


def reward_of(cfg: Config, goal: int, d_money: float, d_attrs) -> float:
    money = d_money / cfg.money_scale
    if goal == 0:  # Tiền
        return money
    if goal == 1:  # Thăng chức
        return cfg.goal_weight * d_attrs[ROLE] + cfg.money_weight * money
    return cfg.goal_weight * sum(d_attrs) + cfg.money_weight * money


class Match:
    def __init__(self, cfg: Config, seed: int, policy=None, agents=None):
        if agents is not None:
            cfg = cfg.with_(n_agents=len(agents))
        self.cfg = cfg
        self.seed = seed
        self.rng = random.Random(seed)
        if agents is None:
            agents = rules.create_agents(cfg, self.rng)
        self.world = rules.World(cfg, self.rng, agents)
        self.policy = policy if policy is not None else LearningPolicy(cfg)
        self.turn = 0
        self.role_total = sum(a.role for a in agents)
        self.history: list[TurnRecord] = [self._record(0, [])]

    @property
    def agents(self):
        return self.world.agents

    def _record(self, turn: int, events: list) -> TurnRecord:
        return TurnRecord(
            turn,
            [tuple(a.attrs) for a in self.world.agents],
            [a.money for a in self.world.agents],
            events,
        )

    def step(self) -> TurnRecord:
        cfg, world, policy = self.cfg, self.world, self.policy
        agents = world.agents
        turn = self.turn + 1
        world.events = []
        before_money = [a.money for a in agents]
        before_attrs = [tuple(a.attrs) for a in agents]

        for a in agents:
            a.money += cfg.salary_per_role * a.role

        eps = policy.epsilon(turn)
        roles = [a.role for a in agents]  # ảnh chụp đầu lượt
        actions = [policy.act(world, i, roles, eps) for i in range(len(agents))]

        order = list(range(len(agents)))
        self.rng.shuffle(order)
        inviters = {i for i, act in enumerate(actions) if act.kind == INVITE}
        busy: set[int] = set()
        for i in order:
            act = actions[i]
            actor = agents[i]
            if act.kind == REST:
                world.emit("rest", a=i)
                continue
            if act.kind == TRAIN:
                rules.do_train(world, actor, act.attr)
                continue
            j = act.target
            target = agents[j]
            if act.kind == HELP:
                rules.do_help(world, actor, target)
            elif act.kind == SABOTAGE:
                rules.do_sabotage(world, actor, target)
            else:
                self._invite(i, j, act, roles, inviters, busy, eps)

        rules.flush_memory(world)
        self.turn = turn
        self.check_invariants()

        for i, a in enumerate(agents):
            d_attrs = [a.attrs[x] - before_attrs[i][x] for x in range(3)]
            policy.learn(i, reward_of(cfg, a.goal, a.money - before_money[i], d_attrs))

        record = self._record(turn, world.events)
        self.history.append(record)
        return record

    def _invite(self, i, j, act, roles, inviters, busy, eps) -> None:
        world, policy = self.world, self.policy
        inviter, invitee = world.agents[i], world.agents[j]
        mem_a = inviter.memory.get(j, UNKNOWN)
        mem_b = invitee.memory.get(i, UNKNOWN)
        relation = context_of(UNKNOWN, roles[j] - roles[i])
        info = {"mem_a": mem_a, "mem_b": mem_b, "rel": relation}
        if j in inviters or j in busy:
            world.emit("busy", a=i, b=j, **info)
            return
        response = policy.respond(world, j, i, context_of(mem_b, roles[i] - roles[j]), eps)
        if response == REFUSE:
            world.emit("refused", a=i, b=j, **info)
            return
        busy.add(i)
        busy.add(j)
        policy.project_started(world, i, act)
        rules.do_project(world, inviter, invitee, act.move, response).update(info)

    def check_invariants(self) -> None:
        cfg = self.cfg
        total = 0
        for a in self.world.agents:
            for value in a.attrs:
                if not (isinstance(value, int) and 0 <= value <= cfg.attr_max):
                    raise InvariantError(self.seed, self.turn, f"người {a.id} có chỉ số {a.attrs}")
            if rules.is_triple_high(a.attrs, cfg):
                raise InvariantError(self.seed, self.turn, f"người {a.id} cao cả ba: {a.attrs}")
            total += a.attrs[ROLE]
        if cfg.role_zero_sum and total != self.role_total:
            raise InvariantError(
                self.seed, self.turn, f"tổng vai trò {total}, đáng lẽ {self.role_total}"
            )

    def run(self, turns: int | None = None, progress=None) -> "Match":
        remaining = self.cfg.n_turns - self.turn if turns is None else turns
        for _ in range(remaining):
            self.step()
            if progress:
                progress(self.turn)
        return self
