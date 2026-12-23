"""``BaseTool`` : celui de CrewAI s'il est installé, sinon un remplaçant minimal.

Les outils de ce paquet n'attendent de CrewAI que cette classe. Un projet sans
agents (finwiz) les appelle par ``tool._run(...)`` et n'a pas à installer CrewAI ;
un projet CrewAI reçoit la vraie classe, donc rien ne change pour lui.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from crewai.tools import BaseTool
else:
    try:
        from crewai.tools import BaseTool
    except ModuleNotFoundError as exc:
        # Un CrewAI installé mais cassé doit se voir, pas être remplacé en silence.
        if exc.name is None or exc.name.split(".")[0] != "crewai":
            raise

        class BaseTool(BaseModel, ABC):
            """Le contrat commun : ``name``, ``description``, ``args_schema``, ``_run``."""

            model_config = ConfigDict(arbitrary_types_allowed=True)

            name: str
            description: str
            args_schema: type[BaseModel] | None = None

            @abstractmethod
            def _run(self, *args: Any, **kwargs: Any) -> Any:
                """Exécute l'outil."""

            def run(self, *args: Any, **kwargs: Any) -> Any:
                """Valide les arguments nommés contre ``args_schema``, puis exécute."""
                if kwargs and self.args_schema is not None:
                    kwargs = self.args_schema.model_validate(kwargs).model_dump()
                return self._run(*args, **kwargs)

            def _generate_description(self) -> None:
                """CrewAI ajoute ici le schéma à la description, pour l'agent ; sans agent, rien à faire."""


__all__ = ["BaseTool"]
