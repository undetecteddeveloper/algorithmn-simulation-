import pytest

import report
import rules
from config import Config
from preflight import all_passed, preflight


def test_all_nine_checks_pass():
    results = preflight(Config())
    assert [r.number for r in results] == list(range(1, 10))
    assert all_passed(results), [r for r in results if not r.passed]


@pytest.mark.parametrize("changes", [{"role_zero_sum": False}, {"gamma": 0.5}, {"noise": 0.15},
                                     {"eps_start": 1.0, "eps_end": 1.0}, {"k_base": 1.0}])
def test_passes_for_sweep_variants(changes):
    assert all_passed(preflight(Config(**changes)))


def test_broken_rule_is_caught(monkeypatch):
    monkeypatch.setattr(rules, "apply_tradeoff", lambda *args: None)
    failed = {r.number for r in preflight(Config()) if not r.passed}
    assert 2 in failed


def test_broken_dilemma_is_caught():
    failed = {r.number for r in preflight(Config(k_base=2.5)) if not r.passed}
    assert failed == {5}


def test_report_refuses_to_start_when_preflight_fails(tmp_path, capsys):
    out = tmp_path / "x.html"
    assert report.main(["--set", "k_base=2.5", "-o", str(out)]) == 1
    assert not out.exists()
    assert "KHÔNG bắt đầu" in capsys.readouterr().err
