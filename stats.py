"""Thống kê rút ra từ log trận đấu. Chỉ đọc, không ảnh hưởng mô phỏng."""
from __future__ import annotations

from collections import Counter

from config import BAD, CHEAT, HONEST, NICE, UNKNOWN


def gini(values) -> float:
    """Gini trên giá trị đã tịnh tiến để không âm (0 = đều, gần 1 = rất chênh)."""
    if not values:
        return 0.0
    low = min(values)
    shifted = sorted(v - low for v in values)
    total = sum(shifted)
    if total <= 0:
        return 0.0
    n = len(shifted)
    weighted = sum((i + 1) * v for i, v in enumerate(shifted))
    return (2 * weighted) / (n * total) - (n + 1) / n


def intent(move: int, slipped: bool) -> int:
    """Điều người đó ĐỊNH làm (trước khi lỡ tay)."""
    if not slipped:
        return move
    return CHEAT if move == HONEST else HONEST


def turn_counts(events: list) -> dict:
    """Các số đếm thô của một lượt."""
    c = Counter()
    for e in events:
        kind = e["type"]
        if kind == "rest":
            c["rest"] += 1
        elif kind == "train":
            c["train"] += 1
        elif kind == "help":
            c["help"] += 1
            c["help_ok"] += e["ok"]
        elif kind == "sabotage":
            c["sabotage"] += 1
            c["sabotage_ok"] += e["ok"]
            c["sabotage_detected"] += e["detected"]
        elif kind in ("project", "refused", "busy"):
            c["invite"] += 1
            c[f"rel_{e['rel']}"] += 1
            # Rủ người mình đang nhớ là chơi xấu cũng là một lần tha thứ.
            if e["mem_a"] == BAD:
                c["forgive"] += 1
            if kind == "refused":
                c["refused"] += 1
                c[f"resp_{e['mem_b']}_0"] += 1
            elif kind == "busy":
                c["busy"] += 1
            else:
                c["project"] += 1
                c["honest"] += (e["move_a"] == HONEST) + (e["move_b"] == HONEST)
                choice_b = intent(e["move_b"], e["slip_b"])
                c[f"resp_{e['mem_b']}_{choice_b}"] += 1
                if choice_b == HONEST:
                    c["accept_honest"] += 1
                    if e["mem_b"] == BAD:
                        c["forgive"] += 1
        elif kind == "gossip":
            c["gossip"] += 1
    return c


def _ratio(top: float, bottom: float) -> float | None:
    return top / bottom if bottom else None


def turn_stats(record, goals: list[int]) -> dict:
    c = turn_counts(record.events)
    n = len(record.attrs)
    actions = c["help"] + c["invite"] + c["sabotage"] + c["train"] + c["rest"]
    row = {
        "turn": record.turn,
        "share_help": _ratio(c["help"], actions),
        "share_invite": _ratio(c["invite"], actions),
        "share_sabotage": _ratio(c["sabotage"], actions),
        "share_train": _ratio(c["train"], actions),
        "share_rest": _ratio(c["rest"], actions),
        "honest_rate": _ratio(c["honest"], 2 * c["project"]),
        "projects": c["project"],
        "refused": c["refused"],
        "busy": c["busy"],
        "sabotage": c["sabotage"],
        "sabotage_ok": c["sabotage_ok"],
        "sabotage_detected": c["sabotage_detected"],
        "forgive": c["forgive"],
        "forgive_rate": _ratio(c["forgive"], c["invite"] + c["accept_honest"]),
        "gossip": c["gossip"],
        "gini": gini(record.money),
        "money_mean": sum(record.money) / n,
        "skill_mean": sum(a[0] for a in record.attrs) / n,
        "comm_mean": sum(a[1] for a in record.attrs) / n,
        "role_mean": sum(a[2] for a in record.attrs) / n,
    }
    for g in range(3):
        members = [i for i, goal in enumerate(goals) if goal == g]
        size = len(members)
        row[f"goal{g}_money"] = _ratio(sum(record.money[i] for i in members), size)
        row[f"goal{g}_role"] = _ratio(sum(record.attrs[i][2] for i in members), size)
        row[f"goal{g}_total"] = _ratio(sum(sum(record.attrs[i]) for i in members), size)
    return row


def series(history: list, goals: list[int]) -> list[dict]:
    """Một dòng cho mỗi lượt đã chơi (bỏ lượt 0)."""
    return [turn_stats(record, goals) for record in history[1:]]


def rolling(values: list, window: int) -> list:
    """Trung bình trượt `window` lượt gần nhất, bỏ qua lượt không có dữ liệu."""
    out, total, count = [], 0.0, 0
    for i, v in enumerate(values):
        if v is not None:
            total += v
            count += 1
        if i >= window and values[i - window] is not None:
            total -= values[i - window]
            count -= 1
        out.append(total / count if count else None)
    return out


def response_table(history: list) -> list[list[int]]:
    """[trí nhớ của người được rủ][từ chối, làm thật, gian] -> số lần."""
    table = [[0, 0, 0] for _ in range(3)]
    for record in history[1:]:
        c = turn_counts(record.events)
        for memory in (UNKNOWN, NICE, BAD):
            for choice in range(3):
                table[memory][choice] += c[f"resp_{memory}_{choice}"]
    return table


def memory_at(history: list, turn: int) -> list[dict]:
    """Dựng lại trí nhớ của mọi người sau lượt `turn` từ log."""
    memory = [dict() for _ in history[0].attrs]
    for record in history[1 : turn + 1]:
        # Tin đồn chỉ đến người chưa biết gì, nên trải nghiệm trực tiếp luôn đè lên.
        for e in record.events:
            if e["type"] == "gossip":
                for hearer in e["hearers"]:
                    memory[hearer][e["a"]] = BAD
        for e in record.events:
            if e["type"] == "help":
                memory[e["b"]][e["a"]] = NICE
            elif e["type"] == "sabotage" and e["detected"]:
                memory[e["b"]][e["a"]] = BAD
            elif e["type"] == "project":
                memory[e["a"]][e["b"]] = NICE if e["move_b"] == HONEST else BAD
                memory[e["b"]][e["a"]] = NICE if e["move_a"] == HONEST else BAD
    return memory


def relations(history: list, start: int = 1, end: int | None = None):
    """(hợp tác: cặp không hướng -> số dự án cả hai làm thật,
    phá: (kẻ phá, nạn nhân) -> số lần)."""
    end = len(history) - 1 if end is None else end
    cooperate, sabotage = Counter(), Counter()
    for record in history[start : end + 1]:
        for e in record.events:
            if e["type"] == "project" and e["move_a"] == HONEST and e["move_b"] == HONEST:
                cooperate[tuple(sorted((e["a"], e["b"])))] += 1
            elif e["type"] == "sabotage":
                sabotage[(e["a"], e["b"])] += 1
    return cooperate, sabotage


def friends_and_enemies(history: list, person: int, end: int | None = None, top: int = 8):
    """Ai đối xử tốt / xấu với người này nhiều nhất (nhìn toàn cảnh, kể cả việc
    người đó không phát hiện)."""
    end = len(history) - 1 if end is None else end
    good, bad = Counter(), Counter()
    for record in history[1 : end + 1]:
        for e in record.events:
            kind = e["type"]
            if kind == "help" and e["b"] == person:
                good[e["a"]] += 1
            elif kind == "sabotage" and e["b"] == person:
                bad[e["a"]] += 1
            elif kind == "project" and person in (e["a"], e["b"]):
                other, move = (e["b"], e["move_b"]) if e["a"] == person else (e["a"], e["move_a"])
                (good if move == HONEST else bad)[other] += 1
    return good.most_common(top), bad.most_common(top)


def goals_of(match) -> list[int]:
    return [a.goal for a in match.agents]
