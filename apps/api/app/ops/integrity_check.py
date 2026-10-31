"""Release data-integrity check: impossible states in the registry (PR1-M10 §54).

    python -m app.ops.integrity_check [--json PATH] [--database-url URL]

Every check is one read-only SQL query that returns the rows violating an
invariant. The database already enforces most of these with constraints and
triggers; this tool proves the *combined* state is coherent across tables,
which no single constraint can (for example "an ISSUED certificate represents
the parcel's current ownership state").

Exit code 0 when no check finds a violation, 1 otherwise, 2 on a usage or
connection error. Output lists counts and at most five sample ids per check:
ids and references only, never personal data.

PROTOTYPE: synthetic data. A clean run proves internal consistency of the
prototype records, not legal validity of anything. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

#: (name, invariant, query). Each query selects one text column `ref` per
#: violating row; an empty result means the invariant holds.
CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "registered_parcel_without_current_owner",
        "Every REGISTERED parcel has at least one current ownership interest.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND NOT EXISTS (SELECT 1 FROM ownership_interests o
                            WHERE o.parcel_id = p.id AND o.is_current)
        """,
    ),
    (
        "registered_parcel_without_approved_decision",
        "Every REGISTERED parcel was registered by exactly one APPROVED registration decision.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND (SELECT count(*) FROM registration_decisions d
                 WHERE d.parcel_id = p.id AND d.decision = 'APPROVED') <> 1
        """,
    ),
    (
        "more_than_one_current_sole_owner",
        "A parcel has at most one current FREEHOLD_SOLE interest.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN ownership_interests o ON o.parcel_id = p.id
                                    AND o.is_current AND o.interest_type = 'FREEHOLD_SOLE'
         GROUP BY p.parcel_ref HAVING count(*) > 1
        """,
    ),
    (
        "current_shares_exceed_whole",
        "Current ownership shares of a parcel never add up to more than the whole.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN ownership_interests o ON o.parcel_id = p.id AND o.is_current
         GROUP BY p.parcel_ref
        HAVING sum(o.share_numerator::numeric / o.share_denominator) > 1.000001
        """,
    ),
    (
        "ended_interest_marked_current",
        "A current interest carries no end date, close time or closing transfer.",
        """
        SELECT o.id::text AS ref FROM ownership_interests o
         WHERE o.is_current
           AND (o.end_date IS NOT NULL OR o.closed_at IS NOT NULL
                OR o.closed_by_transfer_id IS NOT NULL)
        """,
    ),
    (
        "interest_without_history",
        "Every ownership interest has at least one ownership_history row.",
        """
        SELECT o.id::text AS ref FROM ownership_interests o
         WHERE NOT EXISTS (SELECT 1 FROM ownership_history h
                            WHERE h.ownership_interest_id = o.id)
        """,
    ),
    (
        "certificate_without_artefact_hash",
        "Every certificate past PREPARING has a stored PDF object and its SHA-256.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status IN ('PENDING_ANCHOR', 'ISSUED', 'REVOKED', 'SUPERSEDED')
           AND (c.pdf_sha256 IS NULL OR c.pdf_object_key IS NULL OR c.pdf_size_bytes IS NULL)
        """,
    ),
    (
        "issued_certificate_without_anchored_commitment",
        "An ISSUED (VALID) certificate has an ANCHORED ledger ISSUE commitment.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED')
           AND NOT EXISTS (SELECT 1 FROM certificate_ledger_events e
                            WHERE e.certificate_id = c.id AND e.event_kind = 'ISSUE'
                              AND e.status = 'ANCHORED')
        """,
    ),
    (
        "issued_certificate_on_unanchored_registration",
        "A certificate is only ever issued on an ANCHORED registration.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN registration_anchors a ON a.id = c.registration_anchor_id
         WHERE c.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED') AND a.status <> 'ANCHORED'
        """,
    ),
    (
        "certificate_on_unregistered_parcel",
        "Certificates exist only for REGISTERED parcels.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN parcels p ON p.id = c.parcel_id
         WHERE p.status <> 'REGISTERED'
        """,
    ),
    (
        "more_than_one_live_certificate",
        "A parcel has at most one live (PREPARING/PENDING_ANCHOR/ISSUED) certificate.",
        """
        SELECT p.parcel_ref AS ref FROM certificates c JOIN parcels p ON p.id = c.parcel_id
         WHERE c.status IN ('PREPARING', 'PENDING_ANCHOR', 'ISSUED')
         GROUP BY p.parcel_ref HAVING count(*) > 1
        """,
    ),
    (
        "issued_certificate_not_current_ownership",
        "An ISSUED certificate represents the parcel's CURRENT ownership state.",
        """
        WITH state AS (
            SELECT p.id AS parcel_id,
                   COALESCE(
                       (SELECT t.to_ownership_state_ref FROM ownership_transfers t
                         WHERE t.parcel_id = p.id AND t.status = 'APPROVED'
                         ORDER BY t.approved_at DESC, t.id DESC LIMIT 1),
                       (SELECT 'osr:v1:' || d.id::text FROM registration_decisions d
                         WHERE d.parcel_id = p.id AND d.decision = 'APPROVED')
                   ) AS current_ref
              FROM parcels p WHERE p.status = 'REGISTERED'
        )
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN state s ON s.parcel_id = c.parcel_id
         WHERE c.status = 'ISSUED' AND c.ownership_state_ref IS DISTINCT FROM s.current_ref
        """,
    ),
    (
        "superseded_certificate_without_approved_transfer",
        "A SUPERSEDED certificate was superseded by an APPROVED transfer naming it.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status = 'SUPERSEDED'
           AND NOT EXISTS (SELECT 1 FROM ownership_transfers t
                            WHERE t.superseded_certificate_id = c.id AND t.status = 'APPROVED')
        """,
    ),
    (
        "transfer_left_previous_certificate_live",
        "An APPROVED transfer leaves the certificate it superseded SUPERSEDED.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          JOIN certificates c ON c.id = t.superseded_certificate_id
         WHERE t.status = 'APPROVED' AND c.status <> 'SUPERSEDED'
        """,
    ),
    (
        "replacement_link_inconsistent",
        "A replacement certificate and the certificate it supersedes point at each other.",
        """
        SELECT n.certificate_number AS ref FROM certificates n
          JOIN certificates o ON o.id = n.supersedes_certificate_id
         WHERE n.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED')
           AND o.superseded_by_certificate_id IS DISTINCT FROM n.id
        """,
    ),
    (
        "approved_transfer_without_new_ownership",
        "An APPROVED transfer opened the transferee's interest, sourced from that transfer.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          LEFT JOIN ownership_interests n ON n.id = t.to_interest_id
         WHERE t.status = 'APPROVED'
           AND (n.id IS NULL OR n.transfer_id IS DISTINCT FROM t.id
                OR n.person_id IS DISTINCT FROM t.to_person_id OR n.parcel_id <> t.parcel_id)
        """,
    ),
    (
        "approved_transfer_previous_interest_still_open",
        "An APPROVED transfer closed the transferor's interest historically (closed by it).",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          JOIN ownership_interests f ON f.id = t.from_interest_id
         WHERE t.status = 'APPROVED'
           AND (f.is_current OR f.closed_by_transfer_id IS DISTINCT FROM t.id
                OR f.end_reason IS DISTINCT FROM 'TRANSFER')
        """,
    ),
    (
        "current_owner_differs_from_latest_transfer",
        "After the latest APPROVED transfer of a parcel, its transferee interest is current.",
        """
        SELECT t.transfer_ref AS ref
          FROM (SELECT DISTINCT ON (parcel_id) * FROM ownership_transfers
                 WHERE status = 'APPROVED' ORDER BY parcel_id, approved_at DESC, id DESC) t
          JOIN ownership_interests n ON n.id = t.to_interest_id
         WHERE NOT n.is_current
        """,
    ),
    (
        "approved_transfer_without_anchor_record",
        "Every APPROVED transfer has a transfer anchor (its ledger delivery record).",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
         WHERE t.status = 'APPROVED'
           AND NOT EXISTS (SELECT 1 FROM transfer_anchors a WHERE a.transfer_id = t.id)
        """,
    ),
    (
        "parcel_ledger_status_disagrees_with_anchor",
        "parcels.ledger_status mirrors its registration anchor status.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN registration_anchors a ON a.parcel_id = p.id
         WHERE p.ledger_status IS DISTINCT FROM a.status
        """,
    ),
    (
        "anchored_registration_without_attempt",
        "An ANCHORED registration has at least one recorded ledger attempt.",
        """
        SELECT a.anchor_key AS ref FROM registration_anchors a
         WHERE a.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b WHERE b.anchor_id = a.id)
        """,
    ),
    (
        "anchored_certificate_commitment_without_attempt",
        "An ANCHORED certificate commitment has at least one recorded ledger attempt.",
        """
        SELECT e.ledger_key || ':' || e.event_kind AS ref FROM certificate_ledger_events e
         WHERE e.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b
                            WHERE b.certificate_event_id = e.id)
        """,
    ),
    (
        "anchored_transfer_without_attempt",
        "An ANCHORED transfer anchor has at least one recorded ledger attempt.",
        """
        SELECT a.anchor_key AS ref FROM transfer_anchors a
         WHERE a.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b
                            WHERE b.transfer_anchor_id = a.id)
        """,
    ),
    (
        "attempt_with_wrong_subject_count",
        "Every ledger attempt belongs to exactly one subject.",
        """
        SELECT b.id::text AS ref FROM blockchain_transactions b
         WHERE num_nonnulls(b.anchor_id, b.certificate_event_id, b.transfer_anchor_id) <> 1
        """,
    ),
    (
        "registered_application_without_parcel",
        "A REGISTERED application links the parcel its approved decision created.",
        """
        SELECT a.reference_no AS ref FROM registration_applications a
          LEFT JOIN registration_decisions d ON d.application_id = a.id AND d.decision = 'APPROVED'
         WHERE a.status = 'REGISTERED'
           AND (d.id IS NULL OR a.registered_parcel_id IS DISTINCT FROM d.parcel_id)
        """,
    ),
    (
        "invalid_or_empty_registered_geometry",
        "Every REGISTERED parcel geometry is valid, non-empty EPSG:4326.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND (NOT ST_IsValid(p.geometry) OR ST_IsEmpty(p.geometry) OR ST_SRID(p.geometry) <> 4326)
        """,
    ),
    (
        "overlapping_registered_parcels",
        "No two REGISTERED parcels share interior area (touching is allowed).",
        """
        SELECT a.parcel_ref || ' x ' || b.parcel_ref AS ref
          FROM parcels a JOIN parcels b
            ON a.id < b.id AND a.geometry && b.geometry
         WHERE a.status = 'REGISTERED' AND b.status = 'REGISTERED'
           AND ST_Relate(a.geometry, b.geometry, 'T********')
        """,
    ),
    (
        "api_registration_without_audit",
        "Every API-made registration has its REGISTRATION_APPROVED audit event.",
        """
        SELECT a.reference_no AS ref FROM registration_applications a
          JOIN parcels p ON p.id = a.registered_parcel_id
         WHERE a.status = 'REGISTERED' AND p.data_origin <> 'SYNTHETIC_SEED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'REGISTRATION_APPROVED'
                              AND e.application_id = a.id AND e.outcome = 'SUCCESS')
        """,
    ),
    (
        "approved_transfer_without_audit",
        "Every APPROVED transfer has its TRANSFER_APPROVED audit event.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
         WHERE t.status = 'APPROVED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'TRANSFER_APPROVED' AND e.resource_id = t.id
                              AND e.outcome = 'SUCCESS')
        """,
    ),
    (
        "revoked_certificate_without_audit",
        "Every REVOKED certificate has its CERTIFICATE_REVOKED audit event.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status = 'REVOKED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'CERTIFICATE_REVOKED' AND e.resource_id = c.id)
        """,
    ),
)

#: PR2-M2 rights-register invariants (ADR-0021 Option A). Reported, never repaired:
#: `app.ops.land_rights_reconcile` only ever adds a missing PR1 link, and only on request.
LAND_RIGHTS_CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "ownership_interest_without_land_right",
        "Every PR1 ownership interest has a linked OWNERSHIP land right.",
        """
        SELECT o.id::text AS ref FROM ownership_interests o
         WHERE NOT EXISTS (SELECT 1 FROM land_rights r
                            WHERE r.source_ownership_interest_id = o.id)
        """,
    ),
    (
        "ownership_right_without_pr1_source",
        "Every OWNERSHIP land right links an existing PR1 ownership interest.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          LEFT JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
         WHERE r.right_type_code = 'OWNERSHIP' AND o.id IS NULL
        """,
    ),
    (
        "duplicate_ownership_right_link",
        "No PR1 ownership interest is linked by more than one land right.",
        """
        SELECT r.source_ownership_interest_id::text AS ref FROM land_rights r
         WHERE r.source_ownership_interest_id IS NOT NULL
         GROUP BY r.source_ownership_interest_id HAVING count(*) > 1
        """,
    ),
    (
        "ownership_right_parcel_mismatch",
        "A linked OWNERSHIP right is on the same parcel as its PR1 interest.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
         WHERE r.parcel_id IS DISTINCT FROM o.parcel_id
        """,
    ),
    (
        "ownership_right_holder_mismatch",
        "A linked OWNERSHIP right has the same holder and holder type as its PR1 interest.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
         WHERE r.person_id IS DISTINCT FROM o.person_id
            OR r.institution_id IS DISTINCT FROM o.institution_id
            OR r.landholding_group_id IS NOT NULL
            OR r.holder_type IS DISTINCT FROM
               (CASE WHEN o.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END)
        """,
    ),
    (
        "ownership_right_status_mismatch",
        "A linked OWNERSHIP right is ACTIVE exactly while its PR1 interest is current, with "
        "the same start and end dates.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
         WHERE (r.status = 'ACTIVE') IS DISTINCT FROM o.is_current
            OR r.status = 'RELEASED'
            OR r.effective_from IS DISTINCT FROM o.start_date
            OR r.effective_to IS DISTINCT FROM o.end_date
        """,
    ),
    (
        "ownership_right_share_mismatch",
        "A linked OWNERSHIP right carries the PR1 interest type and share unchanged.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
         WHERE r.share_numerator IS DISTINCT FROM o.share_numerator
            OR r.share_denominator IS DISTINCT FROM o.share_denominator
            OR r.pr1_interest_type IS DISTINCT FROM o.interest_type
        """,
    ),
    (
        "invalid_holder_type_combination",
        "Every land right has exactly the holder its right type allows.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN right_types t ON t.code = r.right_type_code
         WHERE NOT (
                (r.holder_type IS NULL
                    AND num_nonnulls(r.person_id, r.institution_id, r.landholding_group_id) = 0)
             OR (r.holder_type = 'PERSON' AND r.person_id IS NOT NULL
                    AND num_nonnulls(r.institution_id, r.landholding_group_id) = 0)
             OR (r.holder_type = 'INSTITUTION' AND r.institution_id IS NOT NULL
                    AND num_nonnulls(r.person_id, r.landholding_group_id) = 0)
             OR (r.holder_type = 'LANDHOLDING_GROUP' AND r.landholding_group_id IS NOT NULL
                    AND num_nonnulls(r.person_id, r.institution_id) = 0))
            OR (t.holder_rule = 'PARTY' AND r.holder_type NOT IN ('PERSON', 'INSTITUTION'))
            OR (t.holder_rule = 'PARTY' AND r.holder_type IS NULL)
            OR (t.holder_rule = 'GROUP' AND r.holder_type IS DISTINCT FROM 'LANDHOLDING_GROUP')
            OR (t.holder_rule = 'ANY' AND r.holder_type IS NULL)
        """,
    ),
    (
        "land_right_without_created_event",
        "Every land right has exactly one CREATED history event.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
         WHERE (SELECT count(*) FROM land_right_events e
                 WHERE e.land_right_id = r.id AND e.event_type = 'CREATED') <> 1
        """,
    ),
    (
        "ended_right_without_end_event",
        "Every ENDED or RELEASED land right has exactly one matching end event, and an ACTIVE "
        "right has none.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
         WHERE (SELECT count(*) FROM land_right_events e
                 WHERE e.land_right_id = r.id AND e.event_type IN ('ENDED', 'RELEASED'))
               <> CASE WHEN r.status = 'ACTIVE' THEN 0 ELSE 1 END
        """,
    ),
    (
        "restriction_invalid_relation",
        "Every restriction has its details on the same parcel; details belong only to "
        "restrictions; a named affected right is a non-restriction on the same parcel.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
          JOIN right_types t ON t.code = r.right_type_code
          LEFT JOIN restriction_details d ON d.land_right_id = r.id
          LEFT JOIN land_rights a ON a.id = d.affected_right_id
          LEFT JOIN right_types at ON at.code = a.right_type_code
         WHERE (t.is_restriction AND d.land_right_id IS NULL)
            OR (NOT t.is_restriction AND d.land_right_id IS NOT NULL)
            OR (d.land_right_id IS NOT NULL AND d.parcel_id IS DISTINCT FROM r.parcel_id)
            OR (d.affected_right_id IS NOT NULL
                AND (a.parcel_id IS DISTINCT FROM r.parcel_id OR at.is_restriction))
            OR (d.land_right_id IS NOT NULL AND d.enforcement <> 'RECORDED_ONLY')
        """,
    ),
    (
        "more_than_one_active_primary_representative",
        "A landholding group has at most one ACTIVE PRIMARY representative.",
        """
        SELECT g.group_ref AS ref FROM landholding_groups g
          JOIN landholding_group_representatives x ON x.group_id = g.id
         WHERE x.status = 'ACTIVE' AND x.representative_category = 'PRIMARY'
         GROUP BY g.group_ref HAVING count(*) > 1
        """,
    ),
    (
        "duplicate_active_group_member",
        "A person is an ACTIVE member of a landholding group at most once.",
        """
        SELECT g.group_ref || ':' || m.person_id::text AS ref FROM landholding_group_members m
          JOIN landholding_groups g ON g.id = m.group_id
         WHERE m.status = 'ACTIVE'
         GROUP BY g.group_ref, m.person_id HAVING count(*) > 1
        """,
    ),
    (
        "register_entry_without_audit",
        "Every rights-register entry and every landholding group has its creation audit event.",
        """
        SELECT r.right_ref AS ref FROM land_rights r
         WHERE r.origin = 'RIGHTS_REGISTER'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.resource_id = r.id AND e.outcome = 'SUCCESS'
                              AND e.action IN ('LAND_RIGHT_CREATED', 'RESTRICTION_RECORDED'))
        UNION ALL
        SELECT g.group_ref AS ref FROM landholding_groups g
         WHERE NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.resource_id = g.id AND e.outcome = 'SUCCESS'
                              AND e.action = 'LANDHOLDING_GROUP_CREATED')
        """,
    ),
)

#: PR2-M3 survey QA gate and registered-parcel protection (ADR-0022 C-2..C-5).
SURVEY_QA_CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "accepted_survey_without_qa_basis",
        "Every ACCEPTED survey has an APPROVED QA review of its capture revision or a "
        "PR1_PRE_QA marker.",
        """
        SELECT s.id::text AS ref FROM surveys s
         WHERE s.status = 'ACCEPTED'
           AND NOT EXISTS (SELECT 1 FROM survey_qa_reviews q
                            WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                              AND q.survey_capture_version = s.capture_version)
           AND NOT EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                            WHERE l.survey_id = s.id)
           -- PR2-M3 (0016): a separate legacy QA approval of the current capture version.
           AND NOT EXISTS (SELECT 1 FROM survey_legacy_qa_reviews g
                            WHERE g.survey_id = s.id AND g.decision = 'APPROVED'
                              AND g.survey_capture_version = s.capture_version)
        """,
    ),
    (
        "qa_review_by_assigned_surveyor",
        "No QA review was made by the survey's assigned surveyor (SoD-2).",
        """
        SELECT q.id::text AS ref FROM survey_qa_reviews q
          JOIN surveys s ON s.id = q.survey_id
         WHERE q.reviewed_by_subject = s.assigned_surveyor_subject
        """,
    ),
    (
        "qa_state_without_qa_review",
        "Every QA_APPROVED / QA_RETURNED survey has the matching QA review.",
        """
        SELECT s.id::text AS ref FROM surveys s
         WHERE s.status IN ('QA_APPROVED', 'QA_RETURNED')
           AND NOT EXISTS (
               SELECT 1 FROM survey_qa_reviews q
                WHERE q.survey_id = s.id AND q.survey_capture_version = s.capture_version
                  AND q.decision = CASE s.status WHEN 'QA_APPROVED' THEN 'APPROVED'
                                                 ELSE 'RETURNED' END)
        """,
    ),
    (
        "qa_returned_without_successor",
        "Every survey returned from QA has an open successor revision.",
        """
        SELECT q.id::text AS ref FROM survey_qa_reviews q
          LEFT JOIN surveys n ON n.id = q.successor_survey_id
         WHERE q.decision = 'RETURNED'
           AND (n.id IS NULL OR n.supersedes_survey_id <> q.survey_id)
        """,
    ),
    (
        "pr1_pre_qa_failing_legacy_test",
        "Every PR1_PRE_QA marker passes L-1..L-4 against the recorded 0015 cut-over.",
        """
        SELECT l.survey_id::text AS ref FROM survey_legacy_qa_classifications l
          JOIN surveys s ON s.id = l.survey_id
          JOIN survey_reviews r ON r.id = l.survey_review_id
          JOIN survey_qa_gate_cutovers c ON c.revision = l.cutover_revision
         WHERE NOT (s.status = 'ACCEPTED' AND r.survey_id = s.id AND r.decision = 'ACCEPTED'
                    AND r.survey_capture_version = s.capture_version
                    AND r.accepted_geometry IS NOT NULL AND r.decided_at < c.cutover_at)
        """,
    ),
    (
        "registration_without_qa_basis_after_cutover",
        "Every registration approved after the QA cut-over relies on a QA-approved or "
        "PR1_PRE_QA survey.",
        """
        SELECT d.id::text AS ref FROM registration_decisions d
          CROSS JOIN survey_qa_gate_cutovers c
         WHERE d.decision = 'APPROVED' AND d.decided_at >= c.cutover_at
           AND NOT EXISTS (SELECT 1 FROM survey_qa_reviews q
                            WHERE q.survey_id = d.survey_id AND q.decision = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                            WHERE l.survey_id = d.survey_id)
           AND NOT EXISTS (SELECT 1 FROM survey_legacy_qa_reviews g
                            WHERE g.survey_id = d.survey_id AND g.decision = 'APPROVED')
        """,
    ),
    (
        "registered_decision_parcel_not_registered",
        "Every parcel created by an approved registration is still REGISTERED (C-5).",
        """
        SELECT p.parcel_ref AS ref FROM registration_decisions d
          JOIN parcels p ON p.id = d.parcel_id
         WHERE d.decision = 'APPROVED' AND p.status <> 'REGISTERED'
        """,
    ),
)

#: PR2-M3 increment 2 (0016): legacy QA exceptions, resurvey cases, boundary PROPOSALS,
#: field evidence and parcel status history (ADR-0022 C-2, C-4, C-5, OI-9; AC2-41).
M3_RESURVEY_CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "legacy_qa_review_on_qualifying_survey",
        "No legacy QA review exists for a survey that is PR1_PRE_QA or was QA-approved.",
        """
        SELECT g.id::text AS ref FROM survey_legacy_qa_reviews g
         WHERE EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                        WHERE l.survey_id = g.survey_id)
            OR EXISTS (SELECT 1 FROM survey_qa_reviews q
                        WHERE q.survey_id = g.survey_id AND q.decision = 'APPROVED'
                          AND q.survey_capture_version = g.survey_capture_version)
        """,
    ),
    (
        "legacy_qa_review_by_assigned_surveyor",
        "No legacy QA review was made by the survey's assigned surveyor (SoD-2).",
        """
        SELECT g.id::text AS ref FROM survey_legacy_qa_reviews g
          JOIN surveys s ON s.id = g.survey_id
         WHERE g.reviewed_by_subject = s.assigned_surveyor_subject
        """,
    ),
    (
        "survey_review_parent_mismatch",
        "Every survey review has exactly one parent, and it is the survey's own application "
        "or resurvey case.",
        """
        SELECT r.id::text AS ref FROM survey_reviews r
          JOIN surveys s ON s.id = r.survey_id
         WHERE num_nonnulls(r.application_id, r.resurvey_case_id) <> 1
            OR (r.application_id IS NOT NULL
                AND r.application_id IS DISTINCT FROM s.registration_application_id)
            OR (r.resurvey_case_id IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM resurvey_case_surveys l
                     WHERE l.survey_id = r.survey_id AND l.resurvey_case_id = r.resurvey_case_id))
        """,
    ),
    (
        "resurvey_survey_shape",
        "Every resurvey-case survey is a parcel-only RESURVEY of the case parcel.",
        """
        SELECT s.id::text AS ref FROM resurvey_case_surveys l
          JOIN surveys s ON s.id = l.survey_id
          JOIN resurvey_cases c ON c.id = l.resurvey_case_id
         WHERE s.survey_purpose <> 'RESURVEY' OR s.registration_application_id IS NOT NULL
            OR s.parcel_id IS DISTINCT FROM c.parcel_id
        """,
    ),
    (
        "resurvey_registered_a_parcel",
        "No registration decision relies on a resurvey-case survey.",
        """
        SELECT d.id::text AS ref FROM registration_decisions d
          JOIN resurvey_case_surveys l ON l.survey_id = d.survey_id
        """,
    ),
    (
        "accepted_resurvey_without_qa",
        "Every case-accepted resurvey has an APPROVED QA review of the accepted capture.",
        """
        SELECT c.case_ref AS ref FROM resurvey_cases c
          JOIN survey_reviews r ON r.id = c.accepted_survey_review_id
         WHERE NOT EXISTS (SELECT 1 FROM survey_qa_reviews q
                            WHERE q.survey_id = r.survey_id AND q.decision = 'APPROVED'
                              AND q.survey_capture_version = r.survey_capture_version)
        """,
    ),
    (
        "boundary_proposal_changed_registered_geometry",
        "No boundary proposal changed its parcel: the live geometry still hashes to the "
        "version the proposal names, and the parcel is REGISTERED (ADR-0022 C-2).",
        """
        SELECT b.proposal_ref AS ref FROM boundary_correction_proposals b
          JOIN parcels p ON p.id = b.parcel_id
         WHERE p.status <> 'REGISTERED'
            OR encode(sha256(ST_AsEWKB(p.geometry, 'NDR')), 'hex') <> b.current_geometry_sha256
        """,
    ),
    (
        "boundary_proposal_hash_mismatch",
        "Every proposal's stored hash equals the hash of its proposed geometry.",
        """
        SELECT b.proposal_ref AS ref FROM boundary_correction_proposals b
         WHERE encode(sha256(ST_AsEWKB(b.proposed_geometry, 'NDR')), 'hex')
               <> b.proposed_geometry_sha256
        """,
    ),
    (
        "boundary_proposal_reviewed_by_requester",
        "No proposal was reviewed or rejected by its requester or the resurvey surveyor.",
        """
        SELECT b.proposal_ref AS ref FROM boundary_correction_proposals b
          JOIN surveys s ON s.id = b.source_survey_id
         WHERE b.review_started_by_subject IN (b.requested_by_subject, s.assigned_surveyor_subject)
            OR b.decided_by_subject IN (b.requested_by_subject, s.assigned_surveyor_subject)
        """,
    ),
    (
        "registered_geometry_version_after_m3_cutover",
        "No geometry version was added to an already-registered parcel after the PR2-M3 "
        "cut-over (AC2-41).",
        """
        SELECT p.parcel_ref || ' v' || v.version_no AS ref FROM parcel_geometry_versions v
          JOIN parcels p ON p.id = v.parcel_id
          CROSS JOIN survey_qa_gate_cutovers c
         WHERE p.registered_at IS NOT NULL AND v.recorded_at >= c.cutover_at
           AND v.recorded_at > p.registered_at
        """,
    ),
    (
        "parcel_status_history_inconsistent",
        "Every parcel has status history and its latest entry equals the current status.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          LEFT JOIN LATERAL (SELECT h.to_status FROM parcel_status_history h
                              WHERE h.parcel_id = p.id
                              ORDER BY h.recorded_at DESC, h.id DESC LIMIT 1) h ON true
         WHERE h.to_status IS DISTINCT FROM p.status
        """,
    ),
    (
        "survey_evidence_after_submission",
        "No survey evidence was recorded for a capture version later than the survey's.",
        """
        SELECT e.id::text AS ref FROM field_evidence_records e
          JOIN surveys s ON s.id = e.survey_id
         WHERE e.survey_capture_version > s.capture_version
        """,
    ),
    (
        "m3_record_without_audit",
        "Every resurvey case, boundary proposal and evidence item has its creation audit event.",
        """
        SELECT c.case_ref AS ref FROM resurvey_cases c
         WHERE NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.resource_id = c.id AND e.outcome = 'SUCCESS'
                              AND e.action = 'RESURVEY_CASE_CREATED')
        UNION ALL
        SELECT b.proposal_ref AS ref FROM boundary_correction_proposals b
         WHERE NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.resource_id = b.id AND e.outcome = 'SUCCESS'
                              AND e.action = 'BOUNDARY_PROPOSAL_REQUESTED')
        UNION ALL
        SELECT f.id::text AS ref FROM field_evidence_records f
         WHERE NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.resource_id = f.id AND e.outcome = 'SUCCESS'
                              AND e.action = 'FIELD_EVIDENCE_RECORDED')
        """,
    ),
)

CHECKS = CHECKS + LAND_RIGHTS_CHECKS + SURVEY_QA_CHECKS + M3_RESURVEY_CHECKS

#: Counts reported for context (not checks).
SUMMARY_QUERIES: dict[str, str] = {
    "parcels_registered": "SELECT count(*) FROM parcels WHERE status = 'REGISTERED'",
    "ownership_interests_current": "SELECT count(*) FROM ownership_interests WHERE is_current",
    "ownership_interests_closed": "SELECT count(*) FROM ownership_interests WHERE NOT is_current",
    "ownership_history_rows": "SELECT count(*) FROM ownership_history",
    "registration_anchors_anchored": (
        "SELECT count(*) FROM registration_anchors WHERE status = 'ANCHORED'"
    ),
    "certificates_issued": "SELECT count(*) FROM certificates WHERE status = 'ISSUED'",
    "certificates_revoked": "SELECT count(*) FROM certificates WHERE status = 'REVOKED'",
    "certificates_superseded": "SELECT count(*) FROM certificates WHERE status = 'SUPERSEDED'",
    "transfers_approved": "SELECT count(*) FROM ownership_transfers WHERE status = 'APPROVED'",
    "transfer_anchors_anchored": "SELECT count(*) FROM transfer_anchors WHERE status = 'ANCHORED'",
    "blockchain_attempts": "SELECT count(*) FROM blockchain_transactions",
    "audit_events": "SELECT count(*) FROM audit_events",
    "ownership_interests_total": "SELECT count(*) FROM ownership_interests",
    "land_rights_pr1_linked": (
        "SELECT count(*) FROM land_rights WHERE source_ownership_interest_id IS NOT NULL"
    ),
    "land_rights_register_active": (
        "SELECT count(*) FROM land_rights WHERE origin = 'RIGHTS_REGISTER' AND status = 'ACTIVE'"
    ),
    "landholding_groups": "SELECT count(*) FROM landholding_groups",
    "restrictions_recorded": "SELECT count(*) FROM restriction_details",
    "survey_qa_reviews": "SELECT count(*) FROM survey_qa_reviews",
    "surveys_pr1_pre_qa": "SELECT count(*) FROM survey_legacy_qa_classifications",
    "survey_legacy_qa_reviews": "SELECT count(*) FROM survey_legacy_qa_reviews",
    "resurvey_cases": "SELECT count(*) FROM resurvey_cases",
    "boundary_proposals": "SELECT count(*) FROM boundary_correction_proposals",
    "field_evidence_records": "SELECT count(*) FROM field_evidence_records",
    "parcel_status_history_rows": "SELECT count(*) FROM parcel_status_history",
}


@dataclass
class CheckResult:
    name: str
    invariant: str
    violations: int
    samples: list[str] = field(default_factory=list)


@dataclass
class Report:
    checked_at: str
    schema_revision: str | None
    checks: list[CheckResult]
    summary: dict[str, int]

    @property
    def violations(self) -> int:
        return sum(c.violations for c in self.checks)


async def run_checks(conn: AsyncConnection) -> Report:
    revision = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
    results: list[CheckResult] = []
    for name, invariant, sql in CHECKS:
        rows = [str(r[0]) for r in (await conn.execute(text(sql))).all()]
        results.append(CheckResult(name, invariant, len(rows), sorted(rows)[:5]))
    summary = {
        k: int((await conn.execute(text(q))).scalar() or 0) for k, q in SUMMARY_QUERIES.items()
    }
    return Report(
        checked_at=datetime.now(UTC).isoformat(timespec="seconds"),
        schema_revision=revision,
        checks=results,
        summary=summary,
    )


def _write_json(json_path: str, report: Report) -> None:
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(
            {**asdict(report), "violations": report.violations}, handle, indent=2, default=str
        )


async def _main(database_url: str, json_path: str | None) -> int:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            # Read-only by construction: refuse writes even if a query were wrong.
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            report = await run_checks(conn)
            await conn.rollback()
    finally:
        await engine.dispose()

    print("SL-DLRBVP release data-integrity check (PR1-M10). PROTOTYPE, synthetic data.")
    print(f"schema revision: {report.schema_revision}   checked at: {report.checked_at}")
    for key, value in report.summary.items():
        print(f"  INFO  {key} = {value}")
    for check in report.checks:
        mark = "PASS" if check.violations == 0 else "FAIL"
        print(f"  {mark}  {check.name}: {check.violations} violation(s)")
        if check.violations:
            print(f"        {check.invariant} samples: {', '.join(check.samples)}")
    total = len(report.checks)
    failed = sum(1 for c in report.checks if c.violations)
    print(f"INTEGRITY CHECK {'PASSED' if failed == 0 else 'FAILED'} - {total - failed}/{total}")
    if json_path:
        await asyncio.to_thread(_write_json, json_path, report)
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", help="also write the report as JSON to this path")
    parser.add_argument(
        "--database-url",
        help="SQLAlchemy async URL; defaults to the API's configured database",
    )
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_url
    try:
        return asyncio.run(_main(url, args.json))
    except Exception as exc:  # connection or SQL failure: never report PASS
        print(f"INTEGRITY CHECK ERROR - {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
