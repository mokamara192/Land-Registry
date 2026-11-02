"""PR2-M4 workflow registry (ADR-0023). Code-defined; see `app.workflow.registry`."""

from __future__ import annotations

from collections.abc import Mapping

from app.workflow.applications import REGISTRATION_APPLICATION
from app.workflow.registry import WorkflowDefinition, build_registry
from app.workflow.transfers import OWNERSHIP_TRANSFER

#: Every workflow the API runs through the registry, keyed by workflow key.
REGISTRY: Mapping[str, WorkflowDefinition] = build_registry(
    (REGISTRATION_APPLICATION, OWNERSHIP_TRANSFER)
)


def workflow(key: str) -> WorkflowDefinition:
    return REGISTRY[key]


__all__ = ["OWNERSHIP_TRANSFER", "REGISTRATION_APPLICATION", "REGISTRY", "workflow"]
