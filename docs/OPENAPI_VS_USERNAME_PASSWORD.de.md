# WELOCK-Zugriff: Vergleich und Migration

## Evidenzstatus

- **statisch belegt:** aktueller Username/Password-Login und bestehende API-Endpunkte.
- **owner supplied:** offizielle appID/secret-Credentials werden privat vom Besitzer verwahrt und bleiben außerhalb dieses Repository.
- **lokal getestet:** Integrations-/Redaction-/Time-Sync-Contracts.
- **live verifiziert:** keine OpenAPI-Anmeldung/kein API-Lauf für dieses Dokument.
- **unbelegt:** offizieller Endpunktvertrag, appID/secret-Auth-/Signature-Ablauf und TouchEBL41-BLE-Readback.

## Empfehlung

Username/Password zunächst als kompatible Fallback-Strecke behalten. Die offizielle appID/secret-OpenAPI
als separaten, optionalen Pfad erst nach Read-only-Contract-Proof und Live-Owner-Test hinzufügen.
Kein globaler Ersatz ohne Rollback.

## Tabellarischer Vergleich

| Kriterium | Aktuell: Username/Password | Alternative: Official appID/secret | Bewertung |
|---|---|---|---|
| API-Basis | Interner/API-ähnlicher App-Login auf `clientapi.welock.com.cn/api` | Separat ausgestellte official WELOCK OpenAPI | OpenAPI ist besserer Herstellervertrag, User/Password ist etablierter Live-Stand |
| Credentials | Email/Passwort | appID/secret | appID/secret reduziert Passwortweitergabe, aber Secret-Schutzniveau ist höher |
| Secret-Speicherung | HA-Config-Eintrag; Token process-lokal | Separate HA-Secret-/Credential-Speicherung nötig | kein Source-/Log-/Issue-Posting |
| Login | `/Account/token/welock` | OpenAPI-Auth unbekannt | User/Password statisch belegt; OpenAPI live unbelegt |
| Session-Effekt | Login kann App-Sitzungen beenden | wahrscheinlich isolierter; nicht live belegt | OpenAPI potenziell besser, aber nicht behaupten |
| Token | `_access_token`, process-lokal | Format/TTL/Refresh unbekannt | OpenAPI braucht 401/403/TTL-Tests |
| Gerätediscovery | `/Device/GetDevices` | offizieller Endpoint unbekannt | bestehenden Pfad behalten |
| Unlock | `/Command/UnLock`, 4-Byte-Referenzmodell | offizieller Contract unbekannt | kein Switch ohne Hardwarebeleg |
| Zeitsync V1/V2 | statisch modelliert | owner-reportete Implementierung, Livebeleg fehlt | kein Live-Write ohne Clock-Readback |
| TouchEBL41 | kein verifizierter BLE-Write/ACK | offizieller Credentialspfad vorhanden, Protocol noch offen | vielversprechend, aber nicht aktivierbar |
| Secret-Rotation | Passwortänderung/reauth | appID/secret-Rotation getrennt vom Account | OpenAPI besser skalierbar |
| Gefahr bei Leak | Account-Passwort-Risiko | Secret-Risiko, Scope unbekannt | Least-Privilege-/Redaction-Regeln erforderlich |
| App-Kompatibilität | hohe Kompatibilität | mögliche bessere Session-Trennung | Dual-Client am sichersten |
| Migration | gering | mittel bis hoch | inkrementell, rollbackfähig |

## Security-Bewertung

| Risiko | Username/Password | appID/secret | Maßnahme |
|---|---|---|---|
| Secret-Leak | Account-Passwort | app Secret | HA-Secret, Redaction, externe Credential-Speicherung |
| Sitzungswirkung | kann App-Sitzungen beenden | unbekannt | Live-Contract-Proof |
| Replay/TTL | Access Token process-lokal | unbekannt | TTL-, nonce-, timestamp- und 401/403-Tests |
| Revocation | Account login invalidiert | Hersteller-Policy unbekannt | getrennte reauth-/invalid-auth-Tests |
| Public Leakage | E-Mail/Passwort nie posten | appID/secret nie posten | Issue-/Log-/Diagnostic-Redaction |

## Migration

| Phase | Ziel | Gate |
|---|---|---|
| 0 | separater OpenAPI-Client | kein Verhalten ändern |
| 1 | Read-only-Gerätediscovery | Live-Auth-, TTL-, Response-Envelope-Proof |
| 2 | TouchEBL41-Zeitsync-Vertrag | BLE-Write/Chunks/ACK + unabhängiger Clock-Readback |
| 3 | expliziter Admin-Service | confirmed/unconfirmed/unknown/failed + kein Retry |
| 4 | Unlock-Nachprüfung | Challenge/Write/ACK/mechanische Entsperrung |
| 5 | optionaler Default | stabile Evidenz, Rollback und Gremium |

## Freigaberegeln

- appID/secret nicht in Source, Git, Issue, PR, Logs oder Diagnostics.
- Besitzer-Credentials bleiben außerhalb von Source und öffentlicher Dokumentation; den freigegebenen Secret-Pfad des Projekts verwenden.
- Dual-Client statt stiller globaler Ablösung.
- kein Auto-Sync und kein Retry.
- kein Cloud-Unlock ohne Hardware-/ACK-/Mechanikbeleg.
- bei unbekannter/fehlerhaftem API-Vertrag fail-closed.

## Gesamtnoten

| Option | Gold-Standard-Passung | Security | Stabilität | Migrationsrisiko | Gesamt |
|---|---|---|---|---|---|
| Username/Password | gute aktuelle Kompatibilität | mittel | hoch für bekannte Modelle | niedrig | **Fallback behalten** |
| Official appID/secret | bessere Hersteller-/Credential-Trennung | potenziell hoch, wenn begrenzt/redacted | noch unbelegt | mittel bis hoch | **Ziel nach Contract-Proof** |
| Dual-Client | höchste langfristige Passung | hoch bei strikter Redaction | höchstes bei Rollback | mittel | **Empfohlene Architektur** |

## Ergebnis

Die appID/secret-Route ist ein besserer langfristiger Zugang, aber nicht sicher aktivierbar nur wegen vorhandener
Credentials. Gold Standard verlangt dualen Migrationspfad, Read-only-Proof, Live-Protocol-Proof,
unabhängigen Clock-/ACK-/Unlock-Readback und erst danach Stable-/Default-Freigabe.
