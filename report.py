"""Xuất một trận thành MỘT file HTML tĩnh (không cần mạng, không cần máy chủ).

    python report.py --seed 42            # một trận
    python report.py --seed 42 --sweep    # thêm mục kiểm độ vững (lâu hơn)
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
    "share_help", "share_invite", "share_sabotage", "share_train", "honest_rate",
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


def build_data(match: Match, checks: list, robustness: dict | None = None) -> dict:
    goals = stats.goals_of(match)
    rows = stats.series(match.history, goals)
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
        "series": {k: [None if r[k] is None else round(r[k], 4) for r in rows] for k in SERIES_KEYS},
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
    except InvariantError as error:
        print(error, file=sys.stderr)
        return 2
    print(f"Đã chạy trận seed {args.seed}: {cfg.n_agents} người x {cfg.n_turns} tuần, {time.time() - started:.1f}s")

    robustness = None
    if args.sweep:
        started = time.time()
        seeds = list(range(args.seed, args.seed + args.sweep_seeds))
        robustness = sweep.robustness(cfg, seeds)
        print(f"Đã kiểm độ vững qua {len(seeds)} seed, {time.time() - started:.1f}s")

    out = Path(args.out or f"reports/bao_cao_seed{args.seed}.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(build_data(match, checks, robustness)), encoding="utf-8")
    print(f"Đã xuất {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
