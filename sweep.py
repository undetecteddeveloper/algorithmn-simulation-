"""Chạy nhiều seed, quét tham số và kiểm xem kết luận nào còn đứng vững."""
from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor

import stats
from config import BAD, NICE, Config
from engine import Match
from preflight import all_passed, preflight

# Chỉ số tổng kết của một trận (tính trên nửa sau, khi việc học đã ổn hơn).
METRIC_LABELS = {
    "honest_rate": "Tỷ lệ làm thật trong dự án",
    "share_help": "Tỷ lệ lượt đi giúp",
    "share_invite": "Tỷ lệ lượt đi rủ",
    "share_sabotage": "Tỷ lệ lượt đi phá",
    "share_train": "Tỷ lệ lượt tự rèn",
    "share_rest": "Tỷ lệ lượt nghỉ",
    "forgive_rate": "Tỷ lệ tha thứ",
    "honest_to_nice": "Đáp 'làm thật' với người từng tử tế",
    "honest_to_bad": "Đáp 'làm thật' với người từng chơi xấu",
    "refuse_to_nice": "Từ chối người từng tử tế",
    "refuse_to_bad": "Từ chối người từng chơi xấu",
    "gini": "Bất bình đẳng tiền (Gini) cuối trận",
    "gini_early": "Gini đầu trận (lượt 10% đầu)",
    "skill_end": "Năng lực trung bình cuối trận (0–10)",
    "comm_end": "Giao tiếp trung bình cuối trận (0–10)",
}


def summarize(match: Match) -> dict:
    goals = stats.goals_of(match)
    rows = stats.series(match.history, goals)
    half = rows[len(rows) // 2 :]

    def mean(key):
        values = [r[key] for r in half if r[key] is not None]
        return sum(values) / len(values) if values else None

    out = {
        key: mean(key)
        for key in ("honest_rate", "share_help", "share_invite", "share_sabotage", "share_train",
                    "share_rest", "forgive_rate")
    }
    table = stats.response_table([match.history[0]] + match.history[1 + len(rows) // 2 :])
    for memory, suffix in ((NICE, "nice"), (BAD, "bad")):
        asked = sum(table[memory])
        out[f"refuse_to_{suffix}"] = table[memory][0] / asked if asked else None
        out[f"honest_to_{suffix}"] = table[memory][1] / asked if asked else None
    out["gini"] = rows[-1]["gini"]
    out["gini_early"] = rows[max(0, len(rows) // 10 - 1)]["gini"]
    out["skill_end"] = rows[-1]["skill_mean"]
    out["comm_end"] = rows[-1]["comm_mean"]
    for g in range(3):
        for field in ("money", "role", "total"):
            out[f"goal{g}_{field}"] = rows[-1][f"goal{g}_{field}"]
    return out


def _run_one(job) -> dict:
    cfg, seed = job
    return summarize(Match(cfg, seed).run())


def run_many(jobs: list, workers: int | None = None) -> list[dict]:
    """jobs = [(cfg, seed), ...]; giữ nguyên thứ tự kết quả."""
    workers = workers or min(len(jobs), os.cpu_count() or 1)
    if workers <= 1:
        return [_run_one(job) for job in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_run_one, jobs))


def sweep(cfg: Config, parameter: str, values: list, seeds: list[int], workers=None) -> list[dict]:
    """Quét một tham số. Mỗi phần tử: {value, seed, ...chỉ số}."""
    configs = [cfg.with_(**{parameter: v}) for v in values]
    for value, c in zip(values, configs):
        failed = [r for r in preflight(c) if not r.passed]
        if failed:
            raise ValueError(f"{parameter}={value} trượt kiểm tra: {failed[0].name} ({failed[0].detail})")
    jobs = [(c, seed) for c in configs for seed in seeds]
    results = run_many(jobs, workers)
    keys = [(v, seed) for v in values for seed in seeds]
    return [{"value": v, "seed": seed, **res} for (v, seed), res in zip(keys, results)]


# ---------------------------------------------------------------- độ vững


def variants(cfg: Config) -> list[tuple[str, Config]]:
    """Các cách đổi giả định mà trợ lý tự đặt ra (không ai duyệt)."""
    return [
        ("Như trận này", cfg),
        ("Ghế quyền lực không giới hạn", cfg.with_(role_zero_sum=False)),
        ("Ít coi trọng tương lai (gamma 0.5)", cfg.with_(gamma=0.5)),
        ("Rất coi trọng tương lai (gamma 0.99)", cfg.with_(gamma=0.99)),
        ("Dự án ít lời hơn (k gốc 1.0)", cfg.with_(k_base=1.0)),
        ("Dự án lời hơn (k gốc 1.35)", cfg.with_(k_base=1.35)),
        ("Không bao giờ lỡ tay", cfg.with_(noise=0.0)),
        ("Lỡ tay nhiều (15%)", cfg.with_(noise=0.15)),
    ]


def _top_goal(m: dict, field: str, goal: int) -> bool:
    return all(m[f"goal{goal}_{field}"] > m[f"goal{g}_{field}"] for g in range(3) if g != goal)


def _more(a, b, margin: float = 0.0) -> bool | None:
    if a is None or b is None:
        return None
    return a > b + margin


# (mã, câu kết luận, hàm(kết quả học, kết quả chọn bừa cùng seed) -> đúng/sai)
CONCLUSIONS = [
    ("honest", "Trong dự án, người ta làm thật nhiều hơn gian",
     lambda m, r: _more(m["honest_rate"], 0.5)),
    ("honest_vs_random", "Học xong, người ta làm thật nhiều hơn hẳn so với chọn bừa (+5 điểm %)",
     lambda m, r: _more(m["honest_rate"], r["honest_rate"], 0.05)),
    ("sabotage_vs_random", "Học xong, người ta ít đi phá hơn so với chọn bừa",
     lambda m, r: _more(r["share_sabotage"], m["share_sabotage"])),
    ("reciprocity", "Người ta làm thật với người từng tử tế nhiều hơn với người từng chơi xấu (+5 điểm %)",
     lambda m, r: _more(m["honest_to_nice"], m["honest_to_bad"], 0.05)),
    ("avoid", "Người ta từ chối người từng chơi xấu nhiều hơn người từng tử tế (+5 điểm %)",
     lambda m, r: _more(m["refuse_to_bad"], m["refuse_to_nice"], 0.05)),
    ("forgive", "Vẫn có tha thứ: trên 10% lời mời từ người từng chơi xấu được đáp bằng làm thật",
     lambda m, r: _more(m["honest_to_bad"], 0.10)),
    ("inequality", "Chênh lệch giàu nghèo cuối trận lớn hơn đầu trận",
     lambda m, r: _more(m["gini"], m["gini_early"])),
    ("goal_money", "Nhóm mục tiêu Tiền giàu nhất",
     lambda m, r: _top_goal(m, "money", 0)),
    ("goal_role", "Nhóm mục tiêu Thăng chức có vai trò cao nhất",
     lambda m, r: _top_goal(m, "role", 1)),
    ("goal_stats", "Nhóm mục tiêu Chỉ số có tổng chỉ số cao nhất",
     lambda m, r: _top_goal(m, "total", 2)),
]


COMPARES_WITH_RANDOM = {"honest_vs_random", "sabotage_vs_random"}


def verdict(overall: float | None, worst: float | None) -> str:
    if overall is None:
        return "Thiếu dữ liệu"
    if overall >= 0.8 and worst >= 0.6:
        return "Đứng vững"
    if overall <= 0.2:
        return "Không đúng"
    return "Phụ thuộc giả định / may rủi"


def robustness(cfg: Config, seeds: list[int], workers=None) -> dict:
    """Mỗi biến thể chạy mọi seed, kèm một trận 'chọn bừa' (không học) làm mốc."""
    names_configs = [
        (name, c) for name, c in variants(cfg) if all_passed(preflight(c))
    ]
    skipped = [name for name, _ in variants(cfg) if name not in {n for n, _ in names_configs}]
    jobs = []
    for _, c in names_configs:
        for seed in seeds:
            jobs.append((c, seed))
            jobs.append((c.with_(eps_start=1.0, eps_end=1.0), seed))
    results = run_many(jobs, workers)
    learned = results[0::2]
    baseline = results[1::2]
    n = len(seeds)

    rows = []
    for code, text, test in CONCLUSIONS:
        cells, hits, total = [], 0, 0
        for v in range(len(names_configs)):
            outcomes = [test(learned[v * n + s], baseline[v * n + s]) for s in range(n)]
            valid = [o for o in outcomes if o is not None]
            cells.append({"held": sum(valid), "of": len(valid)})
            hits += sum(valid)
            total += len(valid)
        overall = hits / total if total else None
        worst = min((c["held"] / c["of"] for c in cells if c["of"]), default=None)
        # Cùng phép thử áp lên trận chọn bừa: nếu chọn bừa cũng đạt thì kết luận
        # không nói gì về việc học.
        random_cell = None
        if code not in COMPARES_WITH_RANDOM:
            outcomes = [o for o in (test(r, r) for r in baseline) if o is not None]
            random_cell = {"held": sum(outcomes), "of": len(outcomes)}
        rows.append({"code": code, "text": text, "cells": cells, "overall": overall,
                     "random": random_cell, "verdict": verdict(overall, worst)})

    metrics = {}
    for v, (name, _) in enumerate(names_configs):
        metrics[name] = _spread(learned[v * n : (v + 1) * n])
    metrics["Chọn bừa (không học)"] = _spread(baseline[0:n])
    return {
        "seeds": seeds,
        "variants": [name for name, _ in names_configs],
        "skipped": skipped,
        "conclusions": rows,
        "metrics": metrics,
    }


def _spread(results: list[dict]) -> dict:
    out = {}
    for key in METRIC_LABELS:
        values = [r[key] for r in results if r[key] is not None]
        out[key] = (
            {"mean": sum(values) / len(values), "min": min(values), "max": max(values)}
            if values
            else None
        )
    return out


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Kiểm độ vững của kết luận qua nhiều seed.")
    parser.add_argument("--seeds", type=int, default=8, help="số seed cho mỗi biến thể")
    parser.add_argument("--first-seed", type=int, default=42)
    args = parser.parse_args(argv)
    out = robustness(Config(), list(range(args.first_seed, args.first_seed + args.seeds)))
    for row in out["conclusions"]:
        cells = " ".join(f"{c['held']}/{c['of']}" for c in row["cells"])
        rnd = row["random"]
        note = f"  | chọn bừa {rnd['held']}/{rnd['of']}" if rnd else ""
        print(f"{row['verdict']:<28} {row['text']}  [{cells}]{note}")
    for name, spread in out["metrics"].items():
        line = ", ".join(f"{k}={v['mean']:.3f}" for k, v in spread.items() if v)
        print(f"{name}: {line}")


if __name__ == "__main__":
    main()
