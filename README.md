# Deutsche Gesetze

Alle Bundesgesetze und -verordnungen aus [gesetze-im-internet.de](https://www.gesetze-im-internet.de) als Git-Repository: Original-XML, lesbares Markdown und ein Changelog, der täglich mitschreibt, was sich geändert hat.

**Status: Proof of Concept.** Erstimport am 28.11.2026 mit 6.151 Gesetzen und Verordnungen (124.249 Einzelnormen).

## Aufbau

```
gesetze/<kürzel>/
    <doknr>.xml          Original-XML des Portals (unverändert)
    README.md            daraus erzeugtes Markdown, auf GitHub direkt lesbar
    *.jpg, *.gif, *.pdf  Anlagen des Gesetzes (Formeln, Tabellen, Formulare)
data/index.json          Metadaten aller Gesetze (Titel, Abkürzung, Stand, letzte Änderung)
CHANGELOG.md             was sich wann im Spiegel geändert hat
LETZTE-AENDERUNGEN.md    die 300 zuletzt geänderten Gesetze laut Stand-Angabe
index.html               Landingpage (Entwurf)
scripts/update.py        Download, Rendering, Index, Changelog
.github/workflows/       täglicher Update-Lauf
```

Das Kürzel ist der Pfadname des Portals, z. B. [`gesetze/gg`](gesetze/gg/), [`gesetze/bgb`](gesetze/bgb/), [`gesetze/stgb`](gesetze/stgb/). Sehr große Gesetze (BGB, SGB) zeigt GitHub nicht mehr gerendert an; dort hilft die Rohansicht oder ein lokaler Checkout.

## Versionierung

Das Portal veröffentlicht immer nur die aktuell gültige, konsolidierte Fassung. Die Historie entsteht hier:

- Ein GitHub-Actions-Lauf lädt täglich alle Gesetze neu und committet die Unterschiede.
- Jeder Lauf mit Änderungen schreibt einen Eintrag in [`CHANGELOG.md`](CHANGELOG.md): neue, geänderte und entfernte Gesetze samt Stand-Angabe („zuletzt geändert durch Art. 6 G v. 23.7.2026 I Nr. 226“).
- Die Markdown-Fassung hat einen Absatz pro Zeile, dadurch zeigt `git diff` Änderungen absatzgenau.

```sh
git log --oneline -- gesetze/bgb/                  # wann wurde das BGB geändert?
git log -p --word-diff -- gesetze/bgb/README.md    # was genau?
git diff 'main@{2026-12-01}' main -- gesetze/estg/README.md
```

### Was vor dem Erstimport geändert wurde

Aus den Daten selbst lässt sich nur die jeweils **letzte** Änderung ablesen (Feld `letzte_aenderung` in `data/index.json`, Übersicht in [`LETZTE-AENDERUNGEN.md`](LETZTE-AENDERUNGEN.md)). Für eine echte Rückwärts-Historie kommen in Frage:

| Quelle | Inhalt | Eignung |
| --- | --- | --- |
| [QuantLaw/gesetze-im-internet](https://github.com/QuantLaw/gesetze-im-internet) | tägliches Archiv desselben Portals, aktiv gepflegt | Snapshots ließen sich als datierte Commits nachspielen |
| [bundestag/gesetze](https://github.com/bundestag/gesetze) | Markdown-Fassung mit Git-Historie, letzter Stand November 2022 | ältere Zeiträume, anderes Format |
| [recht.bund.de](https://www.recht.bund.de) | Bundesgesetzblatt, amtliche Verkündung | liefert die Änderungsgesetze, keine konsolidierten Fassungen |

Noch offen: Backfill aus einem dieser Archive, und ob Daten und Changelog/Website in zwei Repositories getrennt werden.

## Aktualisieren

```sh
python3 -I scripts/update.py              # laden, rendern, Index und Changelog schreiben
python3 -I scripts/update.py --offline    # nur rendern und Index neu erzeugen
python3 -I scripts/update.py --offline --render-all
```

Benötigt nur Python 3 ohne weitere Pakete.

## Nicht enthalten

- Landesrecht und EU-Recht
- frühere Fassungen vor dem Erstimport
- aufgehobene Gesetze, die das Portal nicht mehr führt

## Rechtliches

Gesetze und Verordnungen sind amtliche Werke und nach § 5 UrhG gemeinfrei. Dies ist kein amtliches Angebot; maßgeblich ist allein die Verkündung im Bundesgesetzblatt. Keine Gewähr für Vollständigkeit und Richtigkeit, insbesondere nicht für die Markdown-Umwandlung.
