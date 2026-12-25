"""Luật chơi (mục 3 và 4 của HANDOFF.md). Không phụ thuộc giao diện hay việc học.

Không luật nào nhắc đến ID hay thứ tự tạo cá nhân; mọi lựa chọn "một người
nào đó" đều ngẫu nhiên đều.

Sự kiện được ghi thành dict. Thay đổi trí nhớ KHÔNG áp dụng ngay mà xếp hàng
đến cuối lượt, vì mọi quyết định trong lượt dựa trên trạng thái đầu lượt.
"""
from __future__ import annotations

import random

from agent import Agent
from config import BAD, CHEAT, COMM, HONEST, NICE, ROLE, SKILL, UNKNOWN, Config


class World:
    def __init__(self, cfg: Config, rng: random.Random, agents: list[Agent]):
        self.cfg = cfg
        self.rng = rng
        self.agents = agents
        self.events: list[dict] = []
        self.memory_queue: list[tuple] = []

    def emit(self, kind: str, **data) -> dict:
        event = {"type": kind, **data}
        self.events.append(event)
        return event


# ---------------------------------------------------------------- khởi tạo


def is_triple_high(attrs, cfg: Config) -> bool:
    return attrs[0] >= cfg.high and attrs[1] >= cfg.high and attrs[2] >= cfg.high


def random_attrs(cfg: Config, rng: random.Random) -> list[int]:
    while True:
        attrs = [rng.randint(0, cfg.attr_max) for _ in range(3)]
        if not is_triple_high(attrs, cfg):
            return attrs


def create_agents(cfg: Config, rng: random.Random, n: int | None = None) -> list[Agent]:
    count = cfg.n_agents if n is None else n
    return [
        Agent(i, random_attrs(cfg, rng), cfg.money_start, rng.randrange(3))
        for i in range(count)
    ]


# ---------------------------------------------------------------- điểm số


def _can_receive_role(agent: Agent, cfg: Config) -> bool:
    if agent.attrs[ROLE] >= cfg.attr_max:
        return False
    return not (
        agent.attrs[SKILL] >= cfg.high
        and agent.attrs[COMM] >= cfg.high
        and agent.attrs[ROLE] + 1 >= cfg.high
    )


def role_capacity(world: World, exclude: Agent) -> int:
    """Số điểm vai trò mà những người khác còn nhận được."""
    cfg = world.cfg
    total = 0
    for a in world.agents:
        if a is exclude or not _can_receive_role(a, cfg):
            continue
        room = cfg.attr_max - a.attrs[ROLE]
        if a.attrs[SKILL] >= cfg.high and a.attrs[COMM] >= cfg.high:
            room = cfg.high - 1 - a.attrs[ROLE]
        total += room
    return total


def distribute_role(world: World, points: int, source: Agent) -> None:
    """Chia từng điểm vai trò cho người ngẫu nhiên khác còn nhận được."""
    for _ in range(points):
        takers = [a for a in world.agents if a is not source and _can_receive_role(a, world.cfg)]
        if not takers:
            return
        taker = world.rng.choice(takers)
        taker.attrs[ROLE] += 1
        world.emit("role_share", a=source.id, b=taker.id)


def apply_tradeoff(world: World, agent: Agent, just_increased: int) -> None:
    """Sau khi cộng điểm: không ai được cao cả ba thuộc tính."""
    cfg = world.cfg
    if not is_triple_high(agent.attrs, cfg):
        return
    choices = [x for x in (SKILL, COMM, ROLE) if x != just_increased]
    lowered = world.rng.choice(choices)
    floor = cfg.high - 1
    if lowered == ROLE and cfg.role_zero_sum:
        # Chỉ xảy ra ở công ty rất nhỏ: không ai nhận nổi điểm thì hạ cái kia.
        if role_capacity(world, agent) < agent.attrs[ROLE] - floor:
            lowered = next(x for x in choices if x != ROLE)
    old = agent.attrs[lowered]
    agent.attrs[lowered] = floor
    world.emit("tradeoff", a=agent.id, attr=lowered, old=old, new=floor)
    if lowered == ROLE and cfg.role_zero_sum:
        distribute_role(world, old - floor, agent)


def gain_point(world: World, agent: Agent, attr: int) -> bool:
    """Cộng 1 điểm, kèm bảo toàn vai trò và đánh đổi. Trả False nếu không cộng được."""
    cfg = world.cfg
    if agent.attrs[attr] >= cfg.attr_max:
        return False
    if attr == ROLE and cfg.role_zero_sum:
        losers = [a for a in world.agents if a is not agent and a.attrs[ROLE] > 0]
        if not losers:
            return False
        loser = world.rng.choice(losers)
        loser.attrs[ROLE] -= 1
        world.emit("role_comp", a=loser.id, b=agent.id)
    agent.attrs[attr] += 1
    apply_tradeoff(world, agent, attr)
    return True


# ---------------------------------------------------------------- trí nhớ, tin đồn


def remember(world: World, who: Agent, about: Agent, value: int) -> None:
    world.memory_queue.append(("set", who, about, value))


def maybe_gossip(world: World, victim: Agent, culprit: Agent) -> None:
    cfg = world.cfg
    if world.rng.random() < cfg.gossip_base + cfg.gossip_comm * victim.attrs[COMM]:
        world.memory_queue.append(("gossip", victim, culprit, None))


def flush_memory(world: World) -> None:
    """Áp dụng theo đúng thứ tự xảy ra: trí nhớ giữ sự việc gần nhất."""
    for kind, first, second, value in world.memory_queue:
        if kind == "set":
            first.memory[second.id] = value
            continue
        victim, culprit = first, second
        unaware = [
            a
            for a in world.agents
            if a is not victim and a is not culprit and a.memory.get(culprit.id, UNKNOWN) == UNKNOWN
        ]
        if not unaware:
            continue
        hearers = world.rng.sample(unaware, min(world.cfg.gossip_count, len(unaware)))
        for hearer in hearers:
            hearer.memory[culprit.id] = BAD
        world.emit("gossip", a=culprit.id, b=victim.id, hearers=[h.id for h in hearers])
    world.memory_queue.clear()


# ---------------------------------------------------------------- hành động


def do_train(world: World, actor: Agent, attr: int) -> None:
    cfg = world.cfg
    actor.money -= cfg.train_cost
    success = world.rng.random() < cfg.train_prob
    event = world.emit("train", a=actor.id, attr=attr, ok=False)
    if success:
        event["ok"] = gain_point(world, actor, attr)


def do_help(world: World, actor: Agent, target: Agent) -> None:
    cfg = world.cfg
    actor.money -= cfg.help_cost
    better = [x for x in (SKILL, COMM, ROLE) if actor.attrs[x] > target.attrs[x]]
    attr = world.rng.choice(better) if better else None
    event = world.emit("help", a=actor.id, b=target.id, attr=attr, ok=False)
    if attr is not None:
        chance = cfg.help_base + cfg.help_comm * actor.attrs[COMM]
        if world.rng.random() < chance:
            event["ok"] = gain_point(world, target, attr)
    # Người được giúp ghi nhận thiện ý, dù có kết quả hay không.
    remember(world, target, actor, NICE)


def do_sabotage(world: World, actor: Agent, target: Agent) -> None:
    cfg = world.cfg
    actor.money -= cfg.sabotage_cost
    detect_chance = cfg.detect_base + cfg.detect_comm * target.attrs[COMM]
    event = world.emit("sabotage", a=actor.id, b=target.id, attr=None, ok=False, detected=False)
    if world.rng.random() < cfg.sabotage_prob:
        damageable = [x for x in (SKILL, COMM, ROLE) if target.attrs[x] > 0]
        if damageable:
            attr = world.rng.choice(damageable)
            target.attrs[attr] -= 1
            event["attr"], event["ok"] = attr, True
            if attr == ROLE:
                if actor.attrs[ROLE] < cfg.attr_max:
                    actor.attrs[ROLE] += 1
                    apply_tradeoff(world, actor, ROLE)
                elif cfg.role_zero_sum:
                    distribute_role(world, 1, target)
    if world.rng.random() < detect_chance:
        event["detected"] = True
        remember(world, target, actor, BAD)
        maybe_gossip(world, target, actor)


def do_project(world: World, inviter: Agent, invitee: Agent, move_a: int, move_b: int) -> dict:
    """Dự án chung giữa hai người đã đồng ý; move là HONEST hoặc CHEAT."""
    cfg = world.cfg
    pair = (inviter, invitee)
    moves = [move_a, move_b]
    slips = [False, False]
    for i in range(2):
        if world.rng.random() < cfg.noise:
            moves[i] = CHEAT if moves[i] == HONEST else HONEST
            slips[i] = True
    efforts = [pair[i].skill + cfg.effort_base if moves[i] == HONEST else 0.0 for i in range(2)]
    k = cfg.k_base + cfg.k_comm * (inviter.comm + invitee.comm) / 2
    fund = k * (efforts[0] + efforts[1])
    weights = [inviter.role + 1, invitee.role + 1]
    gains = []
    for i in range(2):
        gain = fund * weights[i] / (weights[0] + weights[1]) - efforts[i]
        pair[i].money += gain
        gains.append(gain)
    for me, other, other_move in ((inviter, invitee, moves[1]), (invitee, inviter, moves[0])):
        if other_move == HONEST:
            remember(world, me, other, NICE)
        else:
            remember(world, me, other, BAD)
            maybe_gossip(world, me, other)
    return world.emit(
        "project",
        a=inviter.id,
        b=invitee.id,
        move_a=moves[0],
        move_b=moves[1],
        slip_a=slips[0],
        slip_b=slips[1],
        # Làm tròn 1 chữ số ngay tại log để mọi nơi hiển thị giống nhau (+0.0 bỏ "-0.0").
        gain_a=round(gains[0], 1) + 0.0,
        gain_b=round(gains[1], 1) + 0.0,
    )
