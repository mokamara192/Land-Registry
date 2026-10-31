"""Synthetic PR2-M1 organizations and staff assignments (ADR-0018/0019).

EVERYTHING HERE IS SYNTHETIC. The organizations are prototype stand-ins, not real Sierra
Leone institutions; the usernames are the synthetic Keycloak users created by the
provisioner (`infrastructure/docker/keycloak/provision/desired_state.py`). Which real
office may exercise which power: LEGAL VALIDATION REQUIRED.

The two lists must stay in step with the provisioner: a staff assignment for a username
the provisioner does not create is reported by the identity seed and skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field

NATIONAL_REGISTRY = "SLP-NR"
DLO_WAU = "SLP-DLO-WAU"
DLO_WAR = "SLP-DLO-WAR"


@dataclass(frozen=True)
class OrganizationSpec:
    code: str
    name: str
    organization_type: str
    district_code: str | None = None
    parent_code: str | None = None


ORGANIZATIONS: tuple[OrganizationSpec, ...] = (
    OrganizationSpec(
        NATIONAL_REGISTRY,
        "SL-DLRBVP Prototype National Registry (synthetic)",
        "NATIONAL_REGISTRY",
    ),
    OrganizationSpec(
        DLO_WAU,
        "Prototype District Land Office, Western Area Urban (synthetic)",
        "DISTRICT_LAND_OFFICE",
        district_code="WAU",
        parent_code=NATIONAL_REGISTRY,
    ),
    OrganizationSpec(
        DLO_WAR,
        "Prototype District Land Office, Western Area Rural (synthetic)",
        "DISTRICT_LAND_OFFICE",
        district_code="WAR",
        parent_code=NATIONAL_REGISTRY,
    ),
)

#: Grants that make a land officer a registrar (final approval powers).
REGISTRAR_GRANTS: tuple[str, ...] = (
    "application:approve",
    "parcel:register",
    "ownership:register",
    "transfer:approve",
    # PR2-M2 rights register (grant-only; maker-checker arrives with PR2-M4)
    "right:register",
    "right:end",
    "restriction:apply",
)


#: PR2-M3 survey QA grants (surveyor role ceiling; ADR-0022 C-3).
QA_SURVEYOR_GRANTS: tuple[str, ...] = ("survey:qa_review", "survey:qa_return", "survey:certify")

#: PR2-M3 controlled GIS export (grant-only, land officer / district officer ceiling).
GIS_EXPORT_GRANTS: tuple[str, ...] = ("gis:export",)


@dataclass(frozen=True)
class Assignment:
    """One membership of a synthetic user. `scopes` are ("NATIONAL",) or district codes."""

    organization_code: str
    role: str
    scopes: tuple[str, ...]
    grants: tuple[str, ...] = ()


@dataclass(frozen=True)
class StaffSpec:
    username: str
    assignments: tuple[Assignment, ...] = field(default=())


STAFF: tuple[StaffSpec, ...] = (
    # PR1 users keep their PR1 reach, so the PR1 scenarios still run.
    StaffSpec(
        "fatmata.officer",
        (
            Assignment(DLO_WAU, "land_officer", ("WAU",), REGISTRAR_GRANTS),
            Assignment(DLO_WAR, "land_officer", ("WAR",), REGISTRAR_GRANTS),
        ),
    ),
    StaffSpec("saidu.district", (Assignment(DLO_WAU, "district_admin", ("WAU",)),)),
    StaffSpec(
        "musa.surveyor",
        (
            Assignment(DLO_WAU, "surveyor", ("WAU",)),
            Assignment(DLO_WAR, "surveyor", ("WAR",)),
        ),
    ),
    StaffSpec("admin.national", (Assignment(NATIONAL_REGISTRY, "national_admin", ("NATIONAL",)),)),
    # PR2-M1 users that prove jurisdiction, granular permissions and (later) maker-checker.
    StaffSpec("officer.wau", (Assignment(DLO_WAU, "land_officer", ("WAU",)),)),
    # PR2-M3: registrar.wau also holds the controlled GIS export grant (matrix §3.3, G·J).
    StaffSpec(
        "registrar.wau",
        (Assignment(DLO_WAU, "land_officer", ("WAU",), REGISTRAR_GRANTS + GIS_EXPORT_GRANTS),),
    ),
    StaffSpec("officer.war", (Assignment(DLO_WAR, "land_officer", ("WAR",), REGISTRAR_GRANTS),)),
    StaffSpec("district.war", (Assignment(DLO_WAR, "district_admin", ("WAR",)),)),
    # PR2-M3: these two are the synthetic QA surveyors of their district. musa.surveyor
    # (the PR1 capturer) holds no QA grant, so a PR1 survey is always QA'd by another user.
    StaffSpec("surveyor.wau", (Assignment(DLO_WAU, "surveyor", ("WAU",), QA_SURVEYOR_GRANTS),)),
    StaffSpec("surveyor.war", (Assignment(DLO_WAR, "surveyor", ("WAR",), QA_SURVEYOR_GRANTS),)),
    StaffSpec(
        "lfc.audit",
        (
            Assignment(
                DLO_WAU,
                "legal_finance_compliance",
                ("WAU",),
                (
                    "audit:read",
                    "report:read",
                    "compliance:review",
                    # PR2-M2: read the register; record and release restrictions
                    "group:view",
                    "right:view",
                    "restriction:view",
                    "restriction:manage",
                ),
            ),
        ),
    ),
    StaffSpec(
        "lfc.finance",
        (
            Assignment(
                DLO_WAU,
                "legal_finance_compliance",
                ("WAU",),
                ("fee:assess", "payment:verify", "receipt:manage"),
            ),
        ),
    ),
    StaffSpec("admin.checker", (Assignment(NATIONAL_REGISTRY, "national_admin", ("NATIONAL",)),)),
)
