"""The H10 proof must fail closed: floors, untested modules and missed faults."""
import copy
import json

import pytest

from release import coverage_proof as cp

POLICY = {
    "floors": {"statements": 90, "branches": 80}, "minimum_statements": 100,
    "scopes": ["kernels", "release"],
    "mutants": [{"id": "sign", "file": "kernels/k.py", "find": "a + b", "replace": "a - b", "tests": ["tests/t.py"]}],
}


def entry(covered=95, statements=100, branches=9, total=10):
    return {"summary": {"covered_lines": covered, "num_statements": statements,
                        "covered_branches": branches, "num_branches": total}}


def report(**files):
    names = {"kernel": "kernels/k.py", "release": "release\\r.py", "other": "tools/x.py"}
    return {"meta": {"branch_coverage": True}, "files": {names[k]: v for k, v in files.items()}}


def test_floor_reports_denominators_and_ignores_other_folders():
    result = cp.check_floor(report(kernel=entry(), release=entry(), other=entry(0)), POLICY)
    assert result["total"]["num_statements"] == 200
    assert result["total"]["statements_percent"] == 95.0
    assert result["scopes"]["release"]["branches_percent"] == 90.0


@pytest.mark.parametrize("bad, message", [
    (report(kernel=entry(89), release=entry(89)), "statements 89.0% is below"),
    (report(kernel=entry(branches=7), release=entry(branches=7)), "branches 70.0% is below"),
    (report(kernel=entry()), "no measured statements in: release"),
    (report(kernel=entry(0), release=entry()), "modules no test touches: kernels/k.py"),
    (report(kernel=entry(20, 20), release=entry(20, 20)), "only 40 statements measured"),
    ({"meta": {}, "files": {}}, "without branches"),
])
def test_floor_fails_closed(bad, message):
    with pytest.raises(cp.ProofError, match=message.replace("(", r"\(")):
        cp.check_floor(bad, POLICY)


@pytest.fixture
def source(tmp_path):
    (tmp_path / "kernels").mkdir()
    (tmp_path / "kernels" / "k.py").write_text("def f(a, b):\n    return a + b\n", encoding="utf-8")
    return tmp_path


def fake_runner(*codes):
    left = list(codes)
    return lambda root, tests: left.pop(0)


def test_caught_fault_is_recorded_and_checkout_is_untouched(source):
    rows = cp.run_mutants(POLICY, source, fake_runner(0, 1))
    assert rows == [{"id": "sign", "file": "kernels/k.py", "tests": ["tests/t.py"], "pytest_exit": 1, "caught": True}]
    assert "a + b" in (source / "kernels" / "k.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("codes, message", [
    ((1,), "unmodified copy does not pass"),
    ((0, 0), "did not catch: sign"),
    ((0, 2), "did not catch: sign"),  # a collection error is not a caught fault
])
def test_missed_or_ambiguous_faults_fail(source, codes, message):
    with pytest.raises(cp.ProofError, match=message):
        cp.run_mutants(POLICY, source, fake_runner(*codes))


def test_moved_line_fails_instead_of_skipping(source):
    policy = copy.deepcopy(POLICY)
    policy["mutants"][0]["find"] = "absent"
    with pytest.raises(cp.ProofError, match="no longer unique"):
        cp.run_mutants(policy, source, fake_runner(0))


def test_repository_policy_is_valid_and_every_fault_still_applies():
    policy = cp.load_policy()
    assert policy["floors"] == {"statements": 90, "branches": 80}
    for mutant in policy["mutants"]:
        text = (cp.ROOT / mutant["file"]).read_text(encoding="utf-8")
        assert text.count(mutant["find"]) == 1, mutant["id"]
        assert mutant["find"] != mutant["replace"]
        assert all((cp.ROOT / test).is_file() for test in mutant["tests"])


@pytest.mark.parametrize("change", [
    {"floors": {"statements": 0, "branches": 80}},
    {"scopes": []},
    {"mutants": POLICY["mutants"] * 2},
])
def test_weakened_policy_is_refused(tmp_path, change):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({**POLICY, **change}), encoding="utf-8")
    with pytest.raises(cp.ProofError):
        cp.load_policy(path)


def test_command_line_writes_a_receipt_either_way(tmp_path, monkeypatch, capsys):
    good, out = tmp_path / "c.json", tmp_path / "deep" / "receipt.json"
    good.write_text(json.dumps(report(kernel=entry(), release=entry())), encoding="utf-8")
    monkeypatch.setattr(cp, "load_policy", lambda: POLICY)
    monkeypatch.setattr(cp, "run_mutants", lambda policy: [{"id": "sign", "caught": True}])
    args = ["--coverage-json", str(good), "--source-sha", "a" * 40, "--out", str(out)]
    assert cp.main(args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == "PASS"
    assert "1 of 1 faults caught" in capsys.readouterr().out
    good.write_text(json.dumps(report(kernel=entry(10), release=entry(10))), encoding="utf-8")
    assert cp.main(args) == 1
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["status"] == "FAIL" and "below" in receipt["first_red"]
