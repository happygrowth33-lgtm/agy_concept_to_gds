"""Palantir Foundry-style Concept-to-GDS Ontology for OpenHBF-NPU.

Uses PEP 562 lazy attribute loading so running `python3 -m ontology.<module>`
never triggers `runpy` eager-import warnings.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .engine import OntologyGraph, OntologyValidationError
    from .render import render_snapshot, render_spec_catalog_md, render_tracker_md, render_vcrm_md
    from .vcrm import evaluate_vcrm

__all__ = [
    "OntologyGraph",
    "OntologyValidationError",
    "evaluate_vcrm",
    "render_tracker_md",
    "render_spec_catalog_md",
    "render_vcrm_md",
    "render_snapshot",
]


def __getattr__(name: str) -> Any:
    if name in ("OntologyGraph", "OntologyValidationError"):
        from . import engine

        return getattr(engine, name)
    if name in ("render_tracker_md", "render_spec_catalog_md", "render_vcrm_md", "render_snapshot"):
        from . import render

        return getattr(render, name)
    if name == "evaluate_vcrm":
        from . import vcrm

        return getattr(vcrm, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
