# Release von WeLock Smart Lock BLE

Englische Fassung: [RELEASING.md](RELEASING.md).

So wird ein Release erstellt – Schritt für Schritt, damit es nicht an Erinnerung hängt. Versionen
folgen [Semantic Versioning](https://semver.org/): ein Breaking Change erhöht die Major-Version,
ein neues Feature die Minor-Version, ein Fix die Patch-Version.

## 1. Vorbereiten

1. Prüfe, dass alles, was in das Release gehört, auf `main` gemergt ist und CI grün ist.
2. Benenne in `CHANGELOG.md` **und** `CHANGELOG.de.md` `[Unreleased]` in
   `[x.y.z] - JJJJ-MM-TT` um und lege darüber einen neuen leeren Abschnitt `[Unreleased]` an.
   Beide Abschnitte werden die zweisprachigen Release-Notes.
3. Setze die neue Version in `custom_components/welock_ble/manifest.json`, `pyproject.toml` und
   `EXPECTED_VERSION` in `tests/test_manifest.py`. Die Tests prüfen, dass alle drei übereinstimmen
   und dass beide Changelogs einen passenden, nicht leeren Abschnitt haben.

## 2. Lokal prüfen

`scripts/check.sh` (unter Windows `powershell -File scripts\check.ps1`) führt eine lokale Teilmenge
der CI-Schritte aus. Die Home-Assistant-Tests (`tests_ha/`, Job `ha-tests`, Coverage-Gate und mypy)
laufen nur in der CI oder in einer Python-3.14-Umgebung mit Home Assistant; xenon und mypy sind
lokal optional. Oder von Hand:

```bash
python -m ruff check custom_components tests tools tests_ha
python -m black --check custom_components tests tests_ha tools
python -m pytest -m "not live"
```

Die Unit-Tests laufen ohne Home Assistant (es wird gestubbt). Die Home-Assistant-Verdrahtung
(Entitäten, Optionen, Entsperrpfad) wird nach dem Release auf einem live System geprüft; siehe
Schritt 7.

## 3. Pull Request

Öffne einen Pull Request mit Changelog- und Versionsänderung, warte auf **alle** CI-Prüfungen
(`CI` mit `lint-and-test` für Python 3.10–3.13, `ha-tests` mit Coverage ≥ 95 % und mypy,
`Hassfest validation`, HACS `validate` und CodeQL `analyze`) und squashe den Merge.

## 4. Tag

Erstelle den Tag auf dem Merge-Commit von `main` und pushe ihn:

```bash
git checkout main && git pull
git tag vX.Y.Z
git push origin vX.Y.Z
```

Der Tag **muss** `v` plus die Version aus `manifest.json` sein. Ein Suffix wie `-rc.1` macht es
zu einer Pre-Release (setze denselben Suffix in die Manifest-Version).

## 5. Was der Workflow macht

Der Tag startet `.github/workflows/release-zip.yml`, der den gemeinsamen Workflow in
[`Ebenhoeh80/.github`](https://github.com/Ebenhoeh80/.github) aufruft. Er prüft, dass der Tag zur
Manifest-Version passt, baut `welock_ble.zip` (Integrationsdateien Zip-Wurzel, wie HACS es bei
`zip_release` erwartet) und erstellt oder aktualisiert das GitHub-Release mit dem passenden
Changelog-Abschnitt und dem Zip-Anhang. Weichen Tag und Version ab, schlägt der Workflow fehl und
nichts wird veröffentlicht. Ein zweiter Schritt liest den deutschen Abschnitt aus
`CHANGELOG.de.md` und hängt ihn als ausklappbaren `<details>`-Block an; Englisch bleibt direkt
sichtbar. `tests/test_release_notes.py` prüft Abschnittsauswahl und wiederholbare Formatierung.

## 6. Release prüfen

- Die Release-Seite zeigt den zweisprachigen Changelog-Text und den Asset `welock_ble.zip`.
- HACS bietet die neue Version an (bei Verzögerung *Update information* im Repository nutzen).

## 7. Live-System aktualisieren und prüfen

Erstelle zuerst ein Home-Assistant-Backup. Aktualisiere dann über HACS, starte Home Assistant neu
und prüfe, dass das Schloss (`lock.<name>`) verfügbar ist, die Entsperrzähler und
Entsperrverlauf die Versuche der neuen Version erfassen und ein paar echte Entsperrungen funktionieren
(Blick auf den Drehknopf).

## 8. Nach dem Release

- Steht das Repository im HACS-Default-Katalog und wurde eine Änderung verlangt, antworte in
  dessen Pull Request.
- Prüfe, ob README, Übersetzungen und Roadmap-Abschnitt noch passen.
