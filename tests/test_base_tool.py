"""``core.base_tool`` : la vraie classe si CrewAI est là, un remplaçant sinon."""

import importlib.util
import sys

import pytest
from pydantic import BaseModel, ValidationError

import crewai_custom_tools.core.base_tool as module


@pytest.fixture
def sans_crewai(monkeypatch):
    """Recharge le module comme si CrewAI n'était pas installé, puis le remet en état."""
    monkeypatch.setitem(sys.modules, "crewai", None)
    monkeypatch.setitem(sys.modules, "crewai.tools", None)
    spec = importlib.util.spec_from_file_location("base_tool_sans_crewai", module.__file__)
    copie = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copie)
    return copie.BaseTool


def test_avec_crewai_c_est_sa_classe():
    crewai_tools = pytest.importorskip("crewai.tools")
    assert module.BaseTool is crewai_tools.BaseTool


def test_le_remplacant_tient_le_contrat(sans_crewai):
    class Entree(BaseModel):
        n: int

    class Double(sans_crewai):
        name: str = "double"
        description: str = "double un entier"
        args_schema: type[BaseModel] = Entree

        def _run(self, n: int) -> int:
            return 2 * n

    outil = Double()
    assert outil._run(n=2) == 4
    assert outil.run(n="3") == 6  # validé et converti par le schéma
    with pytest.raises(ValidationError):
        outil.run(n="trois")


def test_un_outil_sans_run_ne_s_instancie_pas(sans_crewai):
    class Vide(sans_crewai):
        name: str = "vide"
        description: str = ""

    with pytest.raises(TypeError):
        Vide()
