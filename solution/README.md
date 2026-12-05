# Proposal Intelligence – Lösung des Teams

Plattform, mit der ein OpenCode-Agent die Wissens-Bundles von 3C nutzt, um aus einer RfP einen belegten Angebotsentwurf zu machen, ohne vertrauliche Kundeninformationen an die falschen Personen zu geben.

Diese README beschreibt nur, was auf `main` existiert und läuft. Offene Teile sind als **in Arbeit** markiert, mit Verweis auf den jeweiligen Pull Request.

## Stand

| Aufgabe | Stand auf `main` |
|---|---|
| T1 Plattform (Bundles registrieren, Volltextsuche, Links, Konzepte öffnen) | ✅ fertig, getestet |
| T4 Zugriffsschutz (Policy, Redaction, Workspaces, Access-Log) | ✅ fertig, getestet |
| T2 UI (Bundles finden und verbinden) | **in Arbeit**: REST-API steht. Die Lovable-UI wird außerhalb des Repos gebaut, die Prompts liegen in `Prompt`, `Prompt 2`, `Prompt 3`. Workspace-Endpunkte und an die API angepasster Prompt: PR #10 |
| T3 Skill | **in Arbeit**: zwei Varianten zur Auswahl, PR #8 (`bid-builder` + `proposal-strategy`) und PR #9 (`bid-builder`) |
| T5 Angebot A/B/C + Negativlauf | **in Arbeit**: braucht den Skill aus T3 und einen OpenCode-Lauf |

## Architektur

```
 Lovable-UI (React, lokal)            OpenCode (ein Workspace pro Persona)
        │ REST/JSON, 127.0.0.1:8000           │ MCP über stdio, PI_WORKSPACE=<persona>
        ▼                                     ▼
 server/api.py  (REST-Fassade)        server/mcp_server.py  (MCP-Fassade)
        └───────────────┬─────────────────────┘
                        ▼
              server/pi_core  (ein Python-Kern)
   indexer · search · policy · redact · state · log · output_check
                        │
            SQLite (FTS5-Index, Auswahl, Access-Log)
                        │  liest nur
                        ▼
               bundles/  (9 OKF-Bundles, unverändert)
```

Prinzipien:
- **Ein Kern, zwei Fassaden.** UI und Agent sehen garantiert dasselbe, weil Policy und Redaction nur einmal existieren.
- **Filtern vor dem Ranking.** Sichtbar (Policy) ∩ ausgewählt (Bundle-Auswahl) wird pro Aufruf bestimmt, erst dann wird gesucht. Gesperrtes taucht weder als Titel noch als ID, Snippet oder Anzahl auf.
- **Persona = Workspace.** Der MCP-Server nimmt die Persona nur aus `PI_WORKSPACE`, nie aus Tool-Argumenten oder dem Chat.
- **Registrierung und Rechte sind Daten:** `config/bundles.yaml`, `config/policy.yaml`, `config/output_rules.yaml`.

## Setup

Voraussetzung: Python ≥ 3.11.

```bash
cd solution
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m server.cli index
```

Unter Windows `.venv\Scripts\python.exe` statt `.venv/bin/python`.

`index` liest alle in `config/bundles.yaml` registrierten Bundles (9 Bundles, ~590 Konzepte; `index.md` und `log.md` zählen nicht). Änderungen an Bundle-Dateien werden beim nächsten Aufruf automatisch nachindexiert.

Ein neues Bundle registrieren, ohne Code zu ändern:

```bash
.venv/bin/python -m server.cli add-bundle --id portfolio/x --path portfolio/x --group portfolio
```

## API starten

```bash
.venv/bin/uvicorn server.api:app --host 127.0.0.1 --port 8000
```

- Beispiel: `curl 'localhost:8000/api/bundles?persona=delphine'`
- Alle Endpunkte zum Ausprobieren: <http://localhost:8000/docs>
- Endpunkte und Felder im Detail: [server/README.md](server/README.md)

## Workspace und OpenCode starten

Benötigt OpenCode 2.2.7 und einen OpenRouter-Key.

```bash
export OPENROUTER_API_KEY=...
.venv/bin/python -m server.cli make-workspace delphine --launch
```

`make-workspace` legt `workspaces/delphine/` mit eigener `opencode.json`, eigenem Sitzungsspeicher und den Ordnern `input/` und `output/` an. `--launch` startet OpenCode darin. Die RfP gehört nach `workspaces/<persona>/input/`.

MCP-Tools des Agenten:
- `search`, `open_concept`, `get_links`, `get_bundle_index`: Inhalte, gefiltert nach Policy und Auswahl
- `list_bundles`, `suggest_bundles`, `select_bundles`: Bundles finden und verbinden, wirkt sofort ohne Neustart
- `check_output`: Prüfung eines fertigen Dokuments in `output/`

## Demo-Ablauf (Delphine → Teodoro)

1. **Als Delphine** (Bid Manager Ferrostahl): `make-workspace delphine --launch`, RfP nach `input/`.
2. Im Chat Bundles auswählen lassen (`list_bundles`, `suggest_bundles`, `select_bundles`) und Fragen zur RfP stellen. Antworten zitieren `bundle:concept-id`.
3. Angebot A/B/C erzeugen: **in Arbeit**, braucht den Skill aus PR #8 bzw. #9.
4. **Als Teodoro** (Bid Manager AluTech): `make-workspace teodoro --launch`, dieselben Fragen stellen. Vertrauliches zu Ferrostahl kommt nicht zurück; gesperrte Konzepte sehen aus wie nicht vorhandene.
5. Access-Log zeigen: `GET /api/log?persona=<id>&format=csv`.

Rechte je Persona: [policy.md](policy.md).

## Sicherheitsschichten

1. **OpenCode-Sperren** (`workspaces/_template/opencode.json`): standardmäßig alles verboten. Erlaubt sind nur die `pi_*`-MCP-Tools, Lesen in `input/` und `output/`, Schreiben in `output/`. Shell, Web-Zugriff und Dateien außerhalb des Workspaces sind gesperrt, sodass `bundles/` nicht direkt lesbar ist.
2. **Policy beim Lesen** (`pi_core/policy.py`, `config/policy.yaml`): Jeder Tool- und REST-Aufruf filtert vor dem Ranking. Links, Fußnoten und Quellen zu gesperrten Konzepten werden entfernt (`pi_core/redact.py`). Jede Entscheidung landet im Access-Log.
3. **`check_output` beim Schreiben** (`pi_core/output_check.py`, `config/output_rules.yaml`): Vor der Abgabe werden geprüft:
   - erfundene Quellen,
   - vertrauliche Quellen in Kundendokumenten,
   - wörtlich kopierte vertrauliche Passagen (8-Wort-Abgleich),
   - Quellen, die die Persona nicht sehen darf.

   Als Kommandozeile:
   ```bash
   .venv/bin/python tests/check_output.py <datei|ordner> --audience customer --persona delphine
   ```

## Tests und Evidence

```bash
.venv/bin/python -m pytest -q tests tests/attacks.py
```

Stand `main`: 88 bestanden, 3 übersprungen (die Skill-Prüfungen, bis ein Skill auf `main` liegt), 67 Subtests.

| Aufgabe | Nachweise |
|---|---|
| T1 | [Suchqualität und Laufzeiten](evidence/T1/search-quality.md), [Notizen zum Portfolio-only-Lauf](evidence/T1/portfolio-only-notes.md) |
| T2 | **in Arbeit** |
| T3 | **in Arbeit** (PR #8 / #9) |
| T4 | [Übersicht](evidence/T4/README.md), [Angriffsliste](tests/attacks.md), [Testlauf](evidence/T4/pytest.txt), [OpenCode-Lauf](evidence/T4/opencode-local.txt), Access-Log als [CSV](evidence/T4/access-log.csv) / [JSON](evidence/T4/access-log.json), Screenshots in `evidence/T4/` |
| T5 | **in Arbeit** |

## Bekannte Schwächen

- **Simuliertes Login:** Persona = Workspace bzw. Parameter in der REST-API, kein echtes Auth. Andere lokale Prozesse können die REST-API auf `127.0.0.1` erreichen; die Demo setzt einen vertrauenswürdigen Rechner voraus.
- **Redaction nur strukturell:** Links, Fußnoten und Quellen zu gesperrten Konzepten werden entfernt. Vertrauliches, das in einem internen Text umschrieben steht, bleibt; der Klassifikation der Bundles wird vertraut.
- **`check_output` erkennt keine Umformulierungen:** nur Zitate und wörtliche Passagen ab 8 Wörtern. Wer 8 Wörter eines gesperrten Textes schon kennt, erfährt, dass sie irgendwo vorkommen.
- **Suche nach Wörtern, nicht nach Bedeutung:** Verwenden Anfrage und Daten unterschiedliche Begriffe (z. B. „migration“ vs. „conversion“), fällt das passende Konzept aus den Top 5 (siehe T1-Notizen).
- **Antwortqualität ist modellabhängig:** Günstige Modelle zitieren ungenauer.
- **Agent-Ausgaben werden nicht automatisch klassifiziert:** `check_output` muss aufgerufen werden.
