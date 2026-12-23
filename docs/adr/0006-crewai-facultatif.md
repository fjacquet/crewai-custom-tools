# ADR 0006: CrewAI facultatif

**Date**: 2026-12-23
**Status**: ACCEPTED
**Amends**: [ADR-0002](0002-universal-monolith.md)

---

## Contexte

Les 119 outils n'importent de CrewAI qu'une classe, `BaseTool`. FinWiz a quitté CrewAI et les
appelle par `tool._run(...)` : la dépendance obligatoire lui imposait une soixantaine de paquets
sans usage (base vectorielle, gRPC, OpenTelemetry).

## Décision

- `core/base_tool.py` renvoie `crewai.tools.BaseTool` si CrewAI est installé, sinon un remplaçant
  Pydantic : `name`, `description`, `args_schema`, `_run`, `run`.
- Seul un CrewAI **absent** déclenche le remplaçant. Un CrewAI installé mais cassé lève son erreur.
- Extras `[crewai]` et `[mcp]`. Le serveur MCP est le seul module qui a besoin de `mcp`.

## Conséquences

- La règle de l'ADR-0002 tient : chaque outil s'importe et s'exécute sans extra. Seule la commande
  `crewai-custom-tools-mcp` en demande un.
- Un agent CrewAI exige la vraie classe. Installer CrewAI suffit, il n'y a rien à configurer.
- La CI exécute la suite dans les deux cas ; un import direct de CrewAI dans un outil la casse.
