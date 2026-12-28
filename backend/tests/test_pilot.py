"""The rules that keep week 0 of the pilot honest. The invoices and the people are invented."""
import csv
import random
from datetime import date, timedelta

import pytest

from app.services import exports
from evals import pilot
from evals.corpus import classic, make

LATER = (date.today() + timedelta(days=30)).isoformat()


def go(home, *words):
    pilot.main(list(words), home)


def rows(path):
    return list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines()))


def answers(home, docs):
    pilot.write(home / "answers.csv", pilot.ANSWERS, [{"file": n} | {k: d.truth().get(v) or "" for k, v in pilot.KEYS.items()} for n, d in docs.items()])


@pytest.fixture
def home(tmp_path):
    """Six invoices, answers filled in, nothing locked."""
    go(tmp_path, "start", "--permission", "invented", "--delete-by", LATER)
    docs = {f"{i}.pdf": make(random.Random(700 + i), "invoice", "USD") for i in range(6)}
    for n, d in docs.items():
        (tmp_path / "documents" / n).write_bytes(classic(d))
    answers(tmp_path, docs)
    return tmp_path


def timed(home, typing=100, stratify=50, typed=None):
    truth = {r["file"]: r for r in rows(home / "answers.csv")}
    out = [r | {"seconds": typing if r["way"] == "typing" else stratify} | {k: truth[r["file"]][k] for k in pilot.KEYS} for r in rows(home / "timing.csv")]
    for r in out:
        r.update(typed or {} if r["way"] == "typing" else {})
    pilot.write(home / "timing.csv", pilot.TIMING, out)


def test_permission_and_a_deletion_date_come_first(tmp_path):
    with pytest.raises(SystemExit, match="who allowed it"):
        go(tmp_path, "start")
    go(tmp_path, "start", "--permission", "x", "--delete-by", "2020-01-01")
    with pytest.raises(SystemExit, match="had to be deleted"):
        go(tmp_path, "freeze")


def test_the_software_cannot_read_before_the_answers_are_locked(home):
    with pytest.raises(SystemExit, match="not locked"):
        go(home, "read")


def test_piles_are_equal_and_each_person_does_each_invoice_one_way(home):
    go(home, "freeze")
    t = rows(home / "timing.csv")
    assert len(t) == 12 and {(r["file"], r["way"]) for r in t} == {(f"{i}.pdf", w) for i in range(6) for w in ("typing", "stratify")}
    assert len({(r["file"], r["person"]) for r in t}) == 12
    assert sorted(r["pile"] for r in t) == ["A"] * 6 + ["B"] * 6


def test_answers_and_invoices_cannot_change_afterwards(home):
    go(home, "freeze")
    path = home / "answers.csv"
    before = path.read_bytes()
    path.write_bytes(before + b"\n")
    with pytest.raises(SystemExit, match="changed after it was locked"):
        go(home, "read")
    path.write_bytes(before)
    (home / "documents" / "0.pdf").write_bytes(classic(make(random.Random(1), "invoice", "USD")))
    with pytest.raises(SystemExit, match="0.pdf"):
        go(home, "read")


@pytest.mark.parametrize(("column", "value", "why"), [
    ("date", "03/04/2027", "2027-01-31"), ("total", "1,234.50", "1234.50"), ("currency", "$", "three letters"), ("total", "", "needed"),
])
def test_an_unclear_answer_is_refused(home, column, value, why):
    r = rows(home / "answers.csv")
    r[0][column] = value
    pilot.write(home / "answers.csv", pilot.ANSWERS, r)
    with pytest.raises(SystemExit, match=why):
        go(home, "freeze")


def test_the_whole_week_with_a_few_invoices_gives_figures_but_no_verdict(home, capsys):
    go(home, "freeze")
    go(home, "read")
    go(home, "report")
    assert "not measured" in (home / "report.md").read_text()
    timed(home, typed={"total": "1.00"})
    go(home, "report", "--month", "300", "--hourly", "40", "--price", "59", "--monthly-cost", "80")
    text = (home / "report.md").read_text()
    assert "Verdict: not finished" in text and "30 of 30 key values right" in text
    assert "| Checking time against typing, middle invoice | 50% | go on |" in text
    assert "Stratify 0 in 6, typing 6 in 6" in text
    assert "4.2 hours a month" in text and "$0.267 an invoice" in text
    assert "0.pdf" not in text  # no document is named in what may be passed on


def test_values_approved_in_stratify_come_from_its_own_export(home):
    go(home, "freeze")
    go(home, "read")
    out = [{"file_name": r["file"], "status": "approved"} | {v: r[k] for k, v in pilot.EXPORT.items()} for r in rows(home / "answers.csv")]
    out[0]["total"] = "9.99"
    (home / "export.csv").write_bytes(exports.to_csv(exports.header([]), out))
    m = pilot.measure(home)
    assert m["checked"] == {"typing": 0, "stratify": 6} and m["left"]["stratify"] == 1


def test_slower_checking_stops_the_pilot(home):
    go(home, "freeze")
    go(home, "read")
    timed(home, typing=60, stratify=90)
    assert pilot.measure(home)["verdict"] == "stop"


def test_the_first_reading_is_kept_and_looking_at_errors_is_recorded(home, capsys):
    go(home, "freeze")
    go(home, "read")
    first = (home / "first_reading.json").read_bytes()
    go(home, "errors")
    go(home, "read")
    assert (home / "first_reading.json").read_bytes() == first
    assert '"looked_at_errors_before": true' in (home / "later_reading.json").read_text()
    go(home, "report")
    assert "no proof" in (home / "report.md").read_text()


def test_marks():
    assert [pilot.gate(v, 0.98, 0.95) for v in (0.98, 0.96, 0.9, None)] == ["go on", "repair", "stop", "not measured"]
    assert [pilot.gate(v, 0, 1, higher=False) for v in (0, 1, 2)] == ["go on", "repair", "stop"]
