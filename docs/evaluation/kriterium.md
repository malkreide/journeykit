# Kriterium für die Evaluation mit realem Material

**Status: Entwurf, noch nicht festgelegt.**

Werte in [eckigen Klammern] sind Vorschläge.

Festlegen heisst:
- die Werte prüfen;
- die Klammern entfernen;
- den Status auf «festgelegt am …» setzen;
- committen und pushen.

Das muss geschehen, bevor jemand ein Gold oder einen Lauf sieht, spätestens vor
dem ersten Lauf. Danach ändert sich das Kriterium nur mit Begründung im Bericht,
wie bei den Messläufen des Testsatzes.

Gemessen wird mit `scripts/eval_real.py bericht`, Ablauf in
[`README.md`](README.md).

## 1. Material und Gold

- Mindestens [2] Interviews mit zusammen mindestens [60] Minuten. Mindestens
  eines davon hat zwei Befragte oder lange Redebeiträge, denn dort trennte der
  Testsatz.
- **Messlatte je Fall mindestens [70 %].** Liegt sie darunter, ist das Gold zu
  unsicher. Die Abdeckung dieses Falls wird dann nur beschreibend berichtet,
  ohne Urteil über die Schablone.

## 2. Extraktion

Zwei Durchgänge mit je drei Läufen, gewertet gegen das Konsens-Gold.

- **Abdeckung:** Das Mittel je Durchgang liegt in beiden Durchgängen bei
  mindestens der Messlatte des Falls minus [10] Prozentpunkte.
  - Sonst: Was übersehen wurde (lokale Liste aus `compare`), nach Mustern
    ordnen.
  - Je Muster einen synthetischen Fall nachbauen, nicht kopieren.
  - Eine Änderung der Schablone braucht einen Messlauf nach den bestehenden
    Regeln.
- **Atome je Gesprächsminute:**
  - Liegt das Mittel aller Läufe ausserhalb von 1,5–2,5, wird die
    Grössenordnung in `evidenz.md` durch die realen Zahlen ersetzt.
  - Der synthetische Testsatz läuft dazu als Regressionsschutz: Abdeckung und
    Regelverstösse dürfen sich nicht verschlechtern.
- **Regelverstösse:** im Mittel höchstens [2] je Lauf und Fall.
- **Personendaten:** [0] Treffer. Jeder Treffer ist ein Befund, auch wenn er auf
  eine Lücke der Anonymisierung zurückgeht.
- **Ein Signal je Atom:** Hier gilt die Regel im README des Testsatzes, die
  seit 2026-10-14 feststeht.

## 3. Journey: manuell gegen Pipeline

- **Fristen nicht als Dauer:** [0] Phasen der Pipeline-Journey, deren
  `duration_days` nur mit `assumed` belegt ist.
- **Handelnde Dritte:** Jeder Schritt der manuellen Journey mit `performed_by`
  ist einem Schritt der Pipeline mit `performed_by` zugeordnet.
- **Breakdowns:** Höchstens [1] Breakdown der manuellen Journey ist
  «übersehen», und jeder übersehene wird einzeln begründet.
- **Erfunden:** [0] Pain Points und Breakdowns mit der Klasse «erfunden». Jeder
  Fall ist ein Befund für Skill oder Lints.
- **Übrige Arten** (Schritte, Chancen, Gedanken, Gefühle, Edge Cases,
  Recovery-Pfade): Sie werden nur beschrieben, ohne Schwelle. Die manuelle
  Journey ist keine vollständige Wahrheit, und «zusätzlich» kann ein Gewinn
  sein.
- **Kosten, Ursachen, Fristen der Persona** (`docs/konzept.md`, Abschnitt
  «Evaluation»): Der Bericht stellt die Zahlen beider Journeys nebeneinander,
  ohne Schwelle. Wo die Pipeline weniger hat, wird einzeln nachgesehen, ob
  ein Feld (Kosten, `caused_by`) oder nur das Muster (Fristen) fehlt.

## 4. Was der Bericht nicht entscheidet

- Schema und Lints ändern sich nicht direkt aufgrund des Berichts. Befunde
  gehen als nummerierte Hypothesen in `docs/konzept.md`, wie H1–H15, und werden
  einzeln entschieden.
- Ein verfehltes Kriterium heisst nicht, dass die Pipeline unbrauchbar ist. Es
  sagt, wo sie gemessen schlechter ist als zwei Menschen.
