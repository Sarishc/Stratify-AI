"""Scoring against answers kept outside the repository. The invoices, companies and answers here are invented."""
import json
import random

from evals import external
from evals.corpus import classic, make


def test_real_answers_are_read_from_the_ignored_folder_only(tmp_path, monkeypatch):
    monkeypatch.setattr(external, "ROOT", tmp_path / "corpora")
    assert list(external.broadcast()) == []  # a fresh clone has no answers, and that is no error
    (tmp_path / "corpora" / "vrdu").mkdir(parents=True)
    (tmp_path / "answers").mkdir()
    answers = {}
    for i, split in enumerate(("dev", "heldout", "heldout")):
        d = make(random.Random(800 + i), "invoice", "USD")
        (tmp_path / "corpora" / "vrdu" / f"invented-{i}.pdf").write_bytes(classic(d))
        t = d.truth()
        answers[f"invented-{i}.pdf"] = {"split": split, "truth": {k: t[k] for k in ("vendor_name", "invoice_number", "issue_date", "total")}}
    answers["invented-2.pdf"]["truth"]["total"] = "1.00"  # a wrong reading must show up as one
    (tmp_path / "answers" / "broadcast.json").write_text(json.dumps(answers))
    assert [c.name for c in external.choose("broadcast", "dev")] == ["invented"] and external.choose("broadcast", "heldout") == []
    result = external.report([external.one(c) for c in external.choose("broadcast", "opened")])
    assert result["documents"] == 2 and result["critical_field_accuracy"] == 0.875
    assert result["documents_with_every_critical_field_right"] == 0.5
