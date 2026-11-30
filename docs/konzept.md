# Konzept: Evidenz-zu-Journey-Pipeline

Stand 0.1.0. Begründet, warum JourneyKit so gebaut ist, wie es gebaut ist.
Die methodische Grundlage steht in `skill/user-journey/references/methodik.md`;
Architekturentscheide einzeln in `docs/adr/`.

## Ausgangslage

Journey Mapping ist etabliert und scheitert trotzdem regelmässig – nicht am
Konzept, sondern an der Praxis: Maps entstehen aus Innensicht, verengen auf den
Happy Path, werden nicht gepflegt und erreichen das Backlog nie. Die
Tool-Landschaft (Whiteboards, Spezialsoftware, Analytics-Plattformen)
adressiert die **Darstellung**, nicht die **Synthese**: Wie kommt man von
20 Interviewtranskripten, 300 Anfragen und einem Analytics-Export zu einer
Map, deren Aussagen man nachprüfen kann? Dieser Schritt dauert heute Tage und
wird abgekürzt – und genau dort kann ein Sprachmodell helfen, wenn es
methodisch eingehegt ist.

Für die öffentliche Verwaltung kommt dazu: Das Vokabular ist kommerziell
(Conversion, Churn, Checkout), die Kanäle sind analog (Brief, Telefon,
Schalter, Veranstaltung), die Nutzenden haben keine Wahl, und das Material
enthält Personendaten.

## Kernidee: Modell vor Darstellung

Das Primärartefakt ist nicht die Map, sondern ein **strukturiertes
Journey-Modell** (`journey.json`). Die Map ist eine von mehreren Sichten
darauf. Daraus folgt:

- Jede Aussage trägt Evidenz-Referenzen. Eine Map ohne Primärevidenz ist als Hypothese erkennbar, nicht als Befund getarnt.
- Methodische Qualität wird prüfbar: Lints statt Checkliste.
- Neue Evidenz erzeugt ein **Diff**, keine neue Map.
- Dieselben Daten werden zu Viewer, Story Map, Massnahmenliste, Audit-Report.
- Das Modell ist werkzeugneutral: Es kann in Notion, einer Datenbank, einem MCP-Server oder einfach in Git leben.

## Sechs Schichten

| Schicht | Inhalt | Umsetzung 0.1.0 |
|---|---|---|
| 1 Input | Interviews, Befragungen, Anfragen-/Ticketexporte, Analytics, Auswertungen der Geschäftskontrolle, Fotos von Workshop-Wänden, Prozessdokumente, bestehende Journeys | Quellenregister (`sources`) mit Art, Standard-Evidenzklasse, Stichprobe, Datenschutzstatus, Ablage |
| 2 Evidenz-Atome | Kleinste belegbare Einheit: Zitat, Beobachtung, Messwert, Dokumentstelle, mit Fundstelle, Klasse, Signal, Emotion (nur explizit), Widerspruch | `evidence[]` im Schema; Extraktionsregeln und Prompt-Schablone im Skill |
| 3 Journey-Modell | Persona, Szenario (Ist-Zustand oder Soll-Konzept, ADR-0006), Phasen (mit belegter Dauer in Kalendertagen), Schritte (inkl. handelnde Dritte, ADR-0005, und fällige Kosten, ADR-0007), Denken/Fühlen, Pain Points (Reibung/Breakdown, mit Ursache, ADR-0008), Edge Cases, Recovery, KPIs, Chancen, offene Fragen, Owner, Review | JSON Schema 2020-12 |
| 4 Synthese-Engine | Clustern, Kurve nur aus Evidenz, Widersprüche und Lücken ausweisen, Chancen und Scores vorschlagen | Claude-Skill (Modi Synthese / Workshop / Audit) + Lints als Rückkopplung |
| 5 Darstellung | Übersicht zur Belastbarkeit (Anteile belegter Aussagen, Lücken, stärkster Beleg je Pain Point – keine Rangliste, keine Bewertung der Textqualität), Journey mit Kurve und Dauer je Phase (ein Massstab, damit Wartezeit nicht gleich kurz aussieht wie ein Termin), Prozess/Fehlerpfade, Evidenz-Heatmap, Chancenmatrix, Prüfung; Drilldown bis zum O-Ton; Filter «nur Primärevidenz»; Persona-Überlagerung | Single-File-Viewer |
| 6 Betrieb | Owner, Review-Rhythmus, Status pro Pain Point und Chance, Versionen, Diff | Schema-Felder, Lints L030–L035, `journeykit diff` |

## Evidenzklassen als tragendes Prinzip

| Klasse | Was | Gewicht |
|---|---|---|
| `observed` | gemessen oder beobachtet (Analytics, Exporte, Beobachtung) | primär |
| `reported` | von Nutzenden berichtet (Interview, Befragung, Tagebuch, Beschwerde) | primär |
| `assumed` | interne Annahme (Prozessdokument, Workshop ohne Nutzende) | sekundär |

Die Klasse hängt an der **Quelle**, nicht an der Plausibilität der Aussage.
Drei Prozessdokumente machen keine Nutzerevidenz. Der Viewer macht das
sichtbar: gestrichelte Kurvenpunkte, Heatmap, Filter. Die Lints machen es
hörbar: Eine validierte Journey ohne Primärevidenz an den Erlebnis-Aussagen
ist ein Fehler, keine Warnung.

Dasselbe gilt für eine bestehende Journey Map im Audit: Sie ist eine Quelle
der Klasse `assumed`, auch wenn sie sich auf Interviews beruft. Jede
übertragene Stelle wird ein Atom mit Fundstelle auf der Vorlage – ein Zitat, das
die Vorlage Nutzenden zuschreibt, als `quote` aus zweiter Hand, das der
Audit-Bericht zählt; so bleibt
nachprüfbar, was auf der Vorlage stand, was das Audit erschlossen und was es
ergänzt hat (Skill, «Modus Audit»).

Nicht jede Vorlage, die sich «Journey» oder «Parcours» nennt, beschreibt den
Weg von heute. Ein Soll-Konzept stellt Lösungen vor und zeigt, wie der Weg
damit gelingen soll; übertragen sähe es aus wie eine Ist-Journey ohne Reibung.
`scenario.perspective: to_be` macht den Unterschied sichtbar: Der Viewer zeigt
«Soll-Konzept», L020 meldet fehlende Breakdowns nur als INFO, und das Urteil
kann nie «belastbar» sein – was sein soll, lässt sich nicht durch Nutzende
belegen. Die Begründung eines Soll-Konzepts liegt in einer Ist-Journey
(ADR-0006).

## Fallstricke → Anforderungen → Umsetzung

| Fallstrick | Anforderung | Umsetzung |
|---|---|---|
| Inside-Out Bias | Evidenzklasse und Quelle an jeder Aussage; Hypothesen als solche kennzeichnen | `evidence_refs`, `meta.status: hypothesis`, `persona.is_hypothesis`, L010–L012, Filter im Viewer |
| Happy Path Bias | Pflichtfelder für Edge Cases, Breakdowns, Recovery; aktives Nachfragen | `pain_points.type`, `workaround`, `edge_cases`, `recovery_paths.exists`, `scenario.perspective`, L020–L023, Prozess-Layer |
| Static Map Trap | Datenbestand mit Versionen, Owner, Status; neuer Input erzeugt Diff | `meta.owner`, `review_cycle_days`, `next_review`, `status` an Pain Points und Chancen, `changelog`, `journeykit diff`, L030–L035 |
| Empathie-Vakuum / Überkomplexität | Drilldown bis zum O-Ton; eine Persona, ein Szenario; Scope-Ausschlüsse | Drawer im Viewer, Schema erzwingt eine Persona, `scope_exclusions`, `trigger`, `end_state`, L040–L054 |
| Micro-Level Disconnect | Export als Story Map und Backlog; Diagnose Journey vs. Blueprint | `opportunities.stories`, `opportunities.step_ref`, `export --format storymap/actions`, `meta.diagnosis`, L060–L064, L070–L072 |

Zusätzlich für die Verwaltung: KPI-Übersetzungsschicht (`kpi.category:
public_value`, `commercial_equivalent`, L090–L092), Kanäle jenseits des Webs
(`channel`-Enum, inkl. amtlicher Publikation), Personendaten (`pii_status`, L080–L081).

## Was das Tool verspricht – und was nicht

- Es beschleunigt die **Synthese und Darstellung** (Phasen 2–6 nach NN/g) von etwa zwei Wochen auf etwa zwei Tage.
- Es beschleunigt die **Erhebung nicht**. Rund 20 der 74 Stunden bleiben. Null Interviews ergeben null Wert, und das Modell sagt es (L010, L011).
- Es verhindert nicht, dass billige Maps zu mehr Maps statt zu mehr Veränderung führen. Dagegen hilft nur die Betriebsschicht – Owner, Review, Status – und die wird am ehesten weggelassen. Deshalb sind diese Felder Lint-Gegenstand.
- Es ersetzt kein Review. Die Lints prüfen Struktur und Evidenzlage; ob ein Zitat gut gewählt oder eine Phase richtig geschnitten ist, prüft ein Mensch (`references/review-fragen.md`).

## Architekturvarianten

| Variante | Beschreibung | Status |
|---|---|---|
| **A: Skill + CLI + HTML** | Alles in der Claude-Sitzung und lokal; Journey lebt als Datei in Git | **0.1.0** |
| **B: Skill + MCP-Server** | Journey-Modell in einem Server (SQLite oder Notion); Versionen, Evidenz, Suche über Journeys hinweg; Skill steuert die Pipeline | geplant (ADR-0004) |
| **C: Web-App** | Backend mit Pipeline, Frontend als Editor für nicht-KI-affine Teams | nicht vor Evaluation |

A zuerst, weil es beweisen muss, dass die Synthese methodisch trägt, bevor
Infrastruktur entsteht. B passt zum bestehenden MCP-Portfolio und macht die
Journey zum lebenden Datenbestand. C erst, wenn die Zielgruppe wechselt.

## Datenschutz

Interviews mit Eltern, Kindern, Lehrpersonen sind Personendaten. Das Modell
zieht die Grenze an der Quelle: Ins JSON kommen anonymisierte Zitate und die
Ablage des Rohmaterials, nie das Material selbst. `pii_status: contains_pii`
blockiert das Teilen (L080). Wo das Modell läuft – Cloud oder lokal –
entscheidet die Organisation; die Pipeline funktioniert mit beidem, und eine
lokale Variante (vgl. KOMKI) ändert am Modell nichts.

## Evaluation (offen)

Wie weiss man, ob die Synthese gut ist? Vorschlag: eine bestehende, manuell
erstellte und reviewte Journey als Ground Truth nehmen, das zugehörige
Rohmaterial durch die Pipeline schicken, vergleichen – Schritte, Pain Points,
Breakdowns, Emotionen, Chancen. Abweichungen in drei Klassen: Pipeline hat
etwas übersehen, Pipeline hat etwas erfunden, Pipeline hat etwas gefunden,
das die manuelle Journey übersehen hat. Erst dieser Vergleich sagt, was
«methodisch rigoros» konkret heisst.

Ablauf, Voraussetzungen und Kriterium stehen in `docs/evaluation/`; die
Werkzeuge in `scripts/eval_real.py` laufen lokal, das Material bleibt unter
`/eval/`. Gemessen wird auf zwei Ebenen: die Extraktion gegen ein Gold zweier
Codierender, deren Übereinstimmung die Messlatte ist, und die Journey der
Pipeline gegen die manuelle in einem Arbeitsblatt mit den drei Klassen oben.

### Übertragbarkeit: was dem Modell in anderen Bereichen gefehlt hat

Bevor die Synthese an echtem Material gemessen wird, prüfen synthetische
Beispiele aus anderen Bereichen das **Modell**: Welche Aussagen lassen sich
nicht ablegen, welche Regel sieht etwas nicht oder stört? Rohmaterial und
Journey stammen dabei aus derselben Hand. Die Beispiele sagen deshalb nichts
über die Qualität der Synthese, nur über die Tragfähigkeit von Schema, Lints
und Skill. Die Hypothesen werden je Beispiel vor dem Material festgehalten und
fortlaufend nummeriert: H1–H7 Baubewilligung, H8–H15 Musikschule.
Begründungen und Belege stehen in den Beispiel-READMEs.

| Befund | Beispiel | Was fehlte oder störte | Stand |
|---|---|---|---|
| Dritte handeln für die Persona | Baubewilligung H1 | kein Feld, wer handelt | umgesetzt: `step.performed_by`, L073 (ADR-0005) |
| Wartephasen ohne Kontaktpunkt | Baubewilligung H2 | `phase.duration` nur Freitext; zwei Tage so breit wie vier Monate | umgesetzt: `phase.duration_days`, L003 (#13) |
| Amtliche Publikation als Kanal | Baubewilligung H7 | nur `other` | umgesetzt: Kanal `publication` (#7) |
| Statistik aus der Geschäftskontrolle | Baubewilligung | Quellenart fehlte; L011 hätte eine `observed`-Quelle als «ohne Nutzerquelle» gewarnt | umgesetzt: `case_records` (#8) |
| Persona-Vergleich ohne gemeinsame Phasen | Baubewilligung H3 | Viewer liess Phasen still weg | umgesetzt (#9) |
| Rechtsmittel statt Breakdown | Baubewilligung H4 | Unterscheidung nur im Urteil der Modellierenden | umgesetzt: Review-Frage, Skill (#14) |
| Kosten und Gebühren | Baubewilligung H5, Musikschule H8 | kein Feld; wiederkehrende, ermässigte und an Dritte bezahlte Beträge stehen in Freitext-Einheiten nebeneinander, «Was kostet das?» bleibt unbeantwortet | umgesetzt: `step.costs[]`, L004, L103; «vorher bekannt» als Kennzahl statt Feld (ADR-0007, #15) |
| Vermeidbare Kontakte und Ursachenketten | Musikschule H9 | Ursache liegt oft Phasen früher, bei einer anderen Stelle oder Back-Stage; die Kette steht nur im Text, `backstage_notes` ohne Belege | umgesetzt: `pain_point.caused_by`, L001, L005, L065 (ADR-0008, #49) |
| Fristen der Persona | Musikschule H10 | Annahme- und Abmeldefrist tragen Breakdowns, existieren aber nur als Dokumentstelle | Muster im Skill und Review-Frage umgesetzt; Feld erst mit einem weiteren Beispiel |
| Variante mit eingeschobener Phase (Warteliste für 47 %) | Musikschule H11 | Regel «pro Variante eine Datei» hätte 13 von 15 Schritten kopiert; Viewer zeigt die Dauer, als warteten alle | Regel in `diagnose.md` präzisiert: eingeschobene Phase bleibt in der Datei |
| Begünstigte Person ≠ Persona (Kind und Eltern) | Musikschule H12 | `emotion_hint` kennt kein «wessen»; Gefühle des Kindes nur aus zweiter Hand | Regel im Skill und Review-Frage umgesetzt; kein Feld |
| Genutzter ≠ vorgeschriebener Kanal | Musikschule H13 | Formvorschrift (Abmeldung schriftlich) nur im Atom; privater Messenger nicht von einem Behördenchat unterscheidbar | Muster im Skill und Review-Frage umgesetzt; Feld erst mit einem zweiten Beispiel |
| Gegenüber ausserhalb der Verwaltung | Baubewilligung, Musikschule H14 | Beschreibung von `counterpart` («Verwaltungsseite») zu eng; bei 12 von 15 Übergängen verliert `is_transition` an Trennschärfe | Beschreibung von `counterpart` angepasst; Zeile «Breakdowns an Übergängen» im Audit, mit dem Anteil der Übergänge an allen Schritten als Vergleich |
| Öffentliche Erlasse als Quelle | Musikschule | nur `internal_document`, im Viewer «Internes Dokument» | umgesetzt: Quellenart `regulation` («Erlass»), keine Nutzerquelle |

Was die Beispiele über die Lints sagen: Alle drei erreichen 0 Fehler und
0 Warnungen ohne angepasste Schwellen. Die Regeln sind bereichsneutral, und
die Struktur trägt. Die Lücken der Übertragbarkeit sind dagegen semantisch:
Beträge, Ursachenketten, Fristen und Formvorschriften. Ein Lint sieht sie
erst, wenn das Schema sie ausdrückt. Gestört hat keine Regel. Zwei Richtwerte
passen aber schlecht: Der Richtwert von 40–80 Atomen je Journey wird bei
Material mit vielen strukturierten Quellen weit überschritten (85 und 140
Atome), ohne dass das Material überladen wäre. Und L023 verlangt zu Recht jede
Übergangsmarkierung; wo fast jeder Schritt ein Übergang ist, verliert die
Markierung aber ihre Aussagekraft. Die Zeile «Breakdowns an Übergängen» im
Audit-Bericht nennt deshalb den Anteil der Übergänge an allen Schritten mit.
Er liegt in allen drei Beispielen bei 75–80 %. In der Musikschule (12 von 15)
lägen vier zufällig verteilte Breakdowns mit rund 40 % Wahrscheinlichkeit alle
an einem Übergang; «4 von 4» belegt deshalb wenig. Im Kindergarteneintritt
liegen nur 2 von 4 Breakdowns an einem Übergang. Ob Übergänge tatsächlich mehr
Breakdowns tragen, kann erst die Evaluation an echtem Material zeigen.

Für die Evaluation gegen echtes Material (unten, Roadmap 2) heisst das: neben
`performed_by` und belegten Dauern gezielt prüfen, ob die Pipeline Kosten mit
ihrer Periode, Ursachenketten und Fristen der Persona erkennt – Kosten und
Ursachen als Feld (ADR-0007, ADR-0008), Fristen bisher nur als Muster.

## Roadmap

1. ~~GitHub-Repo, CI grün, Secret Scanning (0.1.x)~~ – erledigt am 2026-10-07
2. Evaluation gegen eine reale Ground-Truth-Journey (0.2); ihr Review ist die erste Runde mit Rückmeldedateien (ADR-0009, Stufe 1). Kit bereit (`docs/evaluation/`, `scripts/eval_real.py`); offen: Freigaben, Material, Kriterium festlegen
3. ~~Testsatz für die Extraktion: Input → erwartete Atome (0.2)~~ – `skill/user-journey/evals/extraction/`, acht synthetische Fälle, je drei Läufe mit alter und aktueller Schablone: trennt über Feldtreue (96 % gegen 100 %) und Regeln, nicht über die Abdeckung; die aktuelle Schablone schöpft ihn aus. Drei unabhängig geschriebene Fälle (Material und Gold von getrennten Subagenten ohne Schablone): Abdeckung 98–100 % für beide Schablonen, aber die aktuelle fasst lange Redebeiträge gröber und übersieht dort einzelne Aussagen. Eine Körnungsregel «nicht pro Redebeitrag» behob das, teilte aber auch kurze Redebeiträge und wurde verworfen; die engere Fassung (nur Interviews, kurze Redebeiträge bleiben ein Atom) erfüllt das vorab festgelegte Kriterium, auch in einem Bestätigungslauf, und steht in `evidenz.md`. Der Richtwert für die Zahl der Atome je Interview ist durch eine gemessene Grössenordnung ersetzt; an realem Material zu prüfen. Ob ein kurzer Redebeitrag mit Problem und Ausweg zwei Atome wird (ein Atom trägt nur ein Signal), entscheidet eine vorab festgelegte Regel am realen Material; bis dahin prüft die Synthese solche Atome auf beides. Ausbau mit Material aus der Evaluation offen
4. ~~Zweites Beispiel aus einem anderen Verwaltungsbereich (0.2)~~ – `examples/baubewilligung/`; Befunde zur Übertragbarkeit (Handelnde Dritte, Kanal «Publikation», Quellenart für Geschäftskontrolle, Dauer von Wartephasen u. a.) im Beispiel-README, grösstenteils umgesetzt; drittes Beispiel `examples/musikschule/` (H8–H15): Kostenfeld umgesetzt (ADR-0007, #15), Ursachenketten umgesetzt (ADR-0008), Fristen der Persona als Muster; Übersicht im Abschnitt «Evaluation»
5. Viewer: Rückmeldungen zur Journey (Kommentarfunktion) – ADR-0009 angenommen (2026-10-28), Stufe 1 mit der Evaluation (Punkt 2): Rückmeldedatei statt Versand, Triage mit `journeykit review`, Rückmeldungen als Hinweis, nicht als Beleg; ~~visueller Versionsvergleich~~ – umgesetzt: `journeykit render … --compare ALT` bettet die frühere Fassung samt Diff aus `diff.py` ein, Tab «Vergleich» mit den Zahlen der Übersicht vorher → nachher, Belegen je Phase, beiden Gefühlskurven und den Modelländerungen; ~~Export der Heatmap~~ – umgesetzt: SVG und CSV aus dem Modell (`journeykit export --format heatmap-svg|heatmap-csv`), im Evidenz-Layer zum Speichern; ~~französische UI, Lint-Meldungen, Exporte, Diff und CLI~~ – umgesetzt (`--lang fr` je Befehl, `JOURNEYKIT_LANG`)
6. Variante B: MCP-Server für Journeys als Datenbestand (0.4)
