import json
import re

import report
import stats
import sweep
from config import Config
from engine import Match
from preflight import preflight
from text import sentence

CFG = Config(n_agents=20, n_turns=60)


def test_gini():
    assert stats.gini([5, 5, 5]) == 0
    assert stats.gini([]) == 0
    assert abs(stats.gini([0, 0, 0, 10]) - 0.75) < 1e-12
    assert abs(stats.gini([-10, -10, -10, 0]) - 0.75) < 1e-12  # tiền âm được tịnh tiến


def test_rolling_skips_missing_values():
    assert stats.rolling([1, None, 3, 5], 2) == [1, 1, 3, 4]


def test_forgiveness_counts_both_sides():
    events = [{"type": "project", "a": 0, "b": 1, "rel": 1, "mem_a": 2, "mem_b": 2,
               "move_a": 2, "move_b": 1, "slip_a": False, "slip_b": False}]
    counts = stats.turn_counts(events)
    assert counts["forgive"] == 2  # người rủ (đã rủ) và người nhận lời làm thật


def test_every_event_has_a_sentence_and_survives_encoding():
    match = Match(CFG, 3).run()
    seen = set()
    for record in match.history:
        for event in record.events:
            seen.add(event["type"])
            assert sentence(event).startswith(("#", "1 điểm", "Tin đồn"))
            assert report.decode_event(report.encode_event(event)) == event
    assert {"train", "help", "sabotage", "project", "refused", "busy", "gossip"} <= seen


def test_report_is_one_self_contained_file():
    match = Match(CFG, 42).run()
    html = report.render(report.build_data(match, preflight(CFG)))
    assert "__DATA__" not in html
    assert not re.search(r"""(src|href)\s*=\s*["']https?:""", html)
    payload = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    data = json.loads(payload.group(1))
    assert data["T"] == 60 and len(data["events"]) == 61
    assert all(c["ok"] for c in data["checks"])


def test_cli_writes_report(tmp_path):
    out = tmp_path / "bao_cao.html"
    assert report.main(["--seed", "7", "--people", "20", "--turns", "40", "-o", str(out)]) == 0
    assert out.stat().st_size > 10_000


def test_sweep_and_robustness_run():
    rows = sweep.sweep(CFG, "noise", [0.0, 0.1], [1, 2], workers=1)
    assert len(rows) == 4 and {r["value"] for r in rows} == {0.0, 0.1}
    out = sweep.robustness(CFG, [1, 2], workers=1)
    assert len(out["variants"]) == 8 and not out["skipped"]
    for row in out["conclusions"]:
        assert len(row["cells"]) == 8


def test_verdict_thresholds():
    assert sweep.verdict(0.9, 0.7) == "Đứng vững"
    assert sweep.verdict(0.9, 0.5) != "Đứng vững"
    assert sweep.verdict(0.1, 0.0) == "Không đúng"


def test_comparison_report(tmp_path):
    out = tmp_path / "so_sanh.html"
    args = ["--people", "20", "--turns", "40", "--set", "help_cost=1", "--compare", "help_cost=0", "-o", str(out)]
    assert report.main(args) == 0
    payload = re.search(r'id="data">(.*?)</script>', out.read_text(encoding="utf-8"), re.S)
    data = json.loads(payload.group(1))
    assert data["compare"]["mine"] == "Giúp tốn phí 1"
    assert [o["name"] for o in data["compare"]["others"]] == ["Giúp miễn phí"]
    assert len(data["compare"]["others"][0]["series"]["gini"]) == 40


def test_four_rule_sets_in_one_report(tmp_path):
    out = tmp_path / "bon_luat.html"
    args = ["--people", "20", "--turns", "40", "--set", "allow_rest=true", "--compare", "allow_rest=false",
            "--compare", "help_cost=1", "--compare", "help_cost=1,allow_rest=false", "-o", str(out)]
    assert report.main(args) == 0
    payload = re.search(r'id="data">(.*?)</script>', out.read_text(encoding="utf-8"), re.S)
    compare = json.loads(payload.group(1))["compare"]
    assert compare["mine"] == "Giúp miễn phí, có Nghỉ"
    assert [o["name"] for o in compare["others"]] == [
        "Giúp miễn phí, không Nghỉ", "Giúp tốn phí 1, có Nghỉ", "Giúp tốn phí 1, không Nghỉ"]
