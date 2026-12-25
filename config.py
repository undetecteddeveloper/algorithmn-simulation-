"""Mọi con số của mô phỏng nằm ở đây.

Người dùng chỉ chốt các ý ở mục 1 của HANDOFF.md. Toàn bộ giá trị bên dưới là
MẶC ĐỊNH DO TRỢ LÝ ĐỀ XUẤT, chưa được duyệt. Đổi ở đây (hoặc trên giao diện),
không viết số cứng trong luật.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace

ATTR_NAMES = ("năng lực", "giao tiếp", "vai trò")
SKILL, COMM, ROLE = 0, 1, 2

GOAL_NAMES = ("Tiền", "Thăng chức", "Chỉ số")
GOAL_MONEY, GOAL_PROMOTION, GOAL_STATS = 0, 1, 2

MEMORY_NAMES = ("Chưa biết", "Tử tế", "Chơi xấu")
UNKNOWN, NICE, BAD = 0, 1, 2

RELATION_NAMES = ("vai trò thấp hơn", "vai trò ngang (±1)", "vai trò cao hơn")

# Phản hồi lời mời và cách chơi trong dự án.
REFUSE, HONEST, CHEAT = 0, 1, 2
MOVE_NAMES = ("từ chối", "làm thật", "gian")


@dataclass(frozen=True)
class Config:
    # Quy mô
    n_agents: int = 100
    n_turns: int = 500
    # Chỉ số
    attr_max: int = 10
    high: int = 7
    money_start: float = 10.0
    role_zero_sum: bool = True
    # Cho phép NGHỈ: không tốn gì, không tác động ai (False là luật ban đầu)
    allow_rest: bool = False
    salary_per_role: float = 0.2
    # RÈN
    train_cost: float = 1.0
    train_prob: float = 0.3
    # GIÚP (help_cost = 0 là luật ban đầu: giúp miễn phí)
    help_cost: float = 0.0
    help_base: float = 0.3
    help_comm: float = 0.05
    # PHÁ
    sabotage_cost: float = 1.0
    sabotage_prob: float = 0.5
    detect_base: float = 0.1
    detect_comm: float = 0.06
    # Dự án chung
    effort_base: float = 1.0
    k_base: float = 1.2
    k_comm: float = 0.06
    noise: float = 0.03
    # Tin đồn: xác suất = gossip_base + gossip_comm * giao tiếp của nạn nhân
    gossip_base: float = 0.0
    gossip_comm: float = 0.1
    gossip_count: int = 3
    # Mục tiêu (phần thưởng)
    money_scale: float = 5.0
    goal_weight: float = 0.7
    money_weight: float = 0.3
    # Học
    eps_start: float = 0.2
    eps_end: float = 0.02
    gamma: float = 0.9
    horizon: int = 10
    alpha: float = 0.1

    def __post_init__(self) -> None:
        if self.n_agents < 2:
            raise ValueError("n_agents phải từ 2 trở lên")
        if self.n_turns < 1 or self.horizon < 1:
            raise ValueError("n_turns và horizon phải từ 1 trở lên")
        if not 0 < self.high <= self.attr_max:
            raise ValueError("high phải nằm trong 1..attr_max")
        if self.money_scale == 0:
            raise ValueError("money_scale phải khác 0")
        for name in ("train_prob", "sabotage_prob", "noise", "eps_start", "eps_end"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} phải nằm trong 0..1")

    def with_(self, **changes) -> "Config":
        return replace(self, **changes)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def field_names(cls) -> list[str]:
        return [f.name for f in fields(cls)]


# Nhãn dễ hiểu cho giao diện và báo cáo.
PARAM_LABELS = {
    "n_agents": "Số người trong công ty",
    "n_turns": "Số tuần (lượt) của một trận",
    "attr_max": "Điểm chỉ số tối đa",
    "high": "Từ bao nhiêu điểm thì tính là 'cao'",
    "money_start": "Tiền ban đầu",
    "role_zero_sum": "Tổng điểm vai trò cố định (ghế quyền lực có hạn)",
    "allow_rest": "Cho phép Nghỉ (không làm gì, không tốn gì)",
    "salary_per_role": "Lương mỗi tuần trên 1 điểm vai trò",
    "train_cost": "Phí tự rèn",
    "train_prob": "Xác suất tự rèn thành công",
    "help_cost": "Phí giúp người khác (0 = miễn phí)",
    "help_base": "Xác suất giúp thành công (phần gốc)",
    "help_comm": "Cộng thêm cho mỗi điểm giao tiếp của người giúp",
    "sabotage_cost": "Phí phá hoại",
    "sabotage_prob": "Xác suất phá hoại thành công",
    "detect_base": "Xác suất bị phát hiện (phần gốc)",
    "detect_comm": "Cộng thêm cho mỗi điểm giao tiếp của nạn nhân",
    "effort_base": "Công bỏ ra trong dự án = năng lực + số này",
    "k_base": "Hệ số sinh lời của dự án (phần gốc)",
    "k_comm": "Cộng thêm cho mỗi điểm giao tiếp trung bình của cặp",
    "noise": "Xác suất lỡ tay (làm thật thành gian và ngược lại)",
    "gossip_base": "Xác suất có tin đồn (phần gốc)",
    "gossip_comm": "Cộng thêm cho mỗi điểm giao tiếp của nạn nhân",
    "gossip_count": "Số người nghe tin đồn",
    "money_scale": "Chia tiền lãi cho số này khi tính điểm thưởng",
    "goal_weight": "Trọng số mục tiêu chính",
    "money_weight": "Trọng số tiền trong mục tiêu phụ",
    "eps_start": "Mức thử ngẫu nhiên đầu trận",
    "eps_end": "Mức thử ngẫu nhiên cuối trận",
    "gamma": "Độ coi trọng tương lai (gamma)",
    "horizon": "Số tuần nhìn về sau khi học",
    "alpha": "Tốc độ học",
}
