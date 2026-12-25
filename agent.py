"""Trạng thái một cá nhân và cách học (bảng giá trị, ε-greedy).

Không gán tính cách: mọi bảng giá trị bắt đầu bằng 0.
"""
from __future__ import annotations

import random
from collections import deque

from config import COMM, ROLE, SKILL

# Bảng hành động chủ động: GIÚP/RỦ/PHÁ x 9 ngữ cảnh, sau đó RÈN x 3 thuộc tính.
N_CONTEXTS = 9
HELP, INVITE, SABOTAGE, TRAIN, REST = 0, 1, 2, 3, 4
ACTION_NAMES = ("Giúp", "Rủ làm chung", "Phá", "Tự rèn", "Nghỉ")
TRAIN_OFFSET = 3 * N_CONTEXTS
REST_KEY = TRAIN_OFFSET + 3  # Nghỉ không gắn với ai nên không có ngữ cảnh
N_ACTION_KEYS = REST_KEY + 1
N_RESPONSES = 3  # từ chối, làm thật, gian
N_MOVES = 2  # làm thật, gian


def context_of(memory: int, role_diff: int) -> int:
    """Ngữ cảnh về đối phương: (trí nhớ) x (vai trò của họ so với mình)."""
    relation = 0 if role_diff < -1 else (2 if role_diff > 1 else 1)
    return memory * 3 + relation


class Agent:
    __slots__ = ("id", "attrs", "money", "goal", "memory", "q_act", "q_resp", "q_move")

    def __init__(self, agent_id: int, attrs: list[int], money: float, goal: int):
        self.id = agent_id
        self.attrs = list(attrs)
        self.money = money
        self.goal = goal
        # Chỉ lưu người đã biết; không có trong dict nghĩa là CHƯA BIẾT.
        self.memory: dict[int, int] = {}
        self.q_act = [0.0] * N_ACTION_KEYS
        self.q_resp = [0.0] * (N_CONTEXTS * N_RESPONSES)
        self.q_move = [0.0] * (N_CONTEXTS * N_MOVES)

    @property
    def skill(self) -> int:
        return self.attrs[SKILL]

    @property
    def comm(self) -> int:
        return self.attrs[COMM]

    @property
    def role(self) -> int:
        return self.attrs[ROLE]


def select(q: list[float], options, eps: float, rng: random.Random) -> int:
    """ε-greedy trên các khoá hợp lệ. Hoà điểm thì chọn ngẫu nhiên (trung tính)."""
    if rng.random() < eps:
        return rng.choice(options)
    best = max([q[o] for o in options])
    ties = [o for o in options if q[o] == best]
    return ties[0] if len(ties) == 1 else rng.choice(ties)


class Learner:
    """Cập nhật mỗi quyết định bằng lợi tức `horizon` lượt: G = Σ γ^i * r."""

    __slots__ = ("horizon", "alpha", "discounts", "pending", "rewards")

    def __init__(self, horizon: int, gamma: float, alpha: float):
        self.horizon = horizon
        self.alpha = alpha
        self.discounts = [gamma**i for i in range(horizon)]
        self.pending: deque = deque()  # quyết định của từng lượt chưa đủ dữ liệu
        self.rewards: deque = deque()

    def observe(self, decisions: list, reward: float) -> None:
        """`decisions` là danh sách (bảng_q, khoá) đã chọn trong lượt này."""
        self.pending.append(decisions)
        self.rewards.append(reward)
        if len(self.pending) < self.horizon:
            return
        g = 0.0
        for discount, r in zip(self.discounts, self.rewards):
            g += discount * r
        for q, key in self.pending.popleft():
            q[key] += self.alpha * (g - q[key])
        self.rewards.popleft()
