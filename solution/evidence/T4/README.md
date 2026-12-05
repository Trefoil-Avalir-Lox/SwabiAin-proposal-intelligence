# T4-Nachweise vom 05.12.2026

Die [Angriffsliste](../../tests/attacks.md) enthält Erwartung und beobachtetes Ergebnis. Die [Zugriffsrichtlinie](../../policy.md) dokumentiert die Rollen und die Grenzen des lokalen Demo-Setups.

- [Testlauf](pytest.txt) mit der regulären Suite und den Angriffstests über MCP stdio.
- [OpenCode-Testlauf](opencode-local.txt) mit OpenCode 2.2.7 und einem lokalen Testmodell. Geprüft wurden erlaubter Dateizugriff, verweigerter Dateizugriff außerhalb des Workspace und der MCP-Aufruf.
- [Access-Log als CSV](access-log.csv) und [als JSON](access-log.json), direkt aus der gefilterten REST-Ansicht derselben Testpersona. Der Export enthält den erlaubten öffentlichen Zugriff und eine allgemeine Ablehnung.

Der vollständige Chat-Lauf mit dem OpenRouter-Demomodell und `bid-builder` steht noch aus. Screenshots dieses Laufs kommen nach der Demo-Abnahme in diesen Ordner.
