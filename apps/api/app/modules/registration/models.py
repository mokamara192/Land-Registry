"""Closed registration commands and explicit private response allowlists."""

from datetime import datetime
from fractions import Fraction
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Version = Annotated[str, Field(strict=True, pattern=r"^(0|[1-9][0-9]{0,18})$")]
PositiveInteger = Annotated[str, Field(strict=True, pattern=r"^[1-9][0-9]{0,17}$")]
State = Literal[
    "DRAFT",
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_REQUIRED",
    "SURVEY_COMPLETED",
    "DOCUMENT_VERIFICATION",
    "PUBLIC_NOTICE",
    "OBJECTION_RECEIVED",
    "CORRECTION_REQUIRED",
    "AWAITING_APPROVAL",
    "APPROVED",
    "REGISTERED",
    "REJECTED",
    "CANCELLED",
    "SUSPENDED",
]


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Holder(Closed):
    partyId: UUID
    partyVersionId: UUID
    capacityCode: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
    fractionNumerator: PositiveInteger | None = None
    fractionDenominator: PositiveInteger | None = None


class Right(Closed):
    rightId: UUID
    rightKind: Literal["OWNERSHIP", "LEASE", "OTHER_VALIDATED_RIGHT"]
    tenureTypeId: UUID
    interestModel: Literal["SOLE", "FRACTIONAL", "UNDIVIDED", "COLLECTIVE"]
    holders: Annotated[list[Holder], Field(min_length=1, max_length=32)]

    @model_validator(mode="after")
    def exact_holders(self):
        if len({(h.partyId, h.capacityCode) for h in self.holders}) != len(self.holders):
            raise ValueError("Duplicate holder/capacity")
        if self.interestModel == "SOLE" and len(self.holders) != 1:
            raise ValueError("Sole model requires one holder")
        if self.interestModel == "FRACTIONAL":
            if any(
                h.fractionNumerator is None or h.fractionDenominator is None for h in self.holders
            ):
                raise ValueError("Exact fractions required")
            fractions = [
                Fraction(int(h.fractionNumerator), int(h.fractionDenominator)) for h in self.holders
            ]
            if any(f > 1 for f in fractions) or sum(fractions) != 1:
                raise ValueError("Fractions must form a complete right set")
        elif any(
            h.fractionNumerator is not None or h.fractionDenominator is not None
            for h in self.holders
        ):
            raise ValueError("Fractions do not apply to this model")
        return self


class Submission(Closed):
    rights: Annotated[list[Right], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def unique_rights(self):
        if len({r.rightId for r in self.rights}) != len(self.rights):
            raise ValueError("Duplicate right reference")
        return self


class CommandBase(Closed):
    operationId: UUID
    expectedVersion: Version
    manifestId: UUID


class CreateApplication(CommandBase):
    expectedVersion: Literal["0"] = "0"
    caseId: UUID
    parcelId: UUID
    applicantUserId: UUID
    policyVersionId: UUID
    expectedParcelVersion: Version
    details: Submission


class Transition(CommandBase):
    action: Literal[
        "SUBMIT",
        "VERIFY_DOCUMENTS",
        "REQUEST_CORRECTION",
        "READY_FOR_APPROVAL",
        "APPROVE",
        "REGISTER",
        "REJECT",
        "WITHDRAW",
        "SUSPEND",
        "RESUME",
    ]


class Revise(CommandBase):
    action: Literal["REVISE"]
    details: Submission


class AssignReviewer(CommandBase):
    action: Literal["ASSIGN_REVIEWER"]
    reviewerId: UUID


class AssignSurvey(CommandBase):
    action: Literal["ASSIGN_SURVEY"]
    surveyorId: UUID


class AcceptSurvey(CommandBase):
    action: Literal["ACCEPT_SURVEY"]
    surveyVersionId: UUID
    proposalId: UUID


class PublishNotice(CommandBase):
    action: Literal["PUBLISH_NOTICE"]
    documentVersionId: UUID


class RecordObjection(CommandBase):
    action: Literal["RECORD_OBJECTION"]
    partyId: UUID


class ResolveObjection(CommandBase):
    action: Literal["RESOLVE_OBJECTION"]
    objectionId: UUID
    outcome: Literal["CLEARED", "CORRECTION_REQUIRED"]


Command = Annotated[
    Transition
    | Revise
    | AssignReviewer
    | AssignSurvey
    | AcceptSurvey
    | PublishNotice
    | RecordObjection
    | ResolveObjection,
    Field(discriminator="action"),
]


class Summary(Closed):
    caseId: UUID
    reference: str
    state: State
    version: Version
    parcelId: UUID
    applicationVersionId: UUID
    surveyId: UUID | None
    noticeId: UUID | None
    officialNumber: str | None
    recordState: Literal["PROVISIONAL", "REGISTERED", "RETIRED", "INCIDENT_HELD"]
    legalEffect: Literal["NOT_RECORDED", "OPERATIVE", "PENDING_EFFECT"]
    proofStatus: Literal["NOT_REQUESTED", "PENDING_PREPARATION"]
    certificateStatus: Literal["NOT_PREPARED"]
    syntheticOnly: Literal[True]
    objectionId: UUID | None = None


class SubmissionVersion(Closed):
    versionId: UUID
    revision: Version
    details: Submission
    submittedAt: datetime | None


class ObjectionReference(Closed):
    id: UUID
    outcome: Literal["CLEARED", "CORRECTION_REQUIRED"] | None


class Detail(Summary):
    submission: SubmissionVersion
    recentObjections: list[ObjectionReference]


class CasePage(Closed):
    items: list[Summary]
    hasMore: bool
    nextCursor: UUID | None


class HistoryItem(Closed):
    version: Version
    fromState: State | None
    toState: State
    action: str
    recordedAt: datetime


class HistoryPage(Closed):
    items: list[HistoryItem]
    hasMore: bool


class Envelope[T](BaseModel):
    success: Literal[True]
    data: T
    correlationId: UUID
