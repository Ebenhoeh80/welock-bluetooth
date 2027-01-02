# Abschlussbericht welock-bluetooth – 2027-01-02

## 1. Befund

- `statisch belegt` + `live verifiziert`: `main` trägt nach Merge von PR #83 den Stand
  `42f6f52cdeca32fe2fbabca68531f7d780fe9ce8`; PR- und `main`-CI (Unit 3.10–3.13, ha-tests,
  Hassfest, HACS Validation, CodeQL) sind grün.
- `lokal getestet`: `tests`-Suite, Ruff, Black, Xenon und mypy (WSL-HA-Umgebung) grün.
- `lokal getestet` (WSL Debian): `tests_ha`-Suite grün.
- `live verifiziert`: Releases unverändert: stabil `v3.1.0`, neuestes Pre-Release `v3.3.0-rc.4`;
  kein neues Release/Tag in dieser Runde. Offener Draft-PR #76 bleibt unangetastet.
- Offene Issues nach Readback: #34, #58, #67, #78, #82. #58 und #82 haben neue, live verifizierte
  Kommentare mit dem Stand nach PR #83.

## 2. Ursache

- `VERIFIED` (#58): Der Parser akzeptierte für `55 30` nur 4- und 19-Byte-Antworten. Die gemeldete
  5-Byte-Antwort mit gültigem Header ließ die Einrichtung mit `Unexpected battery response length:
  5 bytes` scheitern.
- `VERIFIED` (#82): `TOUHCEBL41` war nicht fail-closed im Modellregister; das Schloss liefert ein
  nicht dekodiertes Statuslayout, daher stoppte Unlock sicher, bevor ein Cloud- oder BLE-Write
  erfolgte. Byte-Semantik und Unlock-Verfahren bleiben `unbelegt`.
- `VERIFIED` (Doku): API-Referenz und Projektindex waren unvollständig (fehlender
  `fetch_permissions`-/PermissionList-Punkt, Entitäten-, Storage- und Diagnostics-Details,
  fehlende Support-/Index-Seiten, veraltete Sicherheitsmatrix).

## 3. Umgesetzte Lösung

- PR #83 gemergt (`42f6f52`, Squash):
  - 5-Byte-`55 30` mit gültigem Header wird als undekodierte, fail-closed Statusantwort erkannt;
    Akku/Challenge bleiben `None`, `validate_random_factor_data` weist den Frame weiter zurück,
    Unlock bleibt deaktiviert. `tools/welock_protocol.py` spiegelt den Parser.
  - `TOUHCEBL41` fail-closed im Modellregister (kein Layout, kein Akku-Index, keine Challenge,
    kein Cache, kein Unlock); `SBR00PRO09` bleibt fail-closed.
  - Regressionstests für Protokoll, API-Validierung, HA-BLE-Austausch, Modell-Gates,
    Manifest-Sprachpaare und Evidenz-Snapshot.
  - Zweisprachige Doku: `SUPPORT.md`/`SUPPORT.de.md`, `docs/README.md`/`README.de.md`,
    README-Status/Umfang/Erfolgsprüfung, aktuelle `SECURITY.md`-Matrix, vollständige
    `API.md`/`API.de.md`, Evidenz- und Engineering-Nachträge, Changelog.
- Issue #58: Kommentar `https://github.com/Ebenhoeh80/welock-bluetooth/issues/58#issuecomment-8302776952`
  (live readback bestätigt), inkl. genau einer nächsten read-only Aktion.
- Issue #82: Kommentar `https://github.com/Ebenhoeh80/welock-bluetooth/issues/82#issuecomment-8302776983`
  (live readback bestätigt), inkl. Antworten auf alle drei Fragen und genau einer nächsten
  read-only Aktion.
- WeLock-E-Mail-Entwurf: `reports/welock-email-openapi-ble-2027-01-02.md`.
- Optimierter Softwarehaus-Prompt: `reports/welock-softwarehaus-prompt-2027-01-02.md`.

## 4. Verifikation

| Prüfung | Ergebnis | Ebene |
|---|---|---|
| `pytest tests` (Windows, ohne HA-Plugin) | grün, 1 Live-Smoke skipped | lokal getestet |
| Ruff / Black / Xenon / mypy | grün | lokal getestet |
| `pytest -c tests_ha/pytest.ini tests_ha` unter WSL Debian | grün | lokal getestet |
| GitHub-Checks PR #83 | alle grün | live verifiziert |
| `main`-CI auf `42f6f52` | CI, CodeQL, Hassfest, HACS Validation grün | live verifiziert |
| PR-/Issue-Readback | Merge, Kommentare und `main`-Stand bestätigt | live verifiziert |

Hinweis: Die Windows-Meldungen zu `.git/worktrees/*` (Permission denied) sind Werkzeug-/Plattformzustand
beim Git-Metadaten-Aufräumen und kein Quellcodefehler.

## 5. Restrisiko / offene Punkte

- `unbelegt`: Byte-Bedeutung der 5-Byte-`55 30`-Antwort (#58) und des 19-Byte-Layouts (#34).
- `unbelegt`: Statuslayout/Unlock-Semantik von `TOUHCEBL41` (#82) und `TouchEBL41` (#67);
  kein Unlock, keine geratenen Felder.
- `unbelegt`: Zeitsync-Write-/ACK-Pfad für `TouchEBL41`; PR #76 bleibt Draft und wurde nicht
  aktiviert/merged.
- Keine Live-Hardware-Verifikation der neuen 5-Byte-Behandlung; nur statisch belegt und lokal getestet.
- E-Mail-Versand an WeLock nicht ausgeführt (Entwurf mit öffentlich gefundenen Adressen
  `support@welock.com`, Cc `research@we-lock.com`; vor Versand aktuelle Adresse bestätigen).

## 6. Nächster konkreter Schritt

- Auf Besitzer-Antworten in #58/#82/#67 (redigierte RE-Kit-Ergebnisse) und auf WeLock-Antwort zur
  OpenAPI-/BLE-Dokumentation warten; ohne neue Hardware-/Hersteller-Evidenz keine Unlock-/Zeitsync-
  Implementierung ableiten. Nächster möglicher Release-Kandidat (z. B. rc.5) erst nach Gremium und
  vollständigem Gate; der aktuelle Fix ist in `main`, aber noch nicht veröffentlicht.
