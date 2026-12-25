"""Xuất một trận thành MỘT file HTML tĩnh (không cần mạng, không cần máy chủ).

    python report.py --seed 42            # một trận
    python report.py --seed 42 --sweep    # thêm mục kiểm độ vững (lâu hơn)
    python report.py --set help_cost=1 --compare help_cost=0 --sweep   # so hai luật
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from array import array
from pathlib import Path

import networkx as nx

import stats
import sweep
from config import GOAL_NAMES, PARAM_LABELS, Config
from engine import InvariantError, Match
from preflight import all_passed, preflight

TEMPLATE = Path(__file__).with_name("report_template.html")

# Thứ tự trường của từng loại sự kiện khi nén vào báo cáo.
_INVITE_FIELDS = ["a", "b", "mem_a", "mem_b", "rel"]
EVENT_FIELDS = {
    "rest": ["a"],
    "train": ["a", "attr", "ok"],
    "help": ["a", "b", "attr", "ok"],
    "sabotage": ["a", "b", "attr", "ok", "detected"],
    "project": _INVITE_FIELDS + ["move_a", "move_b", "slip_a", "slip_b", "gain_a", "gain_b"],
    "refused": _INVITE_FIELDS,
    "busy": _INVITE_FIELDS,
    "tradeoff": ["a", "attr", "old", "new"],
    "role_comp": ["a", "b"],
    "role_share": ["a", "b"],
    "gossip": ["a", "b", "hearers"],
}
EVENT_TYPES = list(EVENT_FIELDS)

SERIES_KEYS = [
    "share_help", "share_invite", "share_sabotage", "share_train", "share_rest", "honest_rate",
    "projects", "sabotage", "sabotage_ok", "sabotage_detected", "forgive", "forgive_rate",
    "gini", "money_mean", "skill_mean", "comm_mean", "role_mean",
] + [f"goal{g}_{f}" for g in range(3) for f in ("money", "role", "total")]


def encode_event(event: dict) -> list:
    out = [EVENT_TYPES.index(event["type"])]
    for name in EVENT_FIELDS[event["type"]]:
        value = event[name]
        out.append(int(value) if isinstance(value, bool) else value)
    return out


def decode_event(row: list) -> dict:
    kind = EVENT_TYPES[row[0]]
    return {"type": kind, **dict(zip(EVENT_FIELDS[kind], row[1:]))}


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def layout(match: Match) -> list:
    """Vị trí các nút trong đồ thị quan hệ: ai hợp tác nhiều thì đứng gần nhau."""
    cooperate, _ = stats.relations(match.history)
    graph = nx.Graph()
    graph.add_nodes_from(range(len(match.agents)))
    graph.add_weighted_edges_from((a, b, w) for (a, b), w in cooperate.items())
    pos = nx.spring_layout(graph, seed=1, iterations=80)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]

    def scale(v, values):
        span = max(values) - min(values)
        return round((v - min(values)) / span, 4) if span else 0.5

    return [[scale(pos[i][0], xs), scale(pos[i][1], ys)] for i in range(len(match.agents))]


def _series(match: Match) -> dict:
    rows = stats.series(match.history, stats.goals_of(match))
    return {k: [None if r[k] is None else round(r[k], 4) for r in rows] for k in SERIES_KEYS}


def variant_name(cfg: Config, changed: list[str]) -> str:
    """Tên dễ đọc của một luật, chỉ nêu những tham số khác nhau giữa các cột."""
    parts = []
    for key in changed:
        value = getattr(cfg, key)
        if key == "help_cost":
            parts.append(f"Giúp tốn phí {value:g}" if value else "Giúp miễn phí")
        elif key == "allow_rest":
            parts.append("có Nghỉ" if value else "không Nghỉ")
        else:
            parts.append(f"{key} = {value}")
    return ", ".join(parts)


def comparison(match: Match, others: list[tuple[Match, dict | None]]) -> dict:
    """Các trận đối chứng (cùng seed, khác vài tham số) đặt cạnh trận chính."""
    mine = match.cfg.to_dict()
    changed = [k for k in mine if any(o.cfg.to_dict()[k] != mine[k] for o, _ in others)]
    changed.sort(key=lambda k: {"help_cost": 0, "allow_rest": 1}.get(k, 2))
    return {
        "mine": variant_name(match.cfg, changed),
        "changed": [PARAM_LABELS.get(k, k) for k in changed],
        "others": [
            {
                "name": variant_name(other.cfg, changed),
                "series": _series(other),
                "summary": sweep.summarize(other),
                "robustness": robustness,
            }
            for other, robustness in others
        ],
    }


def build_data(match: Match, checks: list, robustness: dict | None = None, compare: dict | None = None) -> dict:
    goals = stats.goals_of(match)
    attrs = bytearray()
    money = array("i")
    for record in match.history:
        for triple in record.attrs:
            attrs.extend(triple)
        money.extend(round(m * 100) for m in record.money)
    if sys.byteorder == "big":
        money.byteswap()
    return {
        "seed": match.seed,
        "n": len(match.agents),
        "T": match.turn,
        "config": match.cfg.to_dict(),
        "labels": PARAM_LABELS,
        "goalNames": GOAL_NAMES,
        "goals": goals,
        "checks": [{"n": c.number, "name": c.name, "ok": c.passed, "detail": c.detail} for c in checks],
        "types": EVENT_TYPES,
        "fields": EVENT_FIELDS,
        "attrs": _b64(bytes(attrs)),
        "money": _b64(money.tobytes()),
        "events": [[encode_event(e) for e in record.events] for record in match.history],
        "series": _series(match),
        "compare": compare,
        "layout": layout(match),
        "summary": sweep.summarize(match),
        "metricLabels": sweep.METRIC_LABELS,
        "robustness": robustness,
    }


def render(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload)


def _parse_override(text: str) -> tuple[str, object]:
    name, _, raw = text.partition("=")
    if name not in Config.field_names() or not raw:
        raise SystemExit(f"Tham số không hợp lệ: {text!r}. Ví dụ đúng: --set noise=0.1")
    current = getattr(Config(), name)
    if isinstance(current, bool):
        if raw.lower() not in ("true", "false", "1", "0"):
            raise SystemExit(f"{name} chỉ nhận true hoặc false")
        return name, raw.lower() in ("true", "1")
    return name, type(current)(raw)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Chạy một trận và xuất báo cáo HTML.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--people", type=int, help="số người (mặc định 100)")
    parser.add_argument("--turns", type=int, help="số tuần (mặc định 500)")
    parser.add_argument("--set", action="append", default=[], metavar="TÊN=GIÁTRỊ", help="đổi một tham số")
    parser.add_argument("--compare", action="append", default=[], metavar="TÊN=GIÁTRỊ[,TÊN=GIÁTRỊ]",
                        help="thêm một trận đối chứng; lặp lại tuỳ chọn để thêm nhiều trận (tối đa 3)")
    parser.add_argument("--sweep", action="store_true", help="thêm mục kiểm độ vững qua nhiều seed")
    parser.add_argument("--sweep-seeds", type=int, default=8)
    parser.add_argument("-o", "--out", help="đường dẫn file xuất")
    args = parser.parse_args(argv)

    changes = dict(_parse_override(item) for item in args.set)
    if args.people is not None:
        changes["n_agents"] = args.people
    if args.turns is not None:
        changes["n_turns"] = args.turns
    cfg = Config(**changes)
    other_cfgs = [cfg.with_(**dict(_parse_override(p) for p in item.split(","))) for item in args.compare]
    if len(other_cfgs) > 3:
        raise SystemExit("Tối đa 3 trận đối chứng")
    for other_cfg in other_cfgs:
        if other_cfg == cfg or other_cfg.n_turns != cfg.n_turns:
            raise SystemExit("--compare phải khác trận chính và giữ nguyên số tuần")
        failed = [c for c in preflight(other_cfg) if not c.passed]
        if failed:
            print(f"Trận đối chứng trượt mục {failed[0].number}: {failed[0].detail}", file=sys.stderr)
            return 1

    checks = preflight(cfg)
    for c in checks:
        print(f"[{'ĐẠT ' if c.passed else 'TRƯỢT'}] {c.number}. {c.name}")
    if not all_passed(checks):
        for c in checks:
            if not c.passed:
                print(f"Mục {c.number} trượt: {c.detail}", file=sys.stderr)
        print("Kiểm tra trước trận không đạt nên KHÔNG bắt đầu trận.", file=sys.stderr)
        return 1

    started = time.time()
    try:
        match = Match(cfg, args.seed).run()
        others = [Match(c, args.seed).run() for c in other_cfgs]
    except InvariantError as error:
        print(error, file=sys.stderr)
        return 2
    print(f"Đã chạy trận seed {args.seed}: {cfg.n_agents} người x {cfg.n_turns} tuần, {time.time() - started:.1f}s")

    robustness = None
    other_robustness = [None] * len(other_cfgs)
    if args.sweep:
        started = time.time()
        seeds = list(range(args.seed, args.seed + args.sweep_seeds))
        robustness = sweep.robustness(cfg, seeds)
        other_robustness = [sweep.robustness(c, seeds) for c in other_cfgs]
        print(f"Đã kiểm độ vững qua {len(seeds)} seed, {time.time() - started:.1f}s")

    out = Path(args.out or f"reports/bao_cao_seed{args.seed}.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    compare = comparison(match, list(zip(others, other_robustness))) if others else None
    out.write_text(render(build_data(match, checks, robustness, compare)), encoding="utf-8")
    print(f"Đã xuất {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
