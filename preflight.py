"""Kiểm tra bắt buộc trước trận (mục 8 của HANDOFF.md).

Mỗi mục dựng một tình huống nhỏ, ép xác suất về 0 hoặc 1 rồi so với kết quả
tính tay. Trượt bất kỳ mục nào thì không được bắt đầu trận.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import rules
from agent import HELP, INVITE, REST, SABOTAGE, TRAIN, Agent, Learner, select
from config import BAD, CHEAT, HONEST, NICE, REFUSE, ROLE, SKILL, Config
from engine import Action, Match


@dataclass
class CheckResult:
    number: int
    name: str
    passed: bool
    detail: str


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-9


def _agent(i: int, skill: int, comm: int, role: int, money: float = 10.0, goal: int = 0) -> Agent:
    return Agent(i, [skill, comm, role], money, goal)


def _world(cfg: Config, *specs, seed: int = 0) -> rules.World:
    agents = [_agent(i, *spec) for i, spec in enumerate(specs)]
    return rules.World(cfg, random.Random(seed), agents)


class ScriptedPolicy:
    """Ép hành động và phản hồi định sẵn để kiểm luật qua đúng engine."""

    def __init__(self, actions: dict, responses: dict | None = None):
        self.actions = actions
        self.responses = responses or {}
        self.asked: list[tuple[int, int]] = []

    def epsilon(self, turn):
        return 0.0

    def act(self, world, i, roles, eps):
        return self.actions[i]

    def respond(self, world, j, inviter, context, eps):
        self.asked.append((j, inviter))
        return self.responses.get(j, HONEST)

    def project_started(self, world, i, action):
        pass

    def learn(self, i, reward):
        pass


# ---------------------------------------------------------------- 9 mục


def check_init(cfg: Config) -> str:
    agents = rules.create_agents(cfg, random.Random(12345), 10_000)
    for a in agents:
        _expect(all(0 <= v <= cfg.attr_max for v in a.attrs), f"chỉ số ngoài miền: {a.attrs}")
        _expect(not rules.is_triple_high(a.attrs, cfg), f"có người cao cả ba: {a.attrs}")
    return "10.000 người: không ai cao cả ba, mọi giá trị trong miền."


def check_tradeoff(cfg: Config) -> str:
    cfg = cfg.with_(role_zero_sum=False)
    high = cfg.high
    lowered_seen = set()
    for seed in range(40):
        world = _world(cfg, (high + 1, high + 1, high - 1), seed=seed)
        me = world.agents[0]
        _expect(rules.gain_point(world, me, ROLE), "không cộng được vai trò")
        _expect(me.role == high, f"vai trò phải lên {high}, đang là {me.role}")
        others = sorted([me.attrs[0], me.attrs[1]])
        _expect(others == [high - 1, high + 1], f"một thuộc tính phải xuống {high - 1}: {me.attrs}")
        lowered_seen.add(0 if me.attrs[0] == high - 1 else 1)
    _expect(lowered_seen == {0, 1}, "thuộc tính bị hạ phải được chọn ngẫu nhiên")
    return f"({high + 1},{high + 1},{high - 1}) cộng vai trò: vai trò lên {high}, một cái kia xuống {high - 1}."


def check_role_total(cfg: Config) -> str:
    cfg = cfg.with_(role_zero_sum=True, sabotage_prob=1.0, detect_base=0.0, detect_comm=0.0)
    high, top = cfg.high, cfg.attr_max

    def total(world):
        return sum(a.role for a in world.agents)

    # Thăng chức: người khác mất đúng 1 điểm.
    world = _world(cfg, (3, 3, 4), (3, 3, 5), (3, 3, 2))
    before = total(world)
    rules.gain_point(world, world.agents[0], ROLE)
    _expect(world.agents[0].role == 5 and total(world) == before, "thăng chức làm lệch tổng")
    # Phá trúng vai trò: kẻ phá nhận điểm.
    world = _world(cfg, (3, 3, 4), (0, 0, 5))
    rules.do_sabotage(world, world.agents[0], world.agents[1])
    _expect(world.agents[0].role == 5 and world.agents[1].role == 4, "phá vai trò không chuyển điểm")
    # Kẻ phá đã kịch trần: điểm sang người thứ ba.
    world = _world(cfg, (3, 3, top), (0, 0, 5), (3, 3, 1))
    rules.do_sabotage(world, world.agents[0], world.agents[1])
    _expect(total(world) == top + 6 and world.agents[2].role == 2, "điểm vai trò bị mất khi phá")
    # Đánh đổi làm mất vai trò: chia lại đủ từng điểm.
    lost_role = False
    for seed in range(40):
        world = _world(cfg, (high - 1, high, top), (3, 3, 1), (3, 3, 2), seed=seed)
        before = total(world)
        rules.gain_point(world, world.agents[0], SKILL)
        _expect(total(world) == before, "đánh đổi làm lệch tổng vai trò")
        lost_role |= world.agents[0].role == high - 1
    _expect(lost_role, "chưa thử được trường hợp đánh đổi hạ vai trò")
    return "Tổng điểm vai trò không đổi sau thăng, phá và đánh đổi."


def check_solo_actions(cfg: Config) -> str:
    base = cfg.with_(role_zero_sum=False, gossip_base=0.0, gossip_comm=0.0)
    # RÈN
    for prob, gained in ((1.0, 1), (0.0, 0)):
        world = _world(base.with_(train_prob=prob), (3, 3, 3))
        rules.do_train(world, world.agents[0], SKILL)
        me = world.agents[0]
        _expect(me.skill == 3 + gained, f"RÈN xác suất {prob}: điểm sai")
        _expect(_close(me.money, 10.0 - cfg.train_cost), "RÈN: phí sai")
    # GIÚP
    for base_p, gained in ((1.0, 1), (0.0, 0)):
        world = _world(base.with_(help_base=base_p, help_comm=0.0), (8, 3, 3), (4, 3, 3))
        helper, target = world.agents
        rules.do_help(world, helper, target)
        rules.flush_memory(world)
        _expect(target.skill == 4 + gained, f"GIÚP xác suất {base_p}: điểm sai")
        _expect(_close(helper.money, 10.0 - cfg.help_cost), "GIÚP: phí sai")
        _expect(helper.skill == 8, "người giúp không được mất điểm")
        _expect(target.memory.get(0) == NICE, "người được giúp phải nhớ TỬ TẾ")
    # PHÁ: thành công/thất bại x phát hiện/không phát hiện
    for success in (1.0, 0.0):
        for detect in (1.0, 0.0):
            c = base.with_(sabotage_prob=success, detect_base=detect, detect_comm=0.0)
            world = _world(c, (3, 3, 3), (5, 0, 0))
            actor, victim = world.agents
            rules.do_sabotage(world, actor, victim)
            rules.flush_memory(world)
            _expect(_close(actor.money, 10.0 - cfg.sabotage_cost), "PHÁ: phí sai")
            _expect(victim.skill == 5 - int(success), "PHÁ: điểm sai")
            expected = BAD if detect == 1.0 else None
            _expect(victim.memory.get(0) == expected, "PHÁ: trí nhớ sai khi phát hiện/không phát hiện")
    # NGHỈ: chỉ có lương, không đổi gì khác.
    agents = [_agent(0, 3, 3, 4), _agent(1, 3, 3, 4)]
    match = Match(base, 0, policy=ScriptedPolicy({0: Action(REST), 1: Action(REST)}), agents=agents)
    match.step()
    for who in match.agents:
        _expect(who.attrs == [3, 3, 4] and not who.memory, "NGHỈ mà chỉ số hay trí nhớ bị đổi")
        _expect(_close(who.money, 10.0 + base.salary_per_role * 4), "NGHỈ mà tiền đổi ngoài lương")
    return "Tự rèn, giúp, phá, nghỉ: đúng phí, đúng điểm, đúng trí nhớ (cả phát hiện và không)."


def check_projects(cfg: Config) -> str:
    c = cfg.with_(noise=0.0, gossip_base=0.0, gossip_comm=0.0)
    skill, comm, role = 5, 5, 4
    x = skill + c.effort_base
    k = c.k_base + c.k_comm * comm
    payoff = {}
    for move_a in (HONEST, CHEAT):
        for move_b in (HONEST, CHEAT):
            world = _world(c, (skill, comm, role), (skill, comm, role))
            a, b = world.agents
            rules.do_project(world, a, b, move_a, move_b)
            rules.flush_memory(world)
            fund = k * (x * (move_a == HONEST) + x * (move_b == HONEST))
            for who, move in ((a, move_a), (b, move_b)):
                hand = 10.0 + fund / 2 - x * (move == HONEST)
                _expect(_close(who.money, hand), f"tiền {who.money} khác tính tay {hand}")
            _expect(a.memory[1] == (NICE if move_b == HONEST else BAD), "trí nhớ người rủ sai")
            _expect(b.memory[0] == (NICE if move_a == HONEST else BAD), "trí nhớ người được rủ sai")
            payoff[(move_a, move_b)] = a.money - 10.0
    order = [payoff[(CHEAT, HONEST)], payoff[(HONEST, HONEST)], payoff[(CHEAT, CHEAT)], payoff[(HONEST, CHEAT)]]
    _expect(
        order[0] > order[1] > order[2] > order[3],
        f"thứ tự phải là gian một mình > cùng thật > cùng gian > bị lừa, đang là {order}",
    )
    # Vai trò khác nhau: chia theo vai trò + 1.
    world = _world(c, (skill, comm, 8), (skill, comm, 2))
    a, b = world.agents
    rules.do_project(world, a, b, HONEST, HONEST)
    fund = k * 2 * x
    _expect(_close(a.money, 10.0 + fund * 9 / 12 - x), "người vai trò cao nhận sai phần")
    _expect(_close(b.money, 10.0 + fund * 3 / 12 - x), "người vai trò thấp nhận sai phần")
    # Từ chối: không ai đổi gì ngoài lương.
    agents = [_agent(0, skill, comm, role), _agent(1, skill, comm, role)]
    policy = ScriptedPolicy(
        {0: Action(INVITE, target=1), 1: Action(HELP, target=0)}, {1: REFUSE}
    )
    match = Match(c, 0, policy=policy, agents=agents)
    record = match.step()
    for who, fee in zip(match.agents, (0.0, c.help_cost)):  # người 1 trả phí giúp
        _expect(_close(who.money, 10.0 + c.salary_per_role * role - fee), "từ chối mà tiền vẫn đổi")
    _expect(any(e["type"] == "refused" for e in record.events), "thiếu sự kiện từ chối")
    return "Bốn tổ hợp thật/gian và từ chối khớp tính tay; đúng thế lưỡng nan."


def check_one_project(cfg: Config) -> str:
    c = cfg.with_(noise=0.0)
    # Ba người cùng rủ người thứ tư: chỉ một dự án.
    agents = [_agent(i, 3, 3, 3) for i in range(5)]
    actions = {i: Action(INVITE, target=3) for i in range(3)}
    actions[3] = Action(TRAIN, attr=SKILL)
    actions[4] = Action(INVITE, target=0)  # rủ người đang bận rủ
    policy = ScriptedPolicy(actions)
    record = Match(c, 1, policy=policy, agents=agents).step()
    projects = [e for e in record.events if e["type"] == "project"]
    busy = [e for e in record.events if e["type"] == "busy"]
    _expect(len(projects) == 1 and len(busy) == 3, f"{len(projects)} dự án, {len(busy)} lời mời bận")
    _expect(all(j == 3 for j, _ in policy.asked), "người đã đi rủ vẫn bị hỏi lời mời")
    # Trận thật: không ai tham gia quá một dự án mỗi lượt.
    match = Match(cfg.with_(n_agents=30, n_turns=40), 7)
    for _ in range(40):
        seen: list[int] = []
        for e in match.step().events:
            if e["type"] == "project":
                seen += [e["a"], e["b"]]
        _expect(len(seen) == len(set(seen)), "có người làm hai dự án một lượt")
    return "Mỗi người tối đa 1 dự án mỗi lượt; người đã đi rủ không nhận lời khác."


def check_noise_gossip(cfg: Config) -> str:
    specs = [(5, 5, 4)] * 8
    for noise, expected in ((1.0, CHEAT), (0.0, HONEST)):
        world = _world(cfg.with_(noise=noise), *specs)
        event = rules.do_project(world, world.agents[0], world.agents[1], HONEST, HONEST)
        _expect(event["move_a"] == expected and event["move_b"] == expected, f"nhiễu={noise} sai")
    for base, heard in ((1.0, cfg.gossip_count), (0.0, 0)):
        c = cfg.with_(noise=0.0, gossip_base=base, gossip_comm=0.0)
        world = _world(c, *specs)
        a, b = world.agents[0], world.agents[1]
        world.agents[2].memory[a.id] = NICE  # đã biết thì không bị tin đồn đổi ý
        rules.do_project(world, a, b, CHEAT, HONEST)
        rules.flush_memory(world)
        count = sum(1 for x in world.agents[2:] if x.memory.get(a.id) == BAD)
        _expect(count == heard, f"tin đồn={base}: {count} người nghe, đáng lẽ {heard}")
        _expect(world.agents[2].memory[a.id] == NICE, "tin đồn đè lên trí nhớ đã có")
    return "Nhiễu và tin đồn đúng khi ép xác suất 0 và 1."


def check_learning(cfg: Config) -> str:
    rng = random.Random(99)
    for best in range(3):
        q = [0.0, 0.0, 0.0]
        learner = Learner(cfg.horizon, cfg.gamma, cfg.alpha)
        for _ in range(3000):
            choice = select(q, (0, 1, 2), 0.2, rng)
            learner.observe([(q, choice)], 1.0 if choice == best else 0.0)
        _expect(q.index(max(q)) == best, f"không học ra hành động {best}: Q={q}")
    return "Hành động luôn có thưởng được học ra là tốt nhất."


def check_determinism(cfg: Config) -> str:
    c = cfg.with_(n_agents=20, n_turns=30)
    first, second = Match(c, 2024).run(), Match(c, 2024).run()
    _expect(first.history == second.history, "cùng seed cho log khác nhau")
    other = Match(c, 2025).run()
    _expect(first.history != other.history, "seed khác mà log giống hệt")
    return "Cùng seed và tham số cho log giống hệt."


CHECKS = [
    ("Khởi tạo ngẫu nhiên đúng ràng buộc", check_init),
    ("Đánh đổi thế mạnh", check_tradeoff),
    ("Bảo toàn tổng điểm vai trò", check_role_total),
    ("Tự rèn, giúp, phá hoại", check_solo_actions),
    ("Dự án chung", check_projects),
    ("Mỗi người tối đa một dự án", check_one_project),
    ("Lỡ tay và tin đồn", check_noise_gossip),
    ("Khả năng học", check_learning),
    ("Chạy lại cho kết quả y hệt", check_determinism),
]


def preflight(cfg: Config | None = None) -> list[CheckResult]:
    cfg = cfg or Config()
    results = []
    for number, (name, check) in enumerate(CHECKS, start=1):
        try:
            results.append(CheckResult(number, name, True, check(cfg)))
        except Exception as error:  # lỗi bất ngờ cũng phải khoá trận
            results.append(CheckResult(number, name, False, f"{type(error).__name__}: {error}"))
    return results


def all_passed(results: list[CheckResult]) -> bool:
    return bool(results) and all(r.passed for r in results)


if __name__ == "__main__":
    outcome = preflight()
    for r in outcome:
        print(f"[{'ĐẠT ' if r.passed else 'TRƯỢT'}] {r.number}. {r.name}: {r.detail}")
    raise SystemExit(0 if all_passed(outcome) else 1)
