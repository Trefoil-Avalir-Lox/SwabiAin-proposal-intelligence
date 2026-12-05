# Zugriffsrichtlinie für die Hackathon-Demo

| Persona | Eigener Account | Fremde Accounts | Portfolios |
|---|---|---|---|
| Delphine Achterberg, Bid Manager Ferrostahl | `public`, `internal`, `confidential` | Alles `public`, zusätzlich `internal` unter `glossary/` | Alle klassifizierten Konzepte |
| Teodoro Landvik, Bid Manager AluTech | `public`, `internal`, `confidential` | Alles `public`, zusätzlich `internal` unter `glossary/` | Alle klassifizierten Konzepte |
| Claudia Mertens, SAP-Portfolioleitung | — | `public` und `internal` außerhalb von `people/` | Alle klassifizierten Konzepte |
| Neue Mitarbeitende ohne Team | — | `public` | Alle klassifizierten Konzepte |

Die Bid Manager brauchen vollständigen Kontext für Angebote ihres Accounts. Öffentliche Inhalte und Glossare liefern beiden Teams den von der Challenge geforderten allgemeinen Kontext. Personenakten, interne Systeme und Prozesse des anderen Accounts bleiben geschützt. Die Portfolioleitung braucht internen Kundenkontext für die fachliche Abstimmung. Kundenpersonenakten und vertrauliche Account-Unterlagen gehen über diese Rolle hinaus. Neue Mitarbeitende erhalten bis zur Teamzuordnung öffentliche Account-Informationen. Das Portfolio-Wissen steht allen Beschäftigten zur Verfügung.

## Durchsetzung

Der Python-Kern entscheidet für REST und MCP anhand von `solution/config/policy.yaml`. Die Account-Zuordnung folgt der Team-ID und der Bundle-Registry. Konzept-Aliase werden vor der Prüfung aufgelöst. Regeln ohne Treffer, unbekannte Personas und ungültige Konzeptdaten führen zur Ablehnung. Die aktive Bundle-Auswahl begrenzt zusätzlich die MCP-Inhaltszugriffe. Der Katalog kann weitere sichtbare Bundles vorschlagen.

Suche und Vorschläge bewerten bereits bereinigte, sichtbare Inhalte. Links, Fußnoten und Quellen zu gesperrten Konzepten werden entfernt. Treffer, Größen und Linklisten basieren auf dem sichtbaren Bestand. Die Klassifikation gewöhnlicher Prosa liegt bei den Bundle-Autoren.

OpenCode startet pro Persona mit eigenem Workspace und eigenem Sitzungsverlauf. Der MCP-Prozess bindet die Identität an `PI_WORKSPACE`. Shell, Web und direkte Dateizugriffe außerhalb des Workspace sind gesperrt. REST lauscht für das simulierte UI-Login auf `127.0.0.1`. Andere lokale Prozesse können REST erreichen. Die Demo setzt deshalb einen vertrauenswürdigen Rechner und Bediener voraus.

## Audit

SQLite speichert Zugriff, Entscheidung und Grund pro Persona. Der UI-Export ist auf die ausgewählte Persona begrenzt. Er enthält freigegebene Konzept-IDs und allgemeine Ablehnungen. Rohabfragen, redigierte Ziele und interne Ablehnungsgründe verbleiben im lokalen Audit.
