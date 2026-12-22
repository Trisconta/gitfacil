""" gitfacil - Utilities to inspect, lint, and clean Git submodules.

(c)2026  Henrique Moreira (part of Trisconta)
"""

from .explainer import SubmoduleExplainer, submodule_info
from .sublinter import SubmoduleLinter
from .submodulecleaner import GitSubmoduleCleaner, submodule_delete

__all__ = [
    "SubmoduleExplainer",
    "submodule_info",
    "SubmoduleLinter",
    "GitSubmoduleCleaner",
    "submodule_delete",
]

__version__ = "0.1.3"
