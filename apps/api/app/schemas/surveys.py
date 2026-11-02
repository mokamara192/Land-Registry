"""PR1-M5 surveyor-only request and minimized response contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.gis import SYNTHETIC_NOTICE, GeometryValidationResponse, SurveyPointResponse


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class AssignedSurveyQaFeedback(_Response):
    """PR2-M3 C-7: the authoritative QA return that opened this revision (minimised).

    Built from the RETURNED `survey_qa_reviews` row, never from free text. Reviewer
    identity, reviewer comment, review time and the QA checks are deliberately absent.
    """

    status: Literal["QA_RETURNED"]
    revision: int = Field(description="The revision that QA returned (final, never edited).")
    reason: str = Field(description="The reason shared with the surveyor.")


class AssignedSurveyResponse(_Response):
    id: UUID
    survey_purpose: str = Field(alias="surveyPurpose")
    status: str
    version: int
    capture_method: str = Field(alias="captureMethod")
    horizontal_accuracy_target_m: float | None = Field(alias="horizontalAccuracyTargetM")
    assignment_instructions: str | None = Field(alias="assignmentInstructions")
    point_count: int = Field(alias="pointCount")
    updated_at: datetime = Field(alias="updatedAt")
    qa_feedback: AssignedSurveyQaFeedback | None = Field(default=None, alias="qaFeedback")
    notice: str = SYNTHETIC_NOTICE


class AssignedSurveyListResponse(_Response):
    items: list[AssignedSurveyResponse]


class PointSyncInput(_Request):
    client_point_uuid: UUID = Field(alias="clientPointUuid")
    sequence: int = Field(ge=1, le=10_000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_m: float | None = Field(default=None, alias="altitudeM", ge=-500, le=9000)
    horizontal_accuracy_m: float | None = Field(
        default=None, alias="horizontalAccuracyM", ge=0, le=10_000
    )
    vertical_accuracy_m: float | None = Field(
        default=None, alias="verticalAccuracyM", ge=0, le=10_000
    )
    captured_at: datetime = Field(alias="capturedAt")
    source: str | None = Field(default=None, max_length=200)


class SurveySyncRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    points: list[PointSyncInput] = Field(min_length=1, max_length=500)


class SurveySyncResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    status: str
    version: int
    points: list[SurveyPointResponse]
    replayed: bool


class SurveySubmitRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)


class SurveySubmitResponse(_Response):
    id: UUID
    status: str
    version: int
    submitted_at: datetime = Field(alias="submittedAt")
    validation: GeometryValidationResponse
    replayed: bool


class SurveyPhotoResponse(_Response):
    id: UUID
    content_type: str = Field(alias="contentType")
    size_bytes: int = Field(alias="sizeBytes")
    sha256: str
    uploaded_at: datetime = Field(alias="uploadedAt")
    survey_version: int = Field(alias="surveyVersion")
    replayed: bool
