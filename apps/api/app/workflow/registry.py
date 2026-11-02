"""PR2-M4 (ADR-0023): the typed, code-defined workflow registry.

A workflow definition lists its states and its transitions. Each transition names its
action, the states it may start from, the state it leads to, the permissions it needs
(all of them) and whether a reason is required. Definitions are code: nothing here is
read from the database or from settings, and administrators never define transitions
(ADR-0023 A-1 … A-3). Only permitted *values* will become configurable, in a later
increment.

What the registry decides and what it does not:

* It is the single place the services, routers and officer UI read to answer "may this
  action start from this state?" and "which actions can this caller see?".
* It does not replace authorization. Routers still enforce permissions and jurisdiction
  through `app.authz.guards.permission_guard`; services still check versions,
  idempotency, separation of duties and every domain precondition.
* It does not replace the PostgreSQL guards (`sl_application_guard`,
  `sl_ownership_transfers_guard`, ...). They independently refuse any path the database
  does not allow (defence in depth); parity tests keep the two in step.

PROTOTYPE: these states describe a prototype administrative workflow, not Sierra Leone
statutory process. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.services.authorization import Capability


class WorkflowDefinitionError(ValueError):
    """A workflow definition is internally inconsistent (raised at import time)."""


class UnknownTransitionError(KeyError):
    """No transition with this action exists in the workflow."""


@dataclass(frozen=True, slots=True)
class Transition:
    """One code-defined transition (or, with `status_change=False`, a gated action)."""

    action: str
    #: States the action may start from. Empty only for a creating transition.
    sources: tuple[str, ...]
    #: The resulting state. `None` only for an action that changes no status.
    target: str | None
    #: Permissions the actor needs - ALL of them.
    capabilities: tuple[Capability, ...]
    reason_required: bool
    note: str
    #: False for an action that is gated by the state but writes no status (for example
    #: assigning a survey to an application).
    status_change: bool = True

    def permits(self, status: str) -> bool:
        """True when the action may start from `status`."""
        return status in self.sources

    def held_by(self, held: Collection[str]) -> bool:
        """True when every required permission is in `held` (permission names)."""
        return all(c.value in held for c in self.capabilities)


@dataclass(frozen=True, slots=True)
class WorkflowDefinition:
    key: str
    version: int
    #: Audit `resource_type` of the workflow's records.
    resource_type: str
    #: Every state, in display order.
    states: tuple[str, ...]
    terminal_states: tuple[str, ...]
    transitions: Mapping[str, Transition]
    #: The database guard function that enforces the same matrix independently.
    database_guard: str
    #: Officer-UI action names in display order, each mapped to its transition.
    ui_actions: tuple[tuple[str, str], ...] = ()
    #: States before the workflow is under staff control (citizen-editable drafts).
    pre_submission_states: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default=())

    def transition(self, action: str) -> Transition:
        try:
            return self.transitions[action]
        except KeyError:
            raise UnknownTransitionError(f"{self.key}: no transition {action!r}") from None

    def permits(self, action: str, status: str) -> bool:
        return self.transition(action).permits(status)

    def sources(self, action: str) -> tuple[str, ...]:
        return self.transition(action).sources

    def target(self, action: str) -> str:
        target = self.transition(action).target
        if target is None:
            raise WorkflowDefinitionError(f"{self.key}: {action} changes no status")
        return target

    @property
    def active_states(self) -> tuple[str, ...]:
        """States after submission that are not terminal."""
        return tuple(
            s
            for s in self.states
            if s not in self.terminal_states and s not in self.pre_submission_states
        )

    def status_edges(self) -> frozenset[tuple[str, str]]:
        """Every (from, to) status change a transition can make."""
        return frozenset(
            (source, t.target)
            for t in self.transitions.values()
            if t.status_change and t.target is not None
            for source in t.sources
        )

    def allowed_ui_actions(self, status: str, held: Collection[str]) -> list[str]:
        """Officer-UI actions available in `status` to a holder of the `held` permissions.

        Navigation hint only: every action is authorized again on the server.
        """
        return [
            name
            for name, action in self.ui_actions
            if self.permits(action, status) and self.transition(action).held_by(held)
        ]


def _validate(definition: WorkflowDefinition) -> None:
    states = set(definition.states)
    problems: list[str] = []
    if len(states) != len(definition.states):
        problems.append("duplicate state")
    for terminal in definition.terminal_states:
        if terminal not in states:
            problems.append(f"terminal state {terminal} is not a state")
    for state in definition.pre_submission_states:
        if state not in states:
            problems.append(f"pre-submission state {state} is not a state")
    for key, t in definition.transitions.items():
        if key != t.action:
            problems.append(f"transition key {key} != action {t.action}")
        if not t.capabilities:
            problems.append(f"{key}: no permission")
        for source in t.sources:
            if source not in states:
                problems.append(f"{key}: source {source} is not a state")
            if source in definition.terminal_states:
                problems.append(f"{key}: leaves terminal state {source}")
        if t.status_change:
            if t.target is None or t.target not in states:
                problems.append(f"{key}: target {t.target} is not a state")
        elif t.target is not None:
            problems.append(f"{key}: an action without status change has no target")
        if not t.sources and not t.status_change:
            problems.append(f"{key}: a gated action needs source states")
    for name, action in definition.ui_actions:
        if action not in definition.transitions:
            problems.append(f"UI action {name} names unknown transition {action}")
    if problems:
        raise WorkflowDefinitionError(f"{definition.key}: " + "; ".join(problems))


def freeze(definition: WorkflowDefinition) -> WorkflowDefinition:
    """Validate a definition and make its transition table read-only."""
    frozen = WorkflowDefinition(
        key=definition.key,
        version=definition.version,
        resource_type=definition.resource_type,
        states=definition.states,
        terminal_states=definition.terminal_states,
        transitions=MappingProxyType(dict(definition.transitions)),
        database_guard=definition.database_guard,
        ui_actions=definition.ui_actions,
        pre_submission_states=definition.pre_submission_states,
        notes=definition.notes,
    )
    _validate(frozen)
    return frozen


def transitions_of(*items: Transition) -> dict[str, Transition]:
    """Build a transition table keyed by action, refusing duplicates."""
    table: dict[str, Transition] = {}
    for t in items:
        if t.action in table:
            raise WorkflowDefinitionError(f"duplicate transition {t.action}")
        table[t.action] = t
    return table


def build_registry(definitions: Iterable[WorkflowDefinition]) -> Mapping[str, WorkflowDefinition]:
    table: dict[str, WorkflowDefinition] = {}
    for d in definitions:
        if d.key in table:
            raise WorkflowDefinitionError(f"duplicate workflow {d.key}")
        table[d.key] = d
    return MappingProxyType(table)
