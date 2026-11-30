"""Kit für die Evaluation mit realem Material (scripts/eval_real.py).

Geprüft wird nur mit synthetischem Material aus dem Testsatz und den Beispielen:
Anonymisieren, Gold-Blatt, Abgleich zweier Codierender, Fall bauen, Vergleich
zweier Journeys und der Bericht mit seiner Zitat-Sperre.
"""

from __future__ import annotations

import copy
import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("eval_real", ROOT / "scripts" / "eval_real.py")
er = importlib.util.module_from_spec(_spec)
sys.modules["eval_real"] = er
_spec.loader.exec_module(er)

CASES = ROOT / "skill" / "user-journey" / "evals" / "extraction" / "cases"
VORLAGEN = ROOT / "docs" / "evaluation" / "vorlagen"
HORT = CASES / "interview-hort"


def _hort_gold() -> list[dict]:
    return json.loads((HORT / "expected.json").read_text(encoding="utf-8"))["atoms"]


def _hort_text() -> str:
    return (HORT / "input.md").read_text(encoding="utf-8")


def test_anonymize_replaces_terms_and_reports_what_is_left():
    raw = (
        "Interview vom Montag\n"
        "[00:10] I: Frau Brunner, Sie wohnen beim Lindenhof?\n"
        "[00:20] H1: Ja. Brunners Nachbarin hat die Nummer 044 123 45 67.\n"
    )
    res = er.anonymize(raw, [("Brunner", "[Name]"), ("Lindenhof", "[Schulhaus]")])
    assert "Brunner" not in res.text and "Lindenhof" not in res.text
    assert "[Name]s" not in res.text  # Genitiv-s gehört zum Namen
    assert res.replaced == {"[Name]": 2, "[Schulhaus]": 1}
    assert res.pii == [(3, "phone")]
    assert res.unparsed == [1]


def test_replacement_list_template_parses():
    pairs = er.read_replacements(VORLAGEN / "ersetzungen.tsv")
    assert ("Brunner", "[Name]") in pairs


def test_gold_sheet_template_parses_and_fits_its_transcript():
    gold = er.read_gold_sheet(VORLAGEN / "gold-blatt.csv")
    assert [g["required"] for g in gold] == [True, True, False]
    assert gold[0]["match"] == [["konnte sie nicht hochladen", "zu gross"], "ausgedruckt"]
    assert gold[1]["value"] == 23.0 and gold[1]["unit"] == ["Franken pro Betreuungstag", "CHF"]
    assert er.gold_problems(gold, _hort_text()) == []


def test_gold_problems_name_keys_and_locators_but_no_material():
    gold = er.read_gold_sheet(VORLAGEN / "gold-blatt.csv")
    gold[0]["locator"] = ["99:99"]
    gold[1]["match"] = ["dieser Satz steht nirgends"]
    gold[1]["signal"] = ["frustration"]
    gold[2]["key"] = gold[0]["key"]
    problems = er.gold_problems(gold, _hort_text())
    assert "upload-gescheitert: Redebeitrag [99:99] gibt es im Transkript nicht" in problems
    assert "elternbeitrag-pro-tag: Ausschnitt steht nicht wörtlich im Transkript" in problems
    assert "elternbeitrag-pro-tag: unbekannter Wert für signal: frustration" in problems
    assert "upload-gescheitert: Schlüssel 2-mal vergeben" in problems
    assert not any("nirgends" in p for p in problems)


def test_gold_sheet_rejects_a_semicolon_in_text(tmp_path):
    sheet = tmp_path / "gold-a.csv"
    text = (VORLAGEN / "gold-blatt.csv").read_text(encoding="utf-8-sig")
    sheet.write_text(text.replace("Nebensache", "Neben; sache"), encoding="utf-8")
    with pytest.raises(ValueError, match="Zeile 4"):
        er.read_gold_sheet(sheet)


def test_agreement_counts_both_directions_and_signals():
    a = _hort_gold()
    req = [g for g in a if g.get("required")]
    # Einträge, deren Redebeitrag kein anderer Pflicht-Eintrag teilt: Fehlen sie, fehlen sie wirklich
    alone = [
        g
        for g in req
        if g.get("signal") and sum(h["locator"][0] == g["locator"][0] for h in req) == 1
    ]
    drop, optional, other_signal = alone[0]["key"], alone[1]["key"], alone[2]["key"]
    b = [copy.deepcopy(g) for g in a if g["key"] != drop]
    for g in b:
        if g["key"] == optional:
            g["required"] = False
        if g["key"] == other_signal:
            g["signal"] = ["need"] if "need" not in g["signal"] else ["neutral"]
    res = er.agreement(a, b, _hort_text())
    assert (res.a_required, res.a_in_b) == (len(req), len(req) - 1)
    assert (res.b_required, res.b_in_a) == (len(req) - 2, len(req) - 2)
    assert [g["key"] for g in res.only_a] == [drop]
    assert [ga["key"] for ga, _ in res.signal_diff] == [other_signal]
    assert res.benchmark == pytest.approx(((len(req) - 1) / len(req) + 1) / 2)
    listing = er.agreement_markdown(res, "Abgleich")
    assert "Bleibt unter /eval/" in listing and f"**{drop}**" in listing


def _case_dir(root: Path) -> Path:
    case = root / "faelle" / "int-1"
    case.mkdir(parents=True)
    shutil.copy(HORT / "input.md", case / "input.md")
    shutil.copy(VORLAGEN / "fall.json", case / "fall.json")
    shutil.copy(VORLAGEN / "gold-blatt.csv", case / "gold.csv")
    return case


def test_case_is_built_and_bundles_hold_nothing_from_the_gold(tmp_path):
    case = _case_dir(tmp_path)
    assert er.main(["fall", str(case)]) == 0
    built = json.loads((case / "case.json").read_text(encoding="utf-8"))
    expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
    assert expected["shared_atoms"] is True and len(expected["atoms"]) == 3
    assert built["rules"]["forbidden"], "Redebeiträge der interviewenden Person fehlen"
    assert all("(" in f["why"] for f in built["rules"]["forbidden"])
    cases = er.ex.load_cases(tmp_path / "faelle")
    bundle = er.ex.render_bundle(cases[0])
    for g in expected["atoms"]:
        assert g["key"] not in bundle and g["why"] not in bundle


def test_case_is_not_built_from_a_faulty_gold(tmp_path):
    case = _case_dir(tmp_path)
    sheet = case / "gold.csv"
    sheet.write_text(
        sheet.read_text(encoding="utf-8-sig").replace("03:40", "99:99"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match=r"\[99:99\]"):
        er.build_case(case)


def _journeys() -> tuple[dict, dict]:
    manual = json.loads(
        (ROOT / "examples" / "baubewilligung" / "journey.json").read_text(encoding="utf-8")
    )
    pipeline = copy.deepcopy(manual)
    third = [s for p in pipeline["phases"] for s in p["steps"] if s.get("performed_by")]
    del third[0]["performed_by"]
    assumed = next(a["id"] for a in pipeline["evidence"] if a["class"] == "assumed")
    phase = next(p for p in pipeline["phases"] if p.get("duration_days"))
    phase["duration_days"]["evidence_refs"] = [assumed]
    return manual, pipeline


def test_journey_facts_show_third_parties_and_deadlines_taken_as_duration():
    manual, pipeline = _journeys()
    m, p = er.journey_facts(manual), er.journey_facts(pipeline)
    assert m.performed_by >= 1 and p.performed_by == m.performed_by - 1
    assert m.durations_assumed_only == 0 and p.durations_assumed_only == 1
    assert m.counts == p.counts
    table = er.facts_markdown(m, p)
    assert "| davon nur mit `assumed` belegt (Frist als Dauer?) | 0 | 1 |" in table


def test_worksheet_suggests_matches_and_report_reads_it(tmp_path):
    manual, pipeline = _journeys()
    rows = er.worksheet(manual, pipeline)
    assert len(rows) == len(er.elements(manual)) + len(er.elements(pipeline))
    steps = [r for r in rows if r["art"] == "step" and r["journey"] == "manuell"]
    assert all(r["vorschlag"] == r["id"] for r in steps)
    for r in rows:
        r["zuordnung"] = r["vorschlag"]
        r["klasse"] = "übereinstimmend"
    rows[0]["klasse"] = "erfunden"  # auf der manuellen Seite nicht zulässig
    sheet = tmp_path / "arbeitsblatt.csv"
    er.write_worksheet(rows, sheet)
    counts, open_rows, read = er.read_worksheet(sheet)
    assert open_rows == [2]
    assert counts[("step", "pipeline", "übereinstimmend")] == len(steps)
    total, kept = er.performed_by_pairs(read, manual, pipeline)
    assert kept == total - 1


def _eval_dir(root: Path) -> Path:
    case = root / "faelle" / "int-1"
    case.mkdir(parents=True)
    for name in ("input.md", "case.json", "expected.json"):
        shutil.copy(HORT / name, case / name)
    shutil.copy(HORT / "expected.json", case / "gold-a.json")
    shutil.copy(HORT / "expected.json", case / "gold-b.json")
    for run in ("a-1", "a-2"):
        (root / "laeufe" / run).mkdir(parents=True)
        shutil.copy(HORT / "reference.json", root / "laeufe" / run / "int-1.json")
    jdir = root / "journeys"
    jdir.mkdir()
    manual, pipeline = _journeys()
    (jdir / "manuell.json").write_text(json.dumps(manual, ensure_ascii=False), encoding="utf-8")
    (jdir / "pipeline.json").write_text(json.dumps(pipeline, ensure_ascii=False), encoding="utf-8")
    rows = er.worksheet(manual, pipeline)
    for r in rows:
        r["zuordnung"], r["klasse"] = r["vorschlag"], "übereinstimmend"
    er.write_worksheet(rows, jdir / "arbeitsblatt.csv")
    return root


def test_report_holds_numbers_only(tmp_path):
    root = _eval_dir(tmp_path / "eval")
    report = er.report_markdown(root, "Evaluation")
    assert "| int-1 | 13 | 16 | 100% (100% / 100%) | 14/14 |" in report
    assert "| a | int-1 | 2 | 100% | 100% | 0.0 | 18.0 | 1.34 | 0.0 |" in report
    assert "keine Entscheidung (weniger als 30 kurze Redebeiträge)" in report
    assert "| davon nur mit `assumed` belegt (Frist als Dauer?) | 0 | 1 |" in report
    assert "davon einem Schritt der Pipeline mit `performed_by` zugeordnet" in report
    assert er.quote_check(report, er.material_texts(root)) == []
    out = tmp_path / "bericht.md"
    assert er.main(["bericht", str(root), "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == report.replace(
        "# Evaluation\n", "# Evaluation mit realem Material\n", 1
    )


def test_quote_guard_stops_quotes_and_personal_data(tmp_path, capsys):
    root = _eval_dir(tmp_path / "eval")
    material = er.material_texts(root)
    quote = "Der Anmeldeschluss war Ende März."  # fünf Wörter aus interview-hort [02:05]
    leaks = er.quote_check(f"# Bericht\n\nWie jemand sagte: {quote}\n", material)
    assert leaks == ["Zeile 3: 5 oder mehr Wörter am Stück aus dem Material"]
    assert er.quote_check("Rückfragen an test@example.org\n", material) == [
        "Zeile 1: Muster für Personendaten (email)"
    ]
    out = tmp_path / "bericht.md"
    assert er.main(["bericht", str(root), "-o", str(out), "--title", quote]) == 1
    assert not out.exists()
    assert "Bericht nicht geschrieben" in capsys.readouterr().err
    # Ein einzelner Name ist kein Zitat, steht aber in der Ersetzungsliste
    shutil.copy(VORLAGEN / "ersetzungen.tsv", root / "ersetzungen.tsv")
    assert er.main(["bericht", str(root), "-o", str(out), "--title", "Evaluation Lindenhof"]) == 1
    err = capsys.readouterr().err
    assert "Zeile 1: Begriff aus der Ersetzungsliste" in err and "Lindenhof" not in err
    assert er.main(["bericht", str(root), "-o", str(out)]) == 0


def test_material_excludes_the_kits_own_tables(tmp_path):
    root = _eval_dir(tmp_path / "eval")
    (root / "lokal").mkdir()
    (root / "lokal" / "journeys.md").write_text(
        er.report_markdown(root, "Evaluation"), encoding="utf-8"
    )
    report = er.report_markdown(root, "Evaluation")
    assert er.quote_check(report, er.material_texts(root)) == []


def test_minutes_from_last_timestamp():
    assert er.minutes("[00:10] I: a\n[44:30] U: b\n") == pytest.approx(44.5)
    assert er.minutes("[1:02:00] I: a\n") == pytest.approx(62)


def test_sheet_columns_match_writer(tmp_path):
    manual, pipeline = _journeys()
    sheet = tmp_path / "a.csv"
    er.write_worksheet(er.worksheet(manual, pipeline)[:1], sheet)
    with sheet.open(encoding="utf-8-sig", newline="") as fh:
        assert tuple(next(csv.reader(fh, delimiter=";"))) == er.SHEET_COLUMNS


def test_journey_facts_count_costs_causes_and_deadlines():
    journey = json.loads(
        (ROOT / "examples" / "musikschule" / "journey.json").read_text(encoding="utf-8")
    )
    facts = er.journey_facts(journey)
    idx = er.JourneyIndex.build(journey)
    assert facts.costs == sum(len(s.get("costs", [])) for s in idx.steps.values()) > 0
    assert facts.causes == sum(len(p.get("caused_by", [])) for p in idx.pain_points.values()) > 0
    assert facts.deadlines > 0
