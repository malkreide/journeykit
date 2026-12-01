"""Evaluation mit realem Material: lokale Werkzeuge rund um eval_extraction.py.

Das Material – Rohtranskripte, Ersetzungslisten, Gold der Codierenden, Läufe,
Journeys, Arbeitsblätter – bleibt unter ``/eval/`` (in ``.gitignore``) und auf
dem Rechner, auf dem die Evaluation freigegeben ist. Ins Repo kommt nur, was
``bericht`` erzeugt: Zahlen, keine Ausschnitte. Ablauf, Voraussetzungen und
Verzeichnisse: ``docs/evaluation/README.md``.

Ablauf::

    python scripts/eval_real.py anonymisieren eval/roh/int-1.txt eval/ersetzungen.tsv -o eval/faelle/int-1/input.md
    python scripts/eval_real.py gold eval/faelle/int-1/gold-a.csv eval/faelle/int-1/input.md
    python scripts/eval_real.py abgleich eval/faelle/int-1 -o eval/lokal/abgleich-int-1.md
    python scripts/eval_real.py fall eval/faelle/int-1
    python scripts/eval_extraction.py --cases eval/faelle prompts -o eval/bundles --bundle
    python scripts/eval_real.py journeys eval/journeys/manuell.json eval/journeys/pipeline.json -o eval/journeys/arbeitsblatt.csv
    python scripts/eval_real.py bericht eval -o docs/evaluation/<datum>-bericht.md

Entwicklerwerkzeug – Ausgaben nur deutsch, wie eval_extraction.py. Ausgaben auf
der Konsole nennen Zeilen, Fundstellen und Zahlen, nie Text aus dem Material.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import eval_extraction as ex  # noqa: E402

from journeykit.lint import _PII_PATTERNS, lint_journey  # noqa: E402
from journeykit.model import JourneyIndex  # noqa: E402
from journeykit.validate import validate_journey  # noqa: E402

SIGNALS = ("friction", "breakdown", "positive", "need", "workaround", "neutral")
KINDS = ("quote", "observation", "metric", "document_excerpt", "workshop_statement")
CLASSES = ("observed", "reported", "assumed")
EMOTIONS = ("none", "any", "not_explicit", "explicit_negative", "explicit_positive")
GOLD_COLUMNS = (
    "schluessel",
    "pflicht",
    "redebeitrag",
    "ausschnitt",
    "art",
    "klasse",
    "signal",
    "emotion",
    "wert",
    "einheit",
    "warum",
)
SHEET_COLUMNS = ("art", "journey", "id", "pfad", "text", "vorschlag", "zuordnung", "klasse")
SHEET_CLASSES = ("übereinstimmend", "übersehen", "erfunden", "zusätzlich")
QUOTE_WORDS = 5  # so viele Wörter am Stück aus dem Material gelten im Bericht als Zitat
TEXT_SUFFIXES = (".txt", ".md", ".csv", ".tsv", ".json", ".vtt", ".srt")
_TURN_SPEAKER = re.compile(r"^\[(\d{1,2}:\d\d(?::\d\d)?)\]\s*([^:\n]{1,20}):[ \t]*(.*)$", re.M)
_NO_END_FOLDED = re.compile(ex._NO_END.pattern, re.I)


def _fold(text: str) -> str:
    return ex._norm(text).casefold()


def _write(text: str, output: str | None) -> None:
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


# -- Anonymisieren ---------------------------------------------------------------


@dataclass
class Anonymized:
    text: str
    replaced: Counter = field(default_factory=Counter)  # Ersatz → Anzahl
    pii: list[tuple[int, str]] = field(default_factory=list)  # Zeile, Muster
    unparsed: list[int] = field(default_factory=list)  # Zeilen ausserhalb von Redebeiträgen


def read_replacements(path: Path) -> list[tuple[str, str]]:
    """Ersetzungsliste: je Zeile «Begriff<Tab>Ersatz», etwa «Ammann	[Name]». # leitet Kommentare ein."""
    pairs = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        term, _, repl = line.partition("\t")
        if not repl.strip():
            raise ValueError(f"{path.name}: Zeile ohne Tabulator oder Ersatz: {line[:20]}…")
        pairs.append((term.strip(), repl.strip()))
    return pairs


def anonymize(raw: str, replacements: list[tuple[str, str]]) -> Anonymized:
    """Begriffe einheitlich ersetzen – die längsten zuerst, ganze Wörter auch mit Genitiv-s,
    Gross-/Kleinschreibung egal –, danach Reste prüfen: Muster für Personendaten und Zeilen
    ausserhalb von Redebeiträgen."""
    res = Anonymized(raw)
    for term, repl in sorted(replacements, key=lambda p: -len(p[0])):
        rx = re.compile(rf"(?<!\w){re.escape(term)}s?(?!\w)", re.I)
        res.text, n = rx.subn(repl, res.text)
        res.replaced[repl] += n
    for no, line in enumerate(res.text.splitlines(), 1):
        for name, rx in _PII_PATTERNS:
            if rx.search(line):
                res.pii.append((no, name))
        if line.strip() and not line.startswith("#") and not ex._TURN.match(line):
            res.unparsed.append(no)
    return res


# -- Gold der Codierenden --------------------------------------------------------


def _split(value: str, sep: str = ",") -> list[str]:
    return [v.strip() for v in value.split(sep) if v.strip()]


def read_gold_sheet(path: Path) -> list[dict[str, Any]]:
    """Gold-Blatt (CSV mit «;», wie aus Excel) → Gold-Einträge im Format von expected.json."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    missing = [c for c in GOLD_COLUMNS if rows and c not in rows[0]]
    if missing:
        raise ValueError(f"{path.name}: Spalten fehlen: {', '.join(missing)}")
    out = []
    for no, row in enumerate(rows, 2):
        if None in row:
            raise ValueError(
                f"{path.name}, Zeile {no}: mehr Spalten als die Kopfzeile (Semikolon im Text?)"
            )
        if not any((v or "").strip() for v in row.values()):
            continue
        g: dict[str, Any] = {
            "key": row["schluessel"].strip(),
            "required": row["pflicht"].strip().casefold() in ("ja", "j", "x", "1"),
            # Alternativen mit « | », Teile einer Alternative, die alle vorkommen müssen, mit « + »
            "match": [
                parts[0] if len(parts) == 1 else parts
                for alt in _split(row["ausschnitt"], "|")
                if (parts := _split(alt, "+"))
            ],
            "locator": [x.strip("[] ") for x in _split(row["redebeitrag"])],
        }
        for col, key in (("art", "kind"), ("klasse", "class"), ("signal", "signal")):
            if row[col].strip():
                g[key] = _split(row[col])
        if row["emotion"].strip():
            g["emotion"] = row["emotion"].strip()
        if row["wert"].strip():
            g["value"] = float(row["wert"].replace("'", "").replace(",", "."))
        if row["einheit"].strip():
            g["unit"] = _split(row["einheit"], "|")
        if row["warum"].strip():
            g["why"] = row["warum"].strip()
        out.append(g)
    return out


def load_gold(path: Path) -> list[dict[str, Any]]:
    """Gold aus einem Gold-Blatt (CSV) oder als JSON; Einzelwerte werden zu Listen."""
    if path.suffix.casefold() == ".csv":
        return read_gold_sheet(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    gold = data["atoms"] if isinstance(data, dict) else data
    for g in gold:
        for key in ("kind", "class", "signal", "locator", "match"):
            if isinstance(g.get(key), str):
                g[key] = [g[key]]
    return gold


def _turns(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in ex._TURN.finditer(text)}


def _alternatives(g: dict[str, Any]) -> list[list[str]]:
    return [[a] if isinstance(a, str) else list(a) for a in g.get("match", [])]


def gold_problems(gold: list[dict[str, Any]], transcript: str) -> list[str]:
    """Was an einem Gold nicht stimmt – ohne Text aus dem Material, nur Schlüssel und Fundstellen."""
    turns = {ts: _fold(t) for ts, t in _turns(transcript).items()}
    whole = _fold(transcript)
    out = []
    for key, n in Counter(g.get("key", "") for g in gold).items():
        if not key:
            out.append("Eintrag ohne Schlüssel")
        elif n > 1:
            out.append(f"{key}: Schlüssel {n}-mal vergeben")
    for g in gold:
        key = g.get("key", "?")
        if not g.get("match"):
            out.append(f"{key}: kein Ausschnitt")
        for loc in g.get("locator", []):
            if loc not in turns:
                out.append(f"{key}: Redebeitrag [{loc}] gibt es im Transkript nicht")
        for alt in _alternatives(g):
            for part in alt:
                if _fold(part) not in whole:
                    out.append(f"{key}: Ausschnitt steht nicht wörtlich im Transkript")
                elif g.get("locator") and not any(
                    _fold(part) in turns.get(loc, "") for loc in g["locator"]
                ):
                    out.append(f"{key}: Ausschnitt steht in einem anderen Redebeitrag")
        for name, allowed in (("signal", SIGNALS), ("kind", KINDS), ("class", CLASSES)):
            bad = [v for v in g.get(name, []) if v not in allowed]
            if bad:
                out.append(f"{key}: unbekannter Wert für {name}: {', '.join(bad)}")
        if g.get("emotion", "none") not in EMOTIONS:
            out.append(f"{key}: unbekannte Emotionsregel {g['emotion']}")
    return out


# -- Abgleich zweier Codierender -------------------------------------------------


def _sentence_starts(text: str) -> list[int]:
    """Anfänge der Sätze in ``text`` (gleiche Regeln wie ``sentence_count``)."""
    masked = _NO_END_FOLDED.sub(lambda m: "x" * len(m.group(0)), text)
    return [0] + [m.end() for m in re.finditer(r"(?<=[.!?…])\s+", masked)]


def positions(g: dict[str, Any], turns: dict[str, str]) -> set[tuple[str, int]]:
    """(Redebeitrag, Satz), in denen die Ausschnitte eines Eintrags stehen."""
    out = set()
    candidates = [loc for loc in g.get("locator", []) if loc in turns] or list(turns)
    for alt in _alternatives(g):
        for part in alt:
            needle = _fold(part)
            for loc in candidates:
                hay = _fold(turns[loc])
                i = hay.find(needle)
                if i < 0:
                    continue
                starts = _sentence_starts(hay)
                first = max(n for n, s in enumerate(starts) if s <= i)
                last = max(n for n, s in enumerate(starts) if s < i + len(needle))
                out |= {(loc, n) for n in range(first, last + 1)}
    return out


def _match_pairs(left: list[set], right: list[set]) -> list[tuple[int, int]]:
    """Grösste Paarung: Einträge, deren Sätze sich überschneiden (erweiternde Pfade)."""
    owner: dict[int, int] = {}

    def place(i: int, seen: set[int]) -> bool:
        for j, pos in enumerate(right):
            if j in seen or not (left[i] & pos):
                continue
            seen.add(j)
            if j not in owner or place(owner[j], seen):
                owner[j] = i
                return True
        return False

    for i in range(len(left)):
        place(i, set())
    return sorted((i, j) for j, i in owner.items())


@dataclass
class Agreement:
    a_required: int
    b_required: int
    a_in_b: int  # Pflicht-Einträge von A, die B auch erfasst hat (Pflicht oder nicht)
    b_in_a: int
    signal_pairs: int  # gepaarte Pflicht-Einträge, bei denen beide ein Signal angeben
    signal_same: int  # davon mit gemeinsamem Signal
    only_a: list[dict[str, Any]] = field(default_factory=list)
    only_b: list[dict[str, Any]] = field(default_factory=list)
    signal_diff: list[tuple[dict[str, Any], dict[str, Any]]] = field(default_factory=list)

    @property
    def share_a(self) -> float:
        return self.a_in_b / self.a_required if self.a_required else 1.0

    @property
    def share_b(self) -> float:
        return self.b_in_a / self.b_required if self.b_required else 1.0

    @property
    def benchmark(self) -> float:
        """Messlatte: Mittel der beiden Richtungen – vergleichbar mit der Abdeckung einer Extraktion."""
        return (self.share_a + self.share_b) / 2


def agreement(a: list[dict[str, Any]], b: list[dict[str, Any]], transcript: str) -> Agreement:
    turns = _turns(transcript)
    pa = [positions(g, turns) for g in a]
    pb = [positions(g, turns) for g in b]
    ra = [i for i, g in enumerate(a) if g.get("required")]
    rb = [j for j, g in enumerate(b) if g.get("required")]
    a_to_b = _match_pairs([pa[i] for i in ra], pb)
    b_to_a = _match_pairs([pb[j] for j in rb], pa)
    res = Agreement(len(ra), len(rb), len(a_to_b), len(b_to_a), 0, 0)
    hit_a = {ra[i] for i, _ in a_to_b}
    hit_b = {rb[j] for j, _ in b_to_a}
    res.only_a = [a[i] for i in ra if i not in hit_a]
    res.only_b = [b[j] for j in rb if j not in hit_b]
    for i, j in a_to_b:
        ga, gb = a[ra[i]], b[j]
        if gb.get("required") and ga.get("signal") and gb.get("signal"):
            res.signal_pairs += 1
            if set(ga["signal"]) & set(gb["signal"]):
                res.signal_same += 1
            else:
                res.signal_diff.append((ga, gb))
    return res


def agreement_markdown(res: Agreement, title: str) -> str:
    """Liste für die Abgleichssitzung. Enthält Ausschnitte aus dem Material – bleibt lokal."""
    lines = [
        f"# {title}",
        "",
        "> Enthält Ausschnitte aus dem Material. Bleibt unter /eval/, nie ins Repo.",
        "",
        f"- Pflicht-Einträge A: {res.a_required}, davon von B erfasst: {res.a_in_b} ({res.share_a:.0%})",
        f"- Pflicht-Einträge B: {res.b_required}, davon von A erfasst: {res.b_in_a} ({res.share_b:.0%})",
        f"- Messlatte (Mittel): {res.benchmark:.0%}",
        f"- Signal gleich bei {res.signal_same} von {res.signal_pairs} Paaren mit Signal",
    ]

    def entry(g: dict[str, Any]) -> str:
        alt = _alternatives(g)[0] if g.get("match") else []
        locs = ", ".join(g.get("locator", []))
        return (
            f"- [{locs}] **{g.get('key')}**: «{' … '.join(alt)}» ({', '.join(g.get('signal', []))})"
        )

    for heading, items in (("Nur A", res.only_a), ("Nur B", res.only_b)):
        if items:
            lines += ["", f"## {heading} (Pflicht)", "", *map(entry, items)]
    if res.signal_diff:
        lines += ["", "## Anderes Signal", ""]
        for ga, gb in res.signal_diff:
            lines.append(f"{entry(ga)}  \n  B: {', '.join(gb['signal'])} ({gb.get('key')})")
    return "\n".join(lines) + "\n"


def _gold_file(case_dir: Path, stem: str) -> Path | None:
    for suffix in (".csv", ".json"):
        if (case_dir / f"{stem}{suffix}").exists():
            return case_dir / f"{stem}{suffix}"
    return None


# -- Fall für den Testsatz -------------------------------------------------------


def build_case(case_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """fall.json und Konsens-Gold (gold.csv oder gold.json) → case.json und expected.json.

    Wie bei den unabhängigen Fällen: ein Atom darf mehrere Gold-Einträge abdecken
    (``shared_atoms``), Arten ``quote`` und ``metric``, Fundstelle Pflicht, die ersten
    sechs Wörter jedes längeren Redebeitrags der interviewenden Person sind keine Evidenz.
    Personennamen gibt es nach der Anonymisierung nicht mehr; Muster prüft der Scorer.
    """
    cfg = json.loads((case_dir / "fall.json").read_text(encoding="utf-8"))
    text = (case_dir / "input.md").read_text(encoding="utf-8")
    gold_path = _gold_file(case_dir, "gold")
    if gold_path is None:
        raise FileNotFoundError(f"{case_dir.name}: kein Konsens-Gold (gold.csv oder gold.json)")
    gold = load_gold(gold_path)
    problems = gold_problems(gold, text)
    if problems:
        raise ValueError(f"{case_dir.name}: Gold mit Problemen:\n" + "\n".join(problems))
    interviewer = set(cfg.get("interviewer", []))
    forbidden = []
    for m in _TURN_SPEAKER.finditer(text):
        words = m.group(3).split()
        if m.group(2).strip() in interviewer and len(words) >= 8:
            forbidden.append(
                {
                    "text": " ".join(words[:6]),
                    "why": f"Redebeitrag der interviewenden Person ({m.group(1)})",
                }
            )
    case = {
        "title": cfg["title"],
        "kind": cfg.get("kind", "interview"),
        "class": cfg.get("class", "reported"),
        "source_id": cfg["source_id"],
        "prefix": cfg["prefix"],
        "input": "input.md",
        "phases": cfg["phases"],
        "persona": cfg["persona"],
        "known_atoms": cfg.get("known_atoms", []),
        "tests": "Reales Material (anonymisiert), Gold von zwei Codierenden im Konsens.",
        "rules": {
            "kinds": ["quote", "metric"],
            "locator_required": True,
            "pii_terms": [],
            "forbidden": forbidden,
        },
    }
    expected = {"shared_atoms": True, "atoms": gold}
    return case, expected


def minutes(text: str) -> float:
    """Gesprächsdauer in Minuten aus dem letzten Zeitstempel (mm:ss oder h:mm:ss)."""
    last = 0
    for m in ex._TURN.finditer(text):
        parts = [int(p) for p in m.group(1).split(":")]
        secs = (
            parts[0] * 3600 + parts[1] * 60 + parts[2]
            if len(parts) == 3
            else parts[0] * 60 + parts[1]
        )
        last = max(last, secs)
    return last / 60


# -- Journeys: manuell gegen Pipeline --------------------------------------------

ELEMENT_KINDS = (
    "step",
    "pain_point",
    "opportunity",
    "edge_case",
    "recovery",
    "thinking",
    "feeling",
)
# Reihenfolge in Tabellen; Breakdowns als eigene Art neben den übrigen Pain Points
TABLE_KINDS = (
    "step",
    "pain_point",
    "breakdown",
    "opportunity",
    "edge_case",
    "recovery",
    "thinking",
    "feeling",
)


def elements(journey: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """(Art, ID, Pfad, Text) je Aussage; Breakdowns als eigene Art neben den übrigen Pain Points."""
    idx = JourneyIndex.build(journey)
    out = []
    for claim in idx.claims():
        if claim.kind not in ELEMENT_KINDS:
            continue
        kind, ident = claim.kind, ""
        if kind == "step":
            ident = claim.step_id or ""
        elif kind == "pain_point":
            pp = _at(journey, claim.path)
            ident = pp.get("id", "")
            kind = "breakdown" if pp.get("type") == "breakdown" else "pain_point"
        elif kind == "opportunity":
            ident = _at(journey, claim.path).get("id", "")
        out.append((kind, ident, claim.path, claim.text))
    return out


def _at(obj: Any, path: str) -> Any:
    for name, index in re.findall(r"(\w+)(?:\[(\d+)\])?", path):
        obj = obj[name]
        if index:
            obj = obj[int(index)]
    return obj


@dataclass
class JourneyFacts:
    counts: Counter
    performed_by: int  # Schritte mit handelnden Dritten
    durations: int  # Phasen mit belegter Dauer
    durations_assumed_only: int  # davon nur mit Soll-Belegen (eine Frist als Dauer?)
    costs: int  # Kosten am Schritt (ADR-0007)
    causes: int  # Verbindungen von Ursache und Folge (ADR-0008)
    deadlines: int  # Pain Points mit einer Frist der Persona als Beleg (Tag «frist»)
    lint: Counter  # Befunde je Code


def journey_facts(journey: dict[str, Any]) -> JourneyFacts:
    errors = validate_journey(journey)
    if errors:
        raise ValueError(f"Journey nicht schema-valide ({len(errors)} Fehler) – zuerst validieren")
    idx = JourneyIndex.build(journey)
    durations = [p for p in journey.get("phases", []) if p.get("duration_days")]
    return JourneyFacts(
        counts=Counter(kind for kind, *_ in elements(journey)),
        performed_by=sum(1 for s in idx.steps.values() if s.get("performed_by")),
        durations=len(durations),
        durations_assumed_only=sum(
            1
            for p in durations
            if idx.classes_of(p["duration_days"].get("evidence_refs", [])) <= {"assumed"}
        ),
        costs=sum(1 for _ in idx.costs()),
        causes=sum(len(pp.get("caused_by", [])) for pp in idx.pain_points.values()),
        deadlines=sum(
            1
            for pp in idx.pain_points.values()
            if any(
                "frist" in idx.evidence.get(ref, {}).get("tags", [])
                for ref in pp.get("evidence_refs", [])
            )
        ),
        lint=Counter(f.code for f in lint_journey(journey)),
    )


def worksheet(manual: dict[str, Any], pipeline: dict[str, Any]) -> list[dict[str, str]]:
    """Arbeitsblatt: je Aussage beider Journeys eine Zeile, mit Vorschlag für die Zuordnung.

    Zuordnung und Klasse tragen Menschen ein: ``übereinstimmend`` (beide), ``übersehen``
    (nur manuell), ``erfunden`` (nur Pipeline, im Material nicht belegt), ``zusätzlich``
    (nur Pipeline, belegt – die manuelle Journey hat es nicht).
    """
    sides = {"manuell": elements(manual), "pipeline": elements(pipeline)}
    rows = []
    for side, other in (("manuell", "pipeline"), ("pipeline", "manuell")):
        for kind, ident, path, text in sides[side]:
            best, score = "", 0.0
            for okind, oid, opath, otext in sides[other]:
                if okind != kind:
                    continue
                r = difflib.SequenceMatcher(None, _fold(text), _fold(otext)).ratio()
                if r > score:
                    best, score = oid or opath, r
            rows.append(
                {
                    "art": kind,
                    "journey": side,
                    "id": ident,
                    "pfad": path,
                    "text": text,
                    "vorschlag": best if score >= 0.5 else "",
                    "zuordnung": "",
                    "klasse": "",
                }
            )
    return rows


def write_worksheet(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SHEET_COLUMNS, delimiter=";", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_worksheet(path: Path) -> tuple[Counter, list[int], list[dict[str, str]]]:
    """Ausgefülltes Arbeitsblatt → Anzahl je (Art, Journey, Klasse), Zeilen ohne gültige
    Klasse und die Zeilen selbst."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    counts: Counter = Counter()
    open_rows = []
    for no, row in enumerate(rows, 2):
        klasse = (row.get("klasse") or "").strip()
        allowed = (
            ("übereinstimmend", "übersehen")
            if row["journey"] == "manuell"
            else (
                "übereinstimmend",
                "erfunden",
                "zusätzlich",
            )
        )
        if klasse not in allowed:
            open_rows.append(no)
            continue
        counts[(row["art"], row["journey"], klasse)] += 1
    return counts, open_rows, rows


def performed_by_pairs(
    rows: list[dict[str, str]], manual: dict[str, Any], pipeline: dict[str, Any]
) -> tuple[int, int]:
    """Schritte der manuellen Journey mit ``performed_by`` und davon die, deren zugeordneter
    Schritt der Pipeline ebenfalls ``performed_by`` trägt."""
    msteps = JourneyIndex.build(manual).steps
    psteps = JourneyIndex.build(pipeline).steps
    pairs = {
        r["id"]: (r.get("zuordnung") or "").strip()
        for r in rows
        if r["journey"] == "manuell" and r["art"] == "step"
    }
    with_third = [sid for sid, s in msteps.items() if s.get("performed_by")]
    kept = sum(1 for sid in with_third if psteps.get(pairs.get(sid, ""), {}).get("performed_by"))
    return len(with_third), kept


def facts_markdown(manual: JourneyFacts, pipeline: JourneyFacts) -> str:
    lines = ["| | manuell | Pipeline |", "|---|---|---|"]
    for kind in TABLE_KINDS:
        lines.append(f"| {kind} | {manual.counts.get(kind, 0)} | {pipeline.counts.get(kind, 0)} |")
    lines += [
        f"| Schritte mit `performed_by` | {manual.performed_by} | {pipeline.performed_by} |",
        f"| Phasen mit `duration_days` | {manual.durations} | {pipeline.durations} |",
        f"| davon nur mit `assumed` belegt (Frist als Dauer?) | {manual.durations_assumed_only} "
        f"| {pipeline.durations_assumed_only} |",
        f"| Kosten am Schritt | {manual.costs} | {pipeline.costs} |",
        f"| Ursache und Folge (`caused_by`) | {manual.causes} | {pipeline.causes} |",
        f"| Pain Points mit Frist der Persona | {manual.deadlines} | {pipeline.deadlines} |",
    ]
    for code in sorted(set(manual.lint) | set(pipeline.lint)):
        lines.append(f"| Lint {code} | {manual.lint.get(code, 0)} | {pipeline.lint.get(code, 0)} |")
    return "\n".join(lines) + "\n"


# -- Bericht (nur Zahlen) --------------------------------------------------------


def _shingles(text: str, n: int = QUOTE_WORDS) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.casefold())
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _strings(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


def material_texts(eval_dir: Path) -> list[str]:
    """Das Material, gegen das der Bericht geprüft wird: Rohtexte, Transkripte, Gold,
    Läufe, Journeys und die Texte des Arbeitsblatts – nicht die Listen und Tabellen,
    die das Kit selbst schreibt (sie enthielten dieselben Beschriftungen wie der Bericht)."""
    out: list[str] = []

    def read(path: Path) -> None:
        if path.suffix == ".json":
            try:
                out.extend(_strings(json.loads(path.read_text(encoding="utf-8"))))
                return
            except json.JSONDecodeError:
                pass
        out.append(path.read_text(encoding="utf-8-sig", errors="replace"))

    for pattern in ("roh/**/*", "faelle/*/input.md", "faelle/*/gold*", "faelle/*/expected.json"):
        for path in sorted(eval_dir.glob(pattern)):
            # Textdateien; Audio oder Word-Dokumente im Rohmaterial deckt das Transkript ab
            if path.is_file() and path.suffix.casefold() in TEXT_SUFFIXES:
                read(path)
    for pattern in ("laeufe/*/*.json", "journeys/*.json"):
        for path in sorted(eval_dir.glob(pattern)):
            read(path)
    sheet = eval_dir / "journeys" / "arbeitsblatt.csv"
    if sheet.exists():
        with sheet.open(encoding="utf-8-sig", newline="") as fh:
            out.extend(row.get("text", "") for row in csv.DictReader(fh, delimiter=";"))
    return out


def quote_check(report: str, material: list[str], terms: list[str] = ()) -> list[str]:
    """Stellen im Bericht, die wie ein Zitat aus dem Material aussehen, Personendaten oder einen
    Begriff der Ersetzungsliste enthalten. Die Meldungen nennen nur Zeilen, nie den Fund."""
    seen: set[tuple[str, ...]] = set()
    for text in material:
        seen |= _shingles(text)
    names = [re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.I) for t in terms if t]
    out = []
    for no, line in enumerate(report.splitlines(), 1):
        if _shingles(line) & seen:
            out.append(f"Zeile {no}: {QUOTE_WORDS} oder mehr Wörter am Stück aus dem Material")
        for name, rx in _PII_PATTERNS:
            if rx.search(line):
                out.append(f"Zeile {no}: Muster für Personendaten ({name})")
        if any(rx.search(line) for rx in names):
            out.append(f"Zeile {no}: Begriff aus der Ersetzungsliste")
    return out


def replacement_terms(eval_dir: Path) -> list[str]:
    """Die ersetzten Begriffe aller Ersetzungslisten (*.tsv) im Evaluationsverzeichnis."""
    return [term for path in sorted(eval_dir.glob("*.tsv")) for term, _ in read_replacements(path)]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _span(values: list[float], fmt: str) -> str:
    if not values:
        return "–"
    lo, hi = min(values), max(values)
    mid = fmt.format(_mean(values))
    return mid if lo == hi else f"{mid} ({fmt.format(lo)}–{fmt.format(hi)})"


def report_markdown(eval_dir: Path, title: str) -> str:
    cases_dir = eval_dir / "faelle"
    cases = ex.load_cases(cases_dir) if cases_dir.exists() else []
    lines = [
        f"# {title}",
        "",
        "Erzeugt mit `scripts/eval_real.py bericht`. Nur Zahlen; das Material bleibt lokal.",
        "",
        "## Fälle",
        "",
        "| Fall | Minuten | Pflicht-Aussagen (Konsens) | Messlatte (zwei Codierende) | Signal gleich |",
        "|---|---|---|---|---|",
    ]
    for case in cases:
        req = sum(1 for g in case.expected["atoms"] if g.get("required"))
        a, b = _gold_file(case.path, "gold-a"), _gold_file(case.path, "gold-b")
        bench, sig = "–", "–"
        if a and b:
            res = agreement(load_gold(a), load_gold(b), case.input_text)
            bench = f"{res.benchmark:.0%} ({res.share_a:.0%} / {res.share_b:.0%})"
            sig = f"{res.signal_same}/{res.signal_pairs}"
        lines.append(f"| {case.id} | {minutes(case.input_text):.0f} | {req} | {bench} | {sig} |")

    runs_dir = eval_dir / "laeufe"
    runs = sorted(p for p in runs_dir.iterdir() if p.is_dir()) if runs_dir.exists() else []
    if runs and cases:
        groups: dict[str, list[Path]] = {}
        for run in runs:
            groups.setdefault(re.sub(r"-\d+$", "", run.name), []).append(run)
        lines += [
            "",
            "## Extraktion gegen das Konsens-Gold",
            "",
            "Mittel über die Läufe eines Durchgangs, in Klammern die Spanne.",
            "",
            "| Durchgang | Fall | Läufe | Abdeckung | Feldtreue | Regelverstösse | Atome | Atome je Minute "
            "| geteilte Pflicht-Einträge |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for group, members in groups.items():
            scored = [ex.score_run(run, cases) for run in members]
            for case in cases:
                rs = [r for results in scored for r in results if r.case == case.id]
                if not rs:
                    continue
                mins = minutes(case.input_text) or 1.0
                lines.append(
                    f"| {group} | {case.id} | {len(rs)} "
                    f"| {_span([r.recall for r in rs], '{:.0%}')} "
                    f"| {_span([r.field_accuracy for r in rs], '{:.0%}')} "
                    f"| {_span([float(len(r.violations)) for r in rs], '{:.1f}')} "
                    f"| {_span([float(r.n_atoms) for r in rs], '{:.1f}')} "
                    f"| {_span([r.n_atoms / mins for r in rs], '{:.2f}')} "
                    f"| {_span([float(r.shared_required or 0) for r in rs], '{:.1f}')} |"
                )

    found = [r for r in map(ex.signal_conflicts, cases) if r is not None]
    if found:
        short = sum(r.short for r in found)
        n = sum(len(r.conflicts) for r in found)
        if short < 30:
            verdict = "keine Entscheidung (weniger als 30 kurze Redebeiträge)"
        elif n / short <= 0.10:
            verdict = "Frage geschlossen: ein kurzer Redebeitrag bleibt ein Atom"
        else:
            verdict = "Kandidat für eine Schablonenänderung (eigenes Kriterium, Messlauf)"
        lines += [
            "",
            "## Ein Signal je Atom",
            "",
            "Regel im README des Testsatzes, Abschnitt «Ein Signal je Atom».",
            "",
            f"- Kurze Redebeiträge mit Pflicht-Einträgen: {short}",
            f"- davon mit unvereinbaren Signalen: {n} ({n / short if short else 0:.0%})",
            f"- Ergebnis nach der Regel: {verdict}",
        ]

    jdir = eval_dir / "journeys"
    journeys = {}
    if (jdir / "manuell.json").exists() and (jdir / "pipeline.json").exists():
        for side in ("manuell", "pipeline"):
            journeys[side] = json.loads((jdir / f"{side}.json").read_text(encoding="utf-8"))
        facts = facts_markdown(
            journey_facts(journeys["manuell"]), journey_facts(journeys["pipeline"])
        )
        lines += ["", "## Journey: manuell gegen Pipeline", "", facts.rstrip()]
    sheet = jdir / "arbeitsblatt.csv"
    if sheet.exists():
        counts, open_rows, rows = read_worksheet(sheet)
        kinds = sorted(
            {k for k, _, _ in counts},
            key=lambda k: (TABLE_KINDS.index(k) if k in TABLE_KINDS else 99, k),
        )
        lines += [
            "",
            "## Abweichungen (Arbeitsblatt)",
            "",
            "| Art | übereinstimmend | übersehen | erfunden | zusätzlich |",
            "|---|---|---|---|---|",
        ]
        for kind in kinds:
            pairs = counts.get((kind, "manuell", "übereinstimmend"), 0)
            lines.append(
                f"| {kind} | {pairs} | {counts.get((kind, 'manuell', 'übersehen'), 0)} "
                f"| {counts.get((kind, 'pipeline', 'erfunden'), 0)} "
                f"| {counts.get((kind, 'pipeline', 'zusätzlich'), 0)} |"
            )
        if journeys:
            total, kept = performed_by_pairs(rows, journeys["manuell"], journeys["pipeline"])
            lines += [
                "",
                f"Schritte der manuellen Journey mit `performed_by`: {total}, davon einem Schritt "
                f"der Pipeline mit `performed_by` zugeordnet: {kept}.",
            ]
        if open_rows:
            lines += ["", f"Noch ohne gültige Klasse: {len(open_rows)} Zeile(n)."]
    return "\n".join(lines) + "\n"


# -- Kommandozeile ---------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    # Eine Windows-Konsole mit cp1252 bricht sonst an einem Zeichen ausserhalb ihres Zeichensatzes ab
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("anonymisieren", help="Begriffe ersetzen, Reste und Format prüfen")
    s.add_argument("roh", type=Path)
    s.add_argument("ersetzungen", type=Path, help="Tabelle «Begriff<Tab>Ersatz», bleibt lokal")
    s.add_argument("-o", "--output", required=True)
    s = sub.add_parser("gold", help="Gold-Blatt (CSV) prüfen und als JSON schreiben")
    s.add_argument("blatt", type=Path)
    s.add_argument("transkript", type=Path)
    s.add_argument("-o", "--output")
    s = sub.add_parser("abgleich", help="Gold zweier Codierender vergleichen (gold-a, gold-b)")
    s.add_argument("fall", type=Path, help="Verzeichnis mit input.md, gold-a.* und gold-b.*")
    s.add_argument("-o", "--output", help="Liste für die Abgleichssitzung (bleibt lokal)")
    s = sub.add_parser("fall", help="case.json und expected.json aus fall.json und Konsens-Gold")
    s.add_argument("fall", type=Path)
    s = sub.add_parser("journeys", help="Manuelle und Pipeline-Journey vergleichen, Arbeitsblatt")
    s.add_argument("manuell", type=Path)
    s.add_argument("pipeline", type=Path)
    s.add_argument("-o", "--output", required=True, help="Arbeitsblatt (CSV, bleibt lokal)")
    s = sub.add_parser("bericht", help="Bericht mit Zahlen aus dem Evaluationsverzeichnis")
    s.add_argument("eval_dir", type=Path)
    s.add_argument("-o", "--output")
    s.add_argument("--title", default="Evaluation mit realem Material")
    args = p.parse_args(argv)

    if args.cmd == "anonymisieren":
        res = anonymize(
            args.roh.read_text(encoding="utf-8-sig"), read_replacements(args.ersetzungen)
        )
        _write(res.text, args.output)
        for repl, n in sorted(res.replaced.items()):
            print(f"{repl}: {n} ersetzt", file=sys.stderr)
        for no, name in res.pii:
            print(
                f"Zeile {no}: Muster für Personendaten ({name}) – von Hand prüfen", file=sys.stderr
            )
        if res.unparsed:
            print(
                f"{len(res.unparsed)} Zeilen ausserhalb von Redebeiträgen «[mm:ss] Sprecher: Text» "
                f"(erste: {', '.join(map(str, res.unparsed[:5]))})",
                file=sys.stderr,
            )
        print(
            "Zweite Person prüft die Ausgabe vollständig, bevor ein Modell sie sieht.",
            file=sys.stderr,
        )
        return 1 if res.pii else 0

    if args.cmd == "gold":
        gold = read_gold_sheet(args.blatt)
        problems = gold_problems(gold, args.transkript.read_text(encoding="utf-8"))
        for line in problems:
            print(line, file=sys.stderr)
        req = sum(1 for g in gold if g["required"])
        print(
            f"{len(gold)} Einträge, davon {req} Pflicht, {len(problems)} Probleme", file=sys.stderr
        )
        if args.output:
            _write(json.dumps({"atoms": gold}, ensure_ascii=False, indent=2) + "\n", args.output)
        return 1 if problems else 0

    if args.cmd == "abgleich":
        text = (args.fall / "input.md").read_text(encoding="utf-8")
        a, b = _gold_file(args.fall, "gold-a"), _gold_file(args.fall, "gold-b")
        if not (a and b):
            print("gold-a.* und gold-b.* fehlen", file=sys.stderr)
            return 1
        ga, gb = load_gold(a), load_gold(b)
        problems = gold_problems(ga, text) + gold_problems(gb, text)
        for line in problems:
            print(line, file=sys.stderr)
        res = agreement(ga, gb, text)
        print(
            f"Messlatte {res.benchmark:.0%} (A bei B {res.share_a:.0%}, B bei A {res.share_b:.0%}), "
            f"Signal gleich {res.signal_same}/{res.signal_pairs}",
            file=sys.stderr,
        )
        if args.output:
            _write(agreement_markdown(res, f"Abgleich {args.fall.name}"), args.output)
        return 1 if problems else 0

    if args.cmd == "fall":
        case, expected = build_case(args.fall)
        for name, data in (("case.json", case), ("expected.json", expected)):
            text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            (args.fall / name).write_text(text, encoding="utf-8")
        req = sum(1 for g in expected["atoms"] if g.get("required"))
        print(
            f"{args.fall.name}: {len(expected['atoms'])} Gold-Einträge, {req} Pflicht",
            file=sys.stderr,
        )
        return 0

    if args.cmd == "journeys":
        manual = json.loads(args.manuell.read_text(encoding="utf-8"))
        pipeline = json.loads(args.pipeline.read_text(encoding="utf-8"))
        sys.stdout.write(facts_markdown(journey_facts(manual), journey_facts(pipeline)))
        rows = worksheet(manual, pipeline)
        write_worksheet(rows, Path(args.output))
        print(f"Arbeitsblatt mit {len(rows)} Zeilen: {args.output}", file=sys.stderr)
        return 0

    report = report_markdown(args.eval_dir, args.title)
    problems = quote_check(report, material_texts(args.eval_dir), replacement_terms(args.eval_dir))
    if problems:
        for line in problems:
            print(line, file=sys.stderr)
        print("Bericht nicht geschrieben.", file=sys.stderr)
        return 1
    _write(report, args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
