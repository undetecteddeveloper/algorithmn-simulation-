"""Đổi sự kiện thành câu tiếng Việt (giao diện dùng; báo cáo HTML có bản JS tương ứng
trong report_template.html)."""
from __future__ import annotations

from config import ATTR_NAMES, HONEST

EVENT_GROUPS = {
    "Nghỉ": ("rest",),
    "Tự rèn": ("train",),
    "Giúp": ("help",),
    "Dự án chung": ("project",),
    "Lời mời không thành": ("refused", "busy"),
    "Phá hoại": ("sabotage",),
    "Tin đồn": ("gossip",),
    "Đánh đổi thế mạnh": ("tradeoff",),
    "Đổi ghế quyền lực": ("role_comp", "role_share"),
}


def _money(value: float) -> str:
    return f"{value:+.1f}"


def _move(move: int, slipped: bool) -> str:
    word = "làm thật" if move == HONEST else "gian"
    return word + (" (lỡ tay)" if slipped else "")


def sentence(e: dict) -> str:
    kind = e["type"]
    a = f"#{e['a']}"
    b = f"#{e['b']}" if "b" in e else ""
    attr = ATTR_NAMES[e["attr"]] if e.get("attr") is not None else ""
    if kind == "rest":
        return f"{a} nghỉ, không làm gì."
    if kind == "train":
        return f"{a} tự rèn {attr} và tăng 1 điểm." if e["ok"] else f"{a} tự rèn {attr} nhưng chưa tiến bộ."
    if kind == "help":
        if e["attr"] is None:
            return f"{a} định giúp {b} nhưng không còn gì hơn để chỉ."
        if e["ok"]:
            return f"{a} giúp {b}: {b} tăng 1 điểm {attr}."
        return f"{a} giúp {b} về {attr} nhưng chưa có kết quả."
    if kind == "sabotage":
        seen = "Bị phát hiện!" if e["detected"] else "Không ai biết."
        if not e["ok"]:
            return f"{a} tìm cách phá {b} nhưng không thành. {seen}"
        return f"{a} phá {b}: {b} mất 1 điểm {attr}. {seen}"
    if kind == "refused":
        return f"{a} rủ {b} làm chung nhưng bị từ chối."
    if kind == "busy":
        return f"{a} rủ {b} nhưng {b} đang bận."
    if kind == "project":
        return (
            f"{a} và {b} làm dự án chung: {a} {_move(e['move_a'], e['slip_a'])} ({_money(e['gain_a'])} tiền), "
            f"{b} {_move(e['move_b'], e['slip_b'])} ({_money(e['gain_b'])} tiền)."
        )
    if kind == "tradeoff":
        return f"{a} phải đánh đổi: {attr} tụt từ {e['old']} xuống {e['new']}."
    if kind == "role_comp":
        return f"{a} mất 1 điểm vai trò, ghế đó sang {b}."
    if kind == "role_share":
        return f"1 điểm vai trò rời {a} và được chuyển cho {b}."
    if kind == "gossip":
        hearers = ", ".join(f"#{h}" for h in e["hearers"])
        return f"Tin đồn: {hearers} nghe rằng {a} chơi xấu {b}."
    return str(e)


def involves(e: dict, person: int) -> bool:
    return e.get("a") == person or e.get("b") == person or person in e.get("hearers", ())
