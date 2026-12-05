PROMPT 1 VON 3 – BASIS (NUR FUNKTION) – PROPOSAL INTELLIGENCE (für Lovable)
==========================================================
Abgestimmt auf das echte Backend (main + PR #8 „bid-builder“ + PR #10 Workspace-Endpunkte). Feldnamen, Endpunkte und Prüf-Ergebnisse unten sind verbindlich.

Baue eine Web-App „Proposal Intelligence“ für Vertriebler eines IT-Dienstleisters. Nur Frontend, kein eigenes Backend, kein Supabase.

Ziel dieser Version: Alle Funktionen schnell klickbar zum Testen. Gestaltung schlicht und sauber mit den Standard-Komponenten (shadcn/ui, Tailwind), ohne Animationen und ohne besondere Effekte. Das Design wird später in einem eigenen Schritt darübergelegt.

BACKEND-ANBINDUNG (VERBINDLICH)
Das Backend läuft lokal als REST-API unter der Basis-URL aus `VITE_API_URL` (Standard `http://localhost:8000`). Ein zentraler Data-Service kapselt alle Aufrufe. Er hat einen Schalter „Mock / Live“ (Umgebungsvariable `VITE_USE_MOCK`). Im Mock-Modus liest er /mock/*.json in exakt denselben Strukturen, die die API liefert. Komponenten sprechen nur mit dem Data-Service.

Fehler kommen von der API immer als `{ "error": "...", "detail": ... }`. Zeige `detail` verständlich an.

Diese Endpunkte gibt es (Live-Modus):
- `GET /api/personas` → `[{ id, name, role, team, workspace_path }]`
- `GET /api/bundles?persona=<id>` → `[{ id, group, title, description, owner_team, owner_lead, contacts: [{ name, role, responsibility }], size_visible, last_update, last_generated, stale_count, selected }]`
- `GET /api/suggest?persona=<id>&q=<text>` → `[{ bundle_id, hits, score, selected, top: [{ id, ref, title, snippet }] }]`
- `GET /api/selection?persona=<id>` und `PUT /api/selection` mit Body `{ persona, bundles: [...] }` → `{ persona, bundles: [...] }`
- `GET /api/preferences?persona=<id>` und `PUT /api/preferences` mit Body `{ persona, language }` → `{ persona, language, language_name, languages: { code: name } }`
- `GET /api/log?persona=<id>&format=json|csv` → `[{ ts, persona, tool, query, bundle, concept_id, decision, reason }]` (`decision` = `allowed` | `denied`; `query` ist im Export immer leer)
- `POST /api/reindex?persona=<id>` → `{ bundles, concepts, ms }`
- `GET /api/health` → `{ ok, index_age }`

Workspace-Endpunkte (die Persona arbeitet nur in ihrem eigenen Workspace; Dateien liegen flach in `input/` bzw. `output/`):
- `GET /api/workspace?persona=<id>` → `{ persona, path, exists, command }`; `POST /api/workspace` mit `{ persona }` legt ihn an
- `POST /api/request` mit `{ persona, name, content }` (Inhalt der .md-Datei als Text) → `{ file, size, mtime, customer_bundle_id, title, subtitle, deadline, facts: [{ label, value }], preview, warnings, content }`. `preview` = `{ requirements: [{ id, title, target }], lots: [{ id, title, mandatory }], criteria: [{ name, weight }], deliverables: [{ title }], commercial: [{ text }] }`. Fehler: `unsupported_file`, `empty_file`, `path_not_allowed`. Wird kein Kunde erkannt, ist `customer_bundle_id` null und `warnings` enthält `customer_not_recognized`.
- `GET /api/requests?persona=<id>` (Liste), `GET /api/request?persona=<id>&file=<name>`
- `GET /api/recommend?persona=<id>` → `{ request, customer_bundle_id, bundles: [{ bundle_id, recommended, reasons, covered_requirements, score, hits, selected, examples: [{ ref, title }] }] }` (Empfehlung für die hochgeladene Anfrage)
- `GET /api/decomposition?persona=<id>` → `{ file, decomposition, check }` (Zerlegung des Agenten, sobald vorhanden)
- `GET /api/account-view?persona=<id>&bundle=<account-bundle>` → `{ bundle_id, title, sections: [{ id, title, description, items: [{ ref, id, title, type, content, sensitivity, stale }] }] }`
- `GET /api/run?persona=<id>` → `{ steps: [{ id, title, file, done, updated }], documents: [{ file, audience, exists, ok, errors, warnings }], progress }`
- `GET /api/outputs?persona=<id>` (Liste), `GET /api/output?persona=<id>&file=A.html` → `{ file, size, mtime, content }`, `PUT /api/output` mit `{ persona, file, content }`
- `POST /api/check` mit `{ persona, file, audience, decomposition }` → `{ ok, files: [ check_result ] }`
- `GET /api/concept?persona=<id>&ref=<bundle:concept-id>` → `{ ref, bundle, id, title, type, sensitivity, owner, maturity, delivery_models, description, stale, excerpt }` (404 = „In den gewählten Bundles nicht dokumentiert“)
- `GET /api/search?persona=<id>&q=<text>&limit=8&bundles=<id,id>` → `{ selected_bundles, results: [{ ref, bundle, id, title, type, sensitivity, stale, score, snippet }], ms }`

Der Data-Service benennt seine Funktionen nach den Backend-Funktionen:
`listPersonas`, `listBundles`, `suggestBundles`, `getSelection`, `selectBundles`, `getPreferences`, `setPreferences`, `getAccessLog`, `exportAccessLog`, `reindex`, `health`, `getWorkspace`, `createWorkspace`, `uploadRequest`, `recommendBundles`, `listRequests`, `getRequest`, `getDecomposition`, `getAccountView`, `getRunStatus`, `listOutputs`, `getOutput`, `saveOutput`, `checkOutput`, `getConcept`, `search`.

WICHTIG: Die Oberfläche filtert nichts nach Rechten. Was eine Persona sehen darf, entscheidet ausschließlich der Server. Die UI zeigt nur an, was der Data-Service liefert. Im Mock-Modus liefert jede Mock-Datei pro Persona bereits die gefilterte Sicht.

DAMIT DAS DESIGN SPÄTER EINFACH DRÜBERGELEGT WERDEN KANN
- Alle Farben, Abstände, Radien und Schriftgrößen zentral als Design-Tokens (CSS-Variablen / Tailwind-Theme), nie direkt in Komponenten.
- Wiederkehrende Elemente als eigene, wiederverwendbare Komponenten: Fortschrittsleiste, Kopfzeile, Bundle-Kachel, Ansprechpartner-Karte, Sensitivity-Marke (public / internal / confidential), Lücken-Markierung, Beleg-Tooltip, Intern-Kennzeichnung, Compliance-Status (met / partly / not met), Prüfergebnis, Statusmarke (erlaubt/gesperrt), Dialog.

GRUNDREGEL: NICHTS HART CODIEREN
- Alle Inhalte kommen über den Data-Service (Live) bzw. aus /mock/*.json (Mock).
- Keine Kunden-, Personen-, Bundle-Namen, Concept-IDs oder Anforderungs-IDs im Komponenten-Code. Anzahl von Bundles, Accounts, Losen, Anforderungen, Abschnitten, Belegen und Risiken ist beliebig. Auch die Abschnitte der Kundenlage und des Angebots kommen samt Titel und Reihenfolge aus den Daten.
- Oberflächentexte getrennt von Daten halten (eine Textdatei pro Sprache, Deutsch und Englisch).
- Mock-Inhalte frei erfinden: zwei fiktive Industriekunden, fiktive Personen und Leistungen. Nichts aus echten Wissens-Bundles kopieren.
- Oben immer eine Fortschrittsleiste: Anfrage → Kundenlage → Wissen → Erstellung → Angebot. Zusätzlich die Menüpunkte „Zugriffsprotokoll“ und „Einstellungen“.

ZENTRALE BEGRIFFE
- ref: eindeutige Quellenangabe im Format `bundle:concept-id`, z. B. `portfolio/<name>:items/<item>`. Das Backend liefert sie im Feld `ref`. Sie wird überall genau so angezeigt und exportiert.
- sensitivity: jede Quelle hat genau eine Stufe: `public`, `internal` oder `confidential`.
  · Kundendokument (A): Seine Inhalte beruhen nur auf Quellen mit `public` oder `internal`. A enthält kleine, sichtbare Quellenmarken `[bundle:concept-id]` und am Ende eine Folie „Quellen“. So erzeugt der Agent A, und nur so kann die Prüfung (check_output) erfundene oder vertrauliche Quellen erkennen. Im Editor zeigen die Marken einen Tooltip; in Vorschau und Export bleiben sie als kleine Quellenhinweise stehen.
  · `confidential` erscheint nur in internen Dokumenten (B, C) und in der Kundenlage, immer mit Schloss-Symbol und dem Hinweis „Nur zur Vorbereitung – darf nie im Kundenangebot erscheinen, auch nicht umformuliert“.
- Preise in A: Die angebotenen Tagessätze und der Location-Mix gehören in A (die Anfrage verlangt sie). Nie in A: die interne Rate-Band-Tabelle, Margen, Freigabestufen, Einschätzungen zu Personen beim Kunden, Wettbewerber, die Liste „Darf nicht zum Kunden“.
- maturity: Reife eines Angebots (0–10). Nicht verwechseln mit `status` (Lebenszyklus des Artikels). In der Oberfläche wird maturity angezeigt, nie status.
- „Nicht verfügbar“: Findet das Backend etwas nicht, kann das heißen: existiert nicht, ist für die Persona gesperrt oder das Bundle ist nicht ausgewählt. Die Oberfläche sagt immer „In den gewählten Bundles nicht dokumentiert“ und unterscheidet diese Fälle nie. Es gibt nirgends einen Hinweis, dass mehr existieren könnte.
- Veraltet: Ein Bundle mit `stale_count > 0` bekommt den Hinweis „Veraltet: <n> Einträge über ihrem Prüfdatum“; ein einzelner Treffer mit `stale: true` bekommt die Marke „Veraltet“.

DATENMODELL (Struktur verbindlich)
Alle Strukturen kommen so von der API (siehe oben); im Mock-Modus liegen sie in derselben Form in /mock.

- personas (Live): `id, name, role, team, workspace_path`. Optional im Mock: `notice` (Text für ein graues Banner, z. B. „Öffentlicher Zugang – nur öffentliche Inhalte“). Die UI leitet das Banner nicht aus Rolle oder Team ab.
- bundles (Live): `id` (z. B. `portfolio/<name>`, `account/<name>`), `group` (`portfolio` | `account`), `title, description, owner_team, owner_lead` (Text, z. B. „Name (Rolle)“, kann leer sein), `size_visible, last_update` (Datum), `last_generated, stale_count, selected`. Ansprechpartner kommen aus `contacts[] { name, role, responsibility }`; E-Mail/Telefon liefert das Backend nicht, also nur anzeigen, wenn vorhanden.
- suggestions (Live): `[{ bundle_id, hits, score, selected, top: [{ id, ref, title, snippet }] }]`, sortiert nach Relevanz. „Empfohlen“, Grund und „Deckt ab“ kommen aus `recommendBundles()` (`recommended`, `reasons`, `covered_requirements`, `examples`).
- decomposition (entspricht der Datei `01-decomposition.json` des Agenten):
  `{ request, language, customer, summary, lots: [{ id, title, mandatory }], requirements: [{ id, title, text, target, lot, kind }], deliverables: [{ id, title }], commercial: [{ id, text }], criteria: [{ name, weight }], out_of_scope: [], dependencies: [], open_questions: [] }`
  `kind` = `delivery | operations | commercial | security | other | derived`.
- account_view (Kundenlage): `bundle_id, title, sections[] { id, title, description, items[] { ref, id, title, type, content, sensitivity, stale } }`. Ansprechpartner beim Kunden sind ein normaler Abschnitt (Ordner mit Personen), sofern die Persona ihn sehen darf.
- run_status (Fortschritt der Erstellung): `steps[] { id, title, file, done, updated }`, `documents[] { file, audience, exists, ok, errors, warnings }`, `progress` (0–1). Die Schritte entsprechen den Dateien, die der Agent in `output/` schreibt: `00-scope.md` (Auswahl geprüft), `01-decomposition.json` (Anforderungen zerlegt), `02-evidence.md` (Belege gesammelt), `03-solution.md` (Lösung, Preis und Freigaben), `C.md`, `B.md`, `A.html` (Dokumente geschrieben), Prüfung bestanden.
- outputs: `A` ist ein HTML-Dokument (Text), `B` und `C` sind Markdown (Text). Die UI arbeitet auf diesem Text:
  · Belegte Aussagen erkennt die UI an den Marken `[bundle:concept-id]`.
  · Die Compliance-Matrix ist die Tabelle in A mit den Spalten ID, Anforderung, Position (met / partly / not met), Wie, Beleg.
  · C enthält die Tabellen „Claims“, „Coverage of the request“, „Price calculation“, „Confidence calculations“ und „Not documented“.
  Für die Tooltips liefert `getConcept(ref)` die Daten (`ref, bundle, id, title, type, sensitivity, owner, maturity, delivery_models, description, stale, excerpt`).
- check_result (entspricht `check_output(file, audience)`):
  `{ file, audience, ok, citations, errors: [{ type, line, excerpt, ref?, refs?, words?, detail }], warnings: [{ type, line?, excerpt?, ref?, id?, detail }] }`
  Fehlerarten (`errors`): `invented_source` (Quelle existiert nicht), `sensitivity_not_allowed` (z. B. confidential in A), `copied_confidential` (wörtliche Passage aus einer vertraulichen Quelle, ab 8 Wörtern), `copied_hidden`, `placeholder` (Vorlagen-Platzhalter `{{…}}` übrig), `uncovered_requirement` (Anforderungs-ID fehlt in A).
  Warnungen (`warnings`): `requirement_without_citation`, `alias`, `no_citations`.
  Die Oberfläche zeigt `detail` und markiert die Stelle über `line` und `excerpt`.
- access_log (Live): `ts, persona, tool, query, bundle, concept_id, decision, reason`.

ANSICHTEN
1. Login (simuliert): Auswahl einer Persona aus `listPersonas()`, ohne Passwort. Die Persona entspricht einem Workspace auf dem Server; existiert er noch nicht (`getWorkspace().exists`), Button „Arbeitsbereich anlegen“ (`createWorkspace`). Danach oben rechts dauerhaft Name, Rolle, Abmelden. Unter dem Namen den Startbefehl des Agenten zeigen: `cd <workspace_path> && opencode` (kopierbar). Banner nur, wenn `notice` vorhanden ist.

2. Einstellungen: Sprache aus `getPreferences().languages` wählen (`setPreferences`). Interne Dokumente und Chat-Antworten des Agenten nutzen diese Sprache; das Kundendokument nutzt die Sprache der Anfrage (`decomposition.language`).

3. Anfrage hochladen: Drag-and-Drop-Feld für .md, alternativ „Datei wählen“. Danach Vorschau aus der Antwort von `uploadRequest`: Titel und Untertitel, Frist (`deadline`), Kopfdaten (`facts`), Kunde, Lose (Pflicht/optional), Anforderungen mit ID, Ziel (`target`) und Los, Bewertungskriterien mit Gewichten, gewünschte Bestandteile der Antwort. Fehlerzustände: falsches Format, leere Datei, Kunde nicht erkannt. (Live speichert `uploadRequest` die Datei im Ordner `input/` des Workspaces; der Agent liest sie dort.)

4. Kundenlage (nur lesen): Account-Bundle des Kunden aus der decomposition. Kopf mit Unternehmen. Darunter alle Abschnitte aus `account_view.sections[]` in der Reihenfolge der Daten. Jedes Element zeigt Sensitivity-Marke und ref. `confidential` mit Schloss-Symbol und Hinweis. Was die Persona nicht sehen darf, erscheint nicht. Button „Weiter“.

5. Wissen auswählen: Kacheln aus `listBundles()` (Portfolio- und Account-Bundles, gruppiert nach `group`): Titel, Beschreibung, Owner-Team und Owner, sichtbare Größe (`size_visible`), letztes Update, Hinweis „Veraltet“ bei `stale_count > 0`. Badge „Empfohlen“ mit Grund und „Deckt ab“ aus den suggestions, empfohlene vorausgewählt. Schalter An/Aus pro Kachel ruft sofort `selectBundles` (ganze Auswahl); die Änderung wirkt ohne Neustart in der nächsten Agent-Antwort. Suchfeld „Was brauchst du?“ ruft `suggestBundles(text)` und zeigt Treffer pro Bundle mit Beispiel-Titeln. Freitextfeld „Was soll besonders betont werden? Was weißt du, was die KI nicht weiß?“. Leiste unten mit gewählten Bundles und Button „Angebot erstellen“. Hinweis, wenn weniger als vier Bundles gewählt sind („Eine schlüssige Lösung kombiniert meist mehrere Bundles“), ohne zu blockieren. Was die API nicht liefert, erscheint nirgends.

6. Erstellung: Zusammenfassung (Kunde, Bundles, Freitext). Schrittliste aus `run_status.steps[]` mit Status. Fortschrittsbalken aus `progress`; im Live-Modus alle paar Sekunden `getRunStatus` abfragen. „Abbrechen“ mit Rückfrage.

7. Ergebnis, drei Reiter:
a) Kundendokument (A): links bearbeitbarer Editor (HTML), rechts Live-Vorschau. Änderungen erscheinen sofort.
   - Quellenmarken `[bundle:concept-id]` im Editor hervorgehoben; beim Hovern Tooltip mit ref, Titel, Bundle, Sensitivity, Owner, maturity (falls vorhanden), Auszug und Owner-Team des Bundles.
   - Compliance-Matrix: eine Zeile pro Anforderung der decomposition mit ID, Status, Position und Beleg. Fehlt eine Anforderung, wird sie als Lücke angezeigt.
   - Abweichungstabelle und Top-Risiken bearbeitbar.
   - Lücken („nicht dokumentiert“) gelb markiert mit „In den gewählten Bundles nicht dokumentiert – bitte prüfen“ und Box „Wen fragen?“ mit Owner-Team bzw. Owner des passenden Bundles. Ist das Bundle nicht ausgewählt: Button „Bundle hinzufügen“ (`selectBundles`).
   - Pro Abschnitt Button „Neu erstellen“ (simuliert).
b) Interne Notiz (B, Markdown): roter Rahmen, Wasserzeichen „INTERN – NICHT AN KUNDEN“. Abschnitte in der Reihenfolge der Datei, darunter „Nötige Freigaben“ und „Darf nicht zum Kunden“, mit ref und Sensitivity-Marke. Bearbeitbar. „Kopieren“ und „Als Markdown exportieren (intern)“.
c) Source-Map (C, Markdown): die Tabellen aus C. Claims filterbar nach Sensitivity und Dokument. Einträge mit `confidential`, die in A verwendet werden, rot hervorgehoben.

8. Export und Prüfung:
- Kundendokument: „Als HTML exportieren“ (Hauptformat) und „PDF exportieren“, gleicher Inhalt, gleiches Layout. Vorschau, HTML und PDF nutzen dieselbe Quelle.
- Vor jedem Export läuft `checkOutput`: `audience: "customer"` für A, `"internal"` für B und C. Im Mock berechnet der Data-Service ein Ergebnis in derselben Struktur:
  · `invented_source`: ref nicht in `concepts`
  · `sensitivity_not_allowed`: ref in A mit Sensitivity `confidential`
  · `copied_confidential`: mindestens 8 aufeinanderfolgende Wörter in A gleich dem `excerpt` einer confidential-Quelle
  · `placeholder`: `{{…}}` noch im Text
  · `uncovered_requirement`: Anforderungs-ID der decomposition fehlt in A
- Bei `errors` ist der Export gesperrt. Jeder Fund ist anklickbar und springt zur Stelle (`line`, `excerpt`). Nach Korrektur „Erneut prüfen“. `warnings` sperren nicht. Erst wenn `ok` true ist: Häkchen „Ich habe das Dokument geprüft“, dann Download.
- Hinweis unter dem Prüfergebnis: „Die Prüfung findet keine umformulierten vertraulichen Inhalte. Bitte A vor dem Versand einmal selbst lesen.“
- Dateinamen: A.html / A.pdf, B.md, C.md.

9. Zugriffsprotokoll: Tabelle aus `getAccessLog()` (Zeit, Persona, Werkzeug, Bundle, Concept, Ergebnis, Grund). Grün = `allowed`, rot = `denied`. Export über `exportAccessLog()` (CSV vom Server).

MOCK-DATEN (nur in /mock, nicht im Code, frei erfunden)
- 4 Personas wie die echten Rollen: zwei Bid Manager mit je eigenem Kunden (zwei konkurrierende Industriekunden), ein Portfolio Lead, eine neue Mitarbeiterin bzw. ein neuer Mitarbeiter (mit `notice`).
- 2 Account-Bundles mit Ordnern wie requirements, risks, decisions, systems, projects, interviews, people, commercial, glossary; gemischt public, internal und confidential (u. a. eine vertrauliche kommerzielle Angabe, z. B. die negative Marge eines laufenden Projekts).
- 7 Portfolio-Bundles mit Concepts der Arten Portfolio Item, Use Case Collection und Reference; das Bundle für Vertragsmodelle enthält Preisregeln mit Rate-Bands und Freigabestufen.
- Pro Persona eine eigene Bundle-Datei, so wie der Server sie liefern würde:
  · Bid Manager: eigenes Account-Bundle vollständig; vom fremden Account nur public und das Glossar (internal).
  · Portfolio Lead: Accounts public und internal ohne Personen.
  · Neue Mitarbeitende: Accounts nur public.
  · Alle: alle Portfolio-Bundles.
- 1 Anfrage mit 3 Losen (2 Pflicht, 1 optional), 11 Anforderungen R1–R11 mit messbaren Zielen, Bewertungskriterien mit Gewichten und einer Liste gewünschter Antwort-Bestandteile.
- A als HTML mit den Abschnitten in dieser Reihenfolge: Executive Summary, Bold Commitment, Unser Verständnis Ihrer Lage, Lösung und Vorgehen pro Los, Compliance-Matrix, Team und Wissen, Referenzen (mindestens 3), Kommerzielles Angebot mit Tagessätzen, Location-Mix und Abweichungstabelle, Risikoregister (Top 5), Quellen. Quellenmarken aus mindestens vier Portfolio-Bundles, 2–3 Lücken, Compliance-Zeilen für R1–R11 mit gemischtem Status. Mindestens eine Stelle zitiert absichtlich eine confidential-Quelle, damit die Export-Sperre testbar ist.
- B als Markdown mit Empfehlung, Kundenwissen über die Anfrage hinaus, Stakeholdern, Wettbewerb, Risiken, Preislogik mit nötiger Freigabe, „Darf nicht zum Kunden“, Lücken und Ansprechpartnern.
- C als Markdown, passend zu A und B.
- Zugriffsprotokoll mit erlaubten und gesperrten Einträgen.

TESTEN AM ENDE
- Alle vier Personas wählen und prüfen, dass jede nur sieht, was ihre Mock-Datei liefert. Der Bid Manager des Konkurrenzkunden sieht vom anderen Kunden nur public-Inhalte und das Glossar, nirgends etwas Vertrauliches.
- Umschalten auf Live (`VITE_USE_MOCK=false`): alle Ansichten laufen gegen `http://localhost:8000` ohne Code-Änderung.
- Alle drei Upload-Fehler auslösbar.
- Die Prüfung sperrt den Export von A wegen der vertraulichen Quelle; nach Entfernen der Stelle, „Erneut prüfen“ und Häkchen funktioniert der Download als HTML und PDF.
- Jede ref im Tooltip, in A, B und C hat das Format `bundle:concept-id`.
