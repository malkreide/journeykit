# Evaluation mit realem Material

Bisher stammen Material, Gold und Extraktion des Testsatzes aus derselben Hand,
nämlich vom selben Modell. Was diesem Modell entgeht, entgeht allen dreien
(`skill/user-journey/evals/extraction/README.md`, «Grenzen»). Die Evaluation
misst deshalb an realem Material. Sie beantwortet die offenen Punkte 1 und 3 in
`CLAUDE.md`:

- **Extraktion:** Was findet die Prompt-Schablone in echten Interviews? Gemessen
  wird gegen ein Gold, das **zwei Menschen** unabhängig festlegen und dann
  abgleichen. Wie weit die beiden übereinstimmen, ist die Messlatte.
- **Journey:** Die Pipeline (Skill, gleiche Quellen) erstellt eine Journey. Sie
  wird mit einer manuell erstellten, reviewten Journey verglichen. Jede
  Abweichung fällt in eine von drei Klassen: übersehen, erfunden oder zusätzlich
  gefunden. Dazu kommt die Frage, ob die Pipeline handelnde Dritte und belegte
  Dauern erkennt und Fristen nicht als Dauer übernimmt.

**Ins Repo kommen nur** dieses Verzeichnis, das Kriterium
([`kriterium.md`](kriterium.md)) und die Berichte, die
`scripts/eval_real.py bericht` erzeugt. Diese Berichte enthalten nur Zahlen und
keine Ausschnitte. Alles andere bleibt lokal unter `/eval/`, das in
`.gitignore` steht.

## Voraussetzungen – vor dem ersten Interview

- [ ] **Einwilligung:** Die Befragten haben einer Auswertung mit einem KI-Modell
  zu Evaluationszwecken zugestimmt. Deckt die bestehende Einwilligung das nicht
  ab, braucht es neue Interviews mit passender Einwilligung.
- [ ] **Datenschutz:** Zweck, Speicherort, Zugriff und Löschfrist sind mit der
  zuständigen Stelle geklärt.
- [ ] **Modell und Umgebung:** Freigegeben ist, mit welchem Modell und in welcher
  Umgebung anonymisierte Transkripte verarbeitet werden dürfen. Rohmaterial
  sieht kein Modell. Eine Cloud-Sitzung von Claude Code zählt nur dazu, wenn sie
  ausdrücklich freigegeben ist. Das Kit läuft lokal und braucht nur Python und
  `jsonschema`.
- [ ] **Rollen:**
  - zwei Codierende, die unabhängig voneinander arbeiten, etwa jemand aus der
    UX-Forschung und eine Fachperson;
  - eine zweite Person, die die Anonymisierung prüft;
  - zwei Personen für das Arbeitsblatt der Journeys.
- [ ] **Löschung:** Ein Termin steht fest, bis zu dem `/eval/` gelöscht wird.
- [ ] **Kriterium festgelegt:** [`kriterium.md`](kriterium.md) ist auf
  «festgelegt» gesetzt und gepusht, bevor jemand Gold oder Läufe sieht.

## Verzeichnis (lokal)

```text
eval/
├── roh/                         Rohtranskripte – nur für die Anonymisierung
├── ersetzungen.tsv              Begriff<Tab>Ersatz, enthält echte Namen
├── faelle/<fall>/
│   ├── input.md                 anonymisiertes Transkript
│   ├── fall.json                Angaben für die Prompt-Schablone
│   ├── gold-a.csv, gold-b.csv   Gold-Blatt je codierende Person
│   ├── gold.csv                 Konsens nach dem Abgleich
│   └── case.json, expected.json erzeugt von «fall»
├── bundles/                     was ein Lauf sehen darf
├── laeufe/<durchgang>-<n>/      Antworten des Modells, je Fall <fall>.json
├── journeys/
│   ├── manuell.json             reviewte, manuell erstellte Journey
│   ├── pipeline.json            Journey aus dem Skill
│   └── arbeitsblatt.csv
└── lokal/                       Listen mit Ausschnitten, etwa für den Abgleich
```

Die Fall-IDs neutral wählen (`int-1`, `fg-1`), ohne Namen von Personen oder
Schulen: Sie stehen im Bericht. Vorlagen liegen in [`vorlagen/`](vorlagen/).

## Ablauf

1. **Anonymisieren.** Erst danach sieht ein Modell den Text.

   ```bash
   python scripts/eval_real.py anonymisieren eval/roh/int-1.txt eval/ersetzungen.tsv -o eval/faelle/int-1/input.md
   ```

   - Ersetzt werden alle Begriffe der Liste: ganze Wörter, auch mit Genitiv-s,
     unabhängig von Gross- und Kleinschreibung, die längsten zuerst.
   - Danach meldet der Befehl Reste mit Zeilennummer: E-Mail-Adressen,
     Telefonnummern, AHV-Nummern. In diesem Fall endet er mit Code 1.
   - Er meldet auch Zeilen, die nicht dem Format `[mm:ss] Sprecher: Text`
     entsprechen. Der Scorer braucht dieses Format.
   - Was die Muster nicht erkennen, findet nur ein Mensch: Namen, die nicht in
     der Liste stehen, Strassen, seltene Berufe, Einzelfälle. Deshalb liest
     eine zweite Person die ganze Ausgabe.
2. **Gold festlegen.** Beide Codierenden arbeiten getrennt und sehen das Gold
   der anderen Person nicht.
   - Grundlage ist das Atom-Modell in
     [`gold-anleitung.md`](../../skill/user-journey/evals/extraction/unabhaengig/gold-anleitung.md).
   - Erfasst wird im Gold-Blatt, Spalten unten. Vorlage:
     [`vorlagen/gold-blatt.csv`](vorlagen/gold-blatt.csv), mit Excel bearbeitbar.
   - Prüfen, bevor das Blatt abgegeben wird:

   ```bash
   python scripts/eval_real.py gold eval/faelle/int-1/gold-a.csv eval/faelle/int-1/input.md
   ```

3. **Abgleichen.** Der Befehl berechnet die Messlatte und schreibt eine Liste für
   die Abgleichssitzung. Die Liste enthält Ausschnitte aus dem Material und
   bleibt lokal. Den Konsens tragen die beiden in `gold.csv` ein.

   ```bash
   python scripts/eval_real.py abgleich eval/faelle/int-1 -o eval/lokal/abgleich-int-1.md
   ```

4. **Kriterium festlegen** ([`kriterium.md`](kriterium.md)), committen und
   pushen – spätestens jetzt, vor dem ersten Lauf.
5. **Fall bauen.** Aus `fall.json` (Vorlage
   [`vorlagen/fall.json`](vorlagen/fall.json)) und `gold.csv` entstehen
   `case.json` und `expected.json`:
   - wie bei den unabhängigen Fällen mit `shared_atoms`;
   - Arten `quote` und `metric`, Fundstelle Pflicht;
   - die ersten sechs Wörter jedes längeren Redebeitrags der interviewenden
     Person gelten als «keine Evidenz».

   ```bash
   python scripts/eval_real.py fall eval/faelle/int-1
   ```

6. **Läufe.** Ein Bundle enthält `evidenz.md` und den gefüllten Prompt, aber
   nichts aus dem Gold.

   ```bash
   python scripts/eval_extraction.py --cases eval/faelle prompts -o eval/bundles --bundle
   ```

   - Je Fall ein frischer Lauf des freigegebenen Modells, der nur das Bundle
     sieht.
   - Zwei Durchgänge mit je drei Läufen. Zwei Durchgänge streuen stärker als die
     Läufe eines Durchgangs (Testsatz, «Bestätigungslauf»).
   - Antworten speichern unter `eval/laeufe/<durchgang>-<n>/<fall>.json`.
   - Zwischenstand:
     `python scripts/eval_extraction.py --cases eval/faelle compare eval/laeufe/* -o eval/lokal/vergleich.md`.
7. **Journeys vergleichen.**
   - Die Pipeline-Journey entsteht mit dem Skill aus denselben anonymisierten
     Quellen, in der freigegebenen Umgebung, ohne Blick auf die manuelle
     Journey.

   ```bash
   python scripts/eval_real.py journeys eval/journeys/manuell.json eval/journeys/pipeline.json -o eval/journeys/arbeitsblatt.csv
   ```

   - Der Befehl zeigt die Zahlen beider Journeys nebeneinander: Arten,
     `performed_by`, belegte Dauern, Dauern nur mit `assumed` (eine Frist als
     Dauer?), Kosten, Ursachenketten, Pain Points mit einer Frist der Persona
     und Lint-Befunde.
   - Er schreibt ein Arbeitsblatt mit einer Zeile je Aussage. Die Spalte
     `vorschlag` nennt die ähnlichste Aussage der anderen Journey; sie ist nur
     ein Vorschlag.
   - Zwei Personen tragen `zuordnung` (ID oder Pfad der Entsprechung) und
     `klasse` ein:
     - `übereinstimmend` – in beiden Journeys;
     - `übersehen` – nur manuell;
     - `erfunden` – nur in der Pipeline und im Material nicht belegt;
     - `zusätzlich` – nur in der Pipeline, aber belegt.
8. **Bericht.**

   ```bash
   python scripts/eval_real.py bericht eval -o docs/evaluation/<datum>-bericht.md
   ```

   - Der Bericht fasst alles in Zahlen zusammen.
   - Vor dem Schreiben prüft eine Zitat-Sperre jede Zeile. Der Bericht wird nicht
     geschrieben, wenn fünf oder mehr Wörter am Stück auch im Material stehen,
     ein Muster für Personendaten passt oder ein Begriff aus einer
     Ersetzungsliste (`eval/*.tsv`) vorkommt.
   - Die Sperre findet keine Umschreibungen. Den Bericht vor dem Commit deshalb
     trotzdem lesen.
   - Deutung und Folgerungen kommen als eigener Text dazu, ohne Zitate und ohne
     Einzelfälle.
9. **Review-Runde.** Die manuelle Journey geht ins Review. Dafür wird vorher
   Stufe 1 von ADR-0009 umgesetzt: die Rückmeldedatei und `journeykit review`
   (`docs/adr/0009-rueckmeldungen-zur-journey.md`).
10. **Löschen.** `/eval/` am festgelegten Termin löschen, auch die Bundles und
    Läufe, denn sie enthalten Zitate.

## Gold-Blatt

CSV mit Semikolon, eine Zeile je Aussage. Gleiche Felder wie im Gold des
Testsatzes; `gold` schreibt daraus JSON.

| Spalte | Inhalt |
|---|---|
| `schluessel` | kurzer, eindeutiger Name der Aussage, ohne Personennamen (`upload-gescheitert`) |
| `pflicht` | `ja`, wenn eine sorgfältige Auswertung die Aussage finden muss, sonst `nein` |
| `redebeitrag` | Zeitstempel des Redebeitrags (`03:40`), mehrere mit Komma |
| `ausschnitt` | 3–7 Wörter **wörtlich** aus dem anonymisierten Transkript. Alternativen mit ` \| `, Teile, die alle vorkommen müssen, mit ` + ` |
| `art` | `quote` oder `metric`; bei Ermessen mehrere mit Komma |
| `klasse` | meist `reported` |
| `signal` | `friction`, `breakdown`, `positive`, `need`, `workaround`, `neutral`; vertretbare Werte mit Komma |
| `emotion` | leer, `none`, `any`, `not_explicit`, `explicit_negative` oder `explicit_positive` |
| `wert`, `einheit` | bei `metric`: Zahl und Einheit, gleichwertige Schreibweisen der Einheit mit ` \| ` |
| `warum` | ein Satz zur Begründung, ohne Namen; kein Semikolon |

## Was die Zahlen bedeuten

- **Messlatte:** Anteil der Pflicht-Aussagen einer Person, die die andere auch
  erfasst hat, ob als Pflicht oder nicht. Gemittelt wird über beide Richtungen.
  - Zwei Einträge meinen dieselbe Aussage, wenn ihre Ausschnitte im selben Satz
    desselben Redebeitrags stehen.
  - Das ist grosszügiger als der wörtliche Abgleich der Abdeckung, vor allem
    bei langen Sätzen.
  - Mehr Übereinstimmung, als zwei Menschen untereinander erreichen, lässt sich
    von der Extraktion nicht verlangen.
- **Abdeckung:** Anteil der Pflicht-Aussagen im Konsens-Gold, die eine
  Extraktion trifft. Gemessen wird mit demselben Scorer wie im Testsatz, mit
  `shared_atoms`.
- **Atome je Minute:** Atome geteilt durch die Gesprächsdauer. Als Dauer gilt
  der letzte Zeitstempel. Zu vergleichen mit der Grössenordnung in `evidenz.md`
  (1,5–2,5).
- **Ein Signal je Atom:** Hier gilt die Regel im README des Testsatzes, im
  Abschnitt «Ein Signal je Atom». Der Bericht wendet sie an.
- **Journey:** Die Zahlen aus dem Arbeitsblatt sind Urteile der beiden Personen,
  die es ausfüllen. Die manuelle Journey ist keine vollständige Wahrheit:
  «zusätzlich» kann ein Gewinn sein.
