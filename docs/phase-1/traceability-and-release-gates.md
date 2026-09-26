# SL-DLRBVP — Traceability and release gates

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). This matrix maps requirements to their source, story, governing rules, workflow and planned acceptance evidence. It does not report tests as passed.

## Functional requirement traceability

Master references identify sections of [Master_prompt.md](../../Master_prompt.md). P0 IDs refer to the [foundation](../phase-0/project-foundation.md); stories/AC are in [acceptance](user-stories-and-acceptance.md), BR in [business rules](business-rules-and-legal-validation.md), and WF in [workflows](workflows.md). Each row inherits common authorization, privacy, audit and failure requirements. Listed AC groups are suites containing the relevant positive and negative cases; implementations must retain the link at test-case level.

All 78 prior functional IDs remain present. “Retained/reconciled” preserves identity, not every earlier subcriterion. Read the decisions register for the corrected interpretation. Six explicitly new IDs close requirements gaps.

| Requirement | Master § | Phase 0 | Stories | Rules | Workflow | Planned evidence | Delivery phases | Disposition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REQ-1.01.1 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.2 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.3 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.4 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.5 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.6 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Retained/reconciled |
| REQ-1.01.7 | 2, 3, 16 | P0-FR-01 | US-01, US-02 | BR-008, BR-024, BR-031 | WF-09 | AC-01, AC-02, AC-03 | 5, 6 | Added |
| REQ-1.02.1 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.2 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.3 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.4 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.5 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.6 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.7 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.8 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.9 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.10 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.11 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Retained/reconciled |
| REQ-1.02.12 | 2, 9 | P0-FR-02 | US-03, US-04 | BR-008, BR-009, BR-016, BR-017, BR-028 | WF-01 | AC-04, AC-05, AC-06 | 8, 10, 11 | Added |
| REQ-1.03.1 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.2 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.3 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.4 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.5 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.6 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.7 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.03.8 | 2.3, 8, 18 | P0-FR-04, P0-FR-12 | US-05, US-06 | BR-015, BR-026, BR-032 | WF-02, WF-08 | AC-07, AC-08, AC-09, AC-10 | 7, 9, 11 | Retained/reconciled |
| REQ-1.04.1 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.2 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.3 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.4 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.5 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.6 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Retained/reconciled |
| REQ-1.04.7 | 7, 8 | P0-FR-03, P0-FR-05 | US-07 | BR-001, BR-010, BR-016, BR-026 | WF-01, WF-02 | AC-11, AC-12 | 3, 7 | Added |
| REQ-1.05.1 | 6, 10, 45 | P0-FR-06 | US-08 | BR-011, BR-020, BR-027 | WF-01, WF-03 | AC-13, AC-14 | 3, 8, 13 | Retained/reconciled |
| REQ-1.05.2 | 6, 10, 45 | P0-FR-06 | US-08 | BR-011, BR-020, BR-027 | WF-01, WF-03 | AC-13, AC-14 | 3, 8, 13 | Retained/reconciled |
| REQ-1.05.3 | 6, 10, 45 | P0-FR-06 | US-08 | BR-011, BR-020, BR-027 | WF-01, WF-03 | AC-13, AC-14 | 3, 8, 13 | Retained/reconciled |
| REQ-1.05.4 | 6, 10, 45 | P0-FR-06 | US-08 | BR-011, BR-020, BR-027 | WF-01, WF-03 | AC-13, AC-14 | 3, 8, 13 | Added |
| REQ-1.06.1 | 10, 12, 45, 46 | P0-FR-07 | US-09, US-10 | BR-002, BR-003, BR-020, BR-027, BR-033 | WF-03 | AC-15, AC-16, AC-17 | 13 | Retained/reconciled |
| REQ-1.06.2 | 10, 12, 45, 46 | P0-FR-07 | US-09, US-10 | BR-002, BR-003, BR-020, BR-027, BR-033 | WF-03 | AC-15, AC-16, AC-17 | 13 | Retained/reconciled |
| REQ-1.06.3 | 10, 12, 45, 46 | P0-FR-07 | US-09, US-10 | BR-002, BR-003, BR-020, BR-027, BR-033 | WF-03 | AC-15, AC-16, AC-17 | 13 | Retained/reconciled |
| REQ-1.06.4 | 10, 12, 45, 46 | P0-FR-07 | US-09, US-10 | BR-002, BR-003, BR-020, BR-027, BR-033 | WF-03 | AC-15, AC-16, AC-17 | 13 | Retained/reconciled |
| REQ-1.07.1 | 13, 15 | P0-FR-10, P0-FR-13 | US-11, US-12 | BR-004, BR-013, BR-023, BR-029, BR-034 | WF-04, WF-07 | AC-18, AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.07.2 | 13, 15 | P0-FR-10, P0-FR-13 | US-11, US-12 | BR-004, BR-013, BR-023, BR-029, BR-034 | WF-04, WF-07 | AC-18, AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.07.3 | 13, 15 | P0-FR-10, P0-FR-13 | US-11, US-12 | BR-004, BR-013, BR-023, BR-029, BR-034 | WF-04, WF-07 | AC-18, AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.07.4 | 13, 15 | P0-FR-10, P0-FR-13 | US-11, US-12 | BR-004, BR-013, BR-023, BR-029, BR-034 | WF-04, WF-07 | AC-18, AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.07.5 | 13, 15 | P0-FR-10, P0-FR-13 | US-11, US-12 | BR-004, BR-013, BR-023, BR-029, BR-034 | WF-04, WF-07 | AC-18, AC-19, AC-20 | 16, 17 | Added |
| REQ-1.08.1 | 12 | P0-FR-14, P0-FR-16 | US-13 | BR-003, BR-019, BR-033 | WF-05 | AC-21, AC-16 | 13, 14 | Retained/reconciled |
| REQ-1.08.2 | 12 | P0-FR-14, P0-FR-16 | US-13 | BR-003, BR-019, BR-033 | WF-05 | AC-21, AC-16 | 13, 14 | Retained/reconciled |
| REQ-1.08.3 | 12 | P0-FR-14, P0-FR-16 | US-13 | BR-003, BR-019, BR-033 | WF-05 | AC-21, AC-16 | 13, 14 | Retained/reconciled |
| REQ-1.09.1 | 11, 38 | P0-FR-14, P0-FR-17 | US-14 | BR-002, BR-021 | WF-06 | AC-22, AC-16 | 15 | Retained/reconciled |
| REQ-1.09.2 | 11, 38 | P0-FR-14, P0-FR-17 | US-14 | BR-002, BR-021 | WF-06 | AC-22, AC-16 | 15 | Retained/reconciled |
| REQ-1.09.3 | 11, 38 | P0-FR-14, P0-FR-17 | US-14 | BR-002, BR-021 | WF-06 | AC-22, AC-16 | 15 | Retained/reconciled |
| REQ-1.10.1 | 2.1, 13, 22, 37 | P0-FR-13 | US-12 | BR-013, BR-025, BR-034 | WF-07 | AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.10.2 | 2.1, 13, 22, 37 | P0-FR-13 | US-12 | BR-013, BR-025, BR-034 | WF-07 | AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.10.3 | 2.1, 13, 22, 37 | P0-FR-13 | US-12 | BR-013, BR-025, BR-034 | WF-07 | AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.10.4 | 2.1, 13, 22, 37 | P0-FR-13 | US-12 | BR-013, BR-025, BR-034 | WF-07 | AC-19, AC-20 | 16, 17 | Retained/reconciled |
| REQ-1.11.1 | 21 | P0-FR-15 | US-15 | BR-005, BR-035 | WF-12 | AC-23 | 18 | Retained/reconciled |
| REQ-1.11.2 | 21 | P0-FR-15 | US-15 | BR-005, BR-035 | WF-12 | AC-23 | 18 | Retained/reconciled |
| REQ-1.11.3 | 21 | P0-FR-15 | US-15 | BR-005, BR-035 | WF-12 | AC-23 | 18 | Retained/reconciled |
| REQ-1.11.4 | 21 | P0-FR-15 | US-15 | BR-005, BR-035 | WF-12 | AC-23 | 18 | Retained/reconciled |
| REQ-1.12.1 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.12.2 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.12.3 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.12.4 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.12.5 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.12.6 | 2.5, 2.6, 16, 17, 28 | P0-FR-01, P0-FR-11, P0-FR-15 | US-16, US-17, US-18 | BR-005, BR-008, BR-014, BR-024, BR-031 | WF-09, WF-12 | AC-03, AC-24, AC-25, AC-26 | 6, 11, 20, 22 | Retained/reconciled |
| REQ-1.13.1 | 23, 37 | P0-FR-15, P0-FR-18 | US-19 | BR-005, BR-031, BR-035 | WF-12 | AC-27 | 19 | Retained/reconciled |
| REQ-1.13.2 | 23, 37 | P0-FR-15, P0-FR-18 | US-19 | BR-005, BR-031, BR-035 | WF-12 | AC-27 | 19 | Retained/reconciled |
| REQ-1.13.3 | 23, 37 | P0-FR-15, P0-FR-18 | US-19 | BR-005, BR-031, BR-035 | WF-12 | AC-27 | 19 | Retained/reconciled |
| REQ-1.14.1 | 2.7, 6, 9, 36 | P0-FR-02, P0-FR-06 | US-20 | BR-017, BR-027, BR-028 | WF-01, WF-03 | AC-06, AC-13, AC-28 | 8, 13 | Retained/reconciled |
| REQ-1.14.2 | 2.7, 6, 9, 36 | P0-FR-02, P0-FR-06 | US-20 | BR-017, BR-027, BR-028 | WF-01, WF-03 | AC-06, AC-13, AC-28 | 8, 13 | Retained/reconciled |
| REQ-1.14.3 | 2.7, 6, 9, 36 | P0-FR-02, P0-FR-06 | US-20 | BR-017, BR-027, BR-028 | WF-01, WF-03 | AC-06, AC-13, AC-28 | 8, 13 | Retained/reconciled |
| REQ-1.15.1 | 18 | P0-FR-12 | US-21 | BR-015, BR-026, BR-032 | WF-08, WF-09 | AC-07, AC-08, AC-09, AC-29 | 9 | Retained/reconciled |
| REQ-1.15.2 | 18 | P0-FR-12 | US-21 | BR-015, BR-026, BR-032 | WF-08, WF-09 | AC-07, AC-08, AC-09, AC-29 | 9 | Retained/reconciled |
| REQ-1.15.3 | 18 | P0-FR-12 | US-21 | BR-015, BR-026, BR-032 | WF-08, WF-09 | AC-07, AC-08, AC-09, AC-29 | 9 | Retained/reconciled |
| REQ-1.15.4 | 18 | P0-FR-12 | US-21 | BR-015, BR-026, BR-032 | WF-08, WF-09 | AC-07, AC-08, AC-09, AC-29 | 9 | Retained/reconciled |
| REQ-1.16.1 | 5, 15, 16, 45 | P0-FR-08 | US-22 | BR-006, BR-012, BR-023, BR-036 | WF-10 | AC-30, AC-31 | 8, 9, 16 | Retained/reconciled |
| REQ-1.16.2 | 5, 15, 16, 45 | P0-FR-08 | US-22 | BR-006, BR-012, BR-023, BR-036 | WF-10 | AC-30, AC-31 | 8, 9, 16 | Retained/reconciled |
| REQ-1.16.3 | 5, 15, 16, 45 | P0-FR-08 | US-22 | BR-006, BR-012, BR-023, BR-036 | WF-10 | AC-30, AC-31 | 8, 9, 16 | Retained/reconciled |
| REQ-1.16.4 | 5, 15, 16, 45 | P0-FR-08 | US-22 | BR-006, BR-012, BR-023, BR-036 | WF-10 | AC-30, AC-31 | 8, 9, 16 | Retained/reconciled |
| REQ-1.17.1 | 5, 14, 47, 48 | P0-FR-09 | US-23 | BR-006, BR-007, BR-022, BR-029, BR-033 | WF-11 | AC-32, AC-33 | 4, 12 | Retained/reconciled |
| REQ-1.17.2 | 5, 14, 47, 48 | P0-FR-09 | US-23 | BR-006, BR-007, BR-022, BR-029, BR-033 | WF-11 | AC-32, AC-33 | 4, 12 | Retained/reconciled |
| REQ-1.17.3 | 5, 14, 47, 48 | P0-FR-09 | US-23 | BR-006, BR-007, BR-022, BR-029, BR-033 | WF-11 | AC-32, AC-33 | 4, 12 | Added |

## Phase 0 functional coverage and future scope

| Source | Phase 1 coverage / boundary |
| --- | --- |
| P0-FR-01 | REQ-1.01.1–REQ-1.01.7, REQ-1.12.1; roles and permissions |
| P0-FR-02 | REQ-1.02.1–REQ-1.02.12 and enabled REQ-1.14.1–REQ-1.14.3 |
| P0-FR-03 | REQ-1.04.1–REQ-1.04.7; stable IDs and versioned boundaries |
| P0-FR-04 | REQ-1.03.1–REQ-1.03.8; assigned signed survey workflow |
| P0-FR-05 | REQ-1.04.1, REQ-1.04.2, REQ-1.04.7; LV-03/LV-04 |
| P0-FR-06 | REQ-1.05.1–REQ-1.05.4; tenure-sensitive parties and interests |
| P0-FR-07 | REQ-1.06.1–REQ-1.06.4; affected interests, restrictions and consent |
| P0-FR-08 | REQ-1.16.1–REQ-1.16.4; private versioned evidence |
| P0-FR-09 | REQ-1.17.1–REQ-1.17.3; durable proof and receipt reconciliation |
| P0-FR-10 | REQ-1.07.1–REQ-1.07.5; issuance and lifecycle |
| P0-FR-11 | REQ-1.12.2, BR-005, BR-014; all sensitive actions |
| P0-FR-12 | REQ-1.03.6/.7, REQ-1.15.1–REQ-1.15.4; offline protection/sync |
| P0-FR-13 | REQ-1.07.3, REQ-1.10.1–REQ-1.10.4; disclosure-gated verification |
| P0-FR-14 | REQ-1.08.1–REQ-1.08.3, REQ-1.09.1–REQ-1.09.3 safety subsets |
| P0-FR-15 | REQ-1.11.1–REQ-1.11.4, REQ-1.12.3–REQ-1.12.5, REQ-1.13.1–REQ-1.13.3 |
| P0-FR-16 | Basic hold/discharge in REQ-1.08.1/.2; advanced lending/lease lifecycle B-01 |
| P0-FR-17 | Basic complaint/referral/decision in REQ-1.09.1–REQ-1.09.3; full proceedings B-02 |
| P0-FR-18 | Scoped reports REQ-1.13.1–REQ-1.13.3, IF-10; integrations/migration/expansion B-03–B-07 |

Shorthand such as “REQ-1.03.6/.7” means both separately declared requirements, not a new identifier. Individual functional trace rows above are the definitive enumeration.

## Business-rule and non-functional traceability

The Phase 0 business-rule identifiers are preserved as source references through the following mapping:

| Source rule | Current rules |
| --- | --- |
| P0-BR-01 | BR-008, BR-015, BR-021 |
| P0-BR-02 | BR-001, BR-016 |
| P0-BR-03 | BR-027 |
| P0-BR-04 | BR-020, BR-033 |
| P0-BR-05 | BR-002, BR-003, BR-019 |
| P0-BR-06 | BR-004, BR-011, BR-012, BR-018, BR-036 |
| P0-BR-07 | BR-010 |
| P0-BR-08 | BR-009, BR-017, BR-028 |
| P0-BR-09 | BR-008, BR-015, BR-022, BR-034 |
| P0-BR-10 | BR-007, BR-029, BR-034 |
| P0-BR-11 | BR-032, BR-033 |
| P0-BR-12 | BR-031, BR-032 |

| Current quality requirements | Phase 0 quality requirements | Master § | Acceptance evidence |
| --- | --- | --- | --- |
| NF-01, NF-15 | P0-NFR-04, P0-NFR-11 | 26, 47 | AC-34; approved T-01–T-03/T-06/T-10 |
| NF-02 | P0-NFR-01 | 26, 45, 46 | AC-05, AC-12, AC-13, AC-17, AC-36 |
| NF-03 | P0-NFR-02 | 16, 26 | AC-01–AC-03, AC-24–AC-26, AC-29 |
| NF-04 | P0-NFR-03 | 5, 37 | AC-03, AC-20, AC-23, AC-27, AC-31, AC-32 |
| NF-05 | P0-NFR-01, P0-NFR-12 | 8, 26 | AC-11, AC-12; approved LV-03/LV-04 |
| NF-06 | P0-NFR-05 | 18, 26 | AC-07–AC-10, AC-29 |
| NF-07 | P0-NFR-06 | 27, 28 | AC-19, AC-26, AC-32, AC-33 |
| NF-08 | P0-NFR-07 | 29 | AC-35 |
| NF-09, NF-16 | P0-NFR-08 | 20, 35 | AC-04, AC-23, AC-34, AC-35 |
| NF-10 | P0-NFR-10 | 17, 28 | AC-24, AC-26 |
| NF-11 | P0-NFR-09 | 4, 26, 32, 35, 42 | Reviewed implementation/upgrade evidence and AC-36 |
| NF-12 | P0-NFR-12 | 19, 25 | Contract tests, AC-08, AC-11, AC-16 |
| NF-13 | P0-NFR-02, P0-NFR-06 | 15, 16 | AC-30, AC-31 |
| NF-14 | P0-NFR-01, P0-NFR-06 | 14, 48 | AC-32, AC-33 |

Legacy NFR-1–NFR-10 member ranges are reconciled in [non-functional acceptance](non-functional-acceptance.md). All proposed numeric targets remain pending approval.

## Correctness properties retained and corrected

These retain CP-01–CP-20 from the prior SRS as property identifiers with corrected scope. They are future testing obligations, not proof that implementation exists. Vary input, authorization, policy, evidence version and concurrency. A property that merely repeats a function's own calculation is insufficient independent verification.

| ID | Required property / correction | Evidence |
| --- | --- | --- |
| CP-01 | A confirmed approved anchor retrieves the same logical event/version/commitment; submission alone does not imply commit | AC-33 |
| CP-02 | An issued certificate's final signed bytes, stored fingerprint and confirmed commitment agree; later lifecycle changes do not modify original bytes | AC-18, AC-31 |
| CP-03 | Fractional totals are valid within the legally applicable rights set; undivided/collective interests are not assigned fabricated numerical shares | AC-13 |
| CP-04 | Equal state, policy, evidence, authority and command inputs yield the same permitted transition; genuinely independent actions do not change it, while shared-resource guards remain relevant | AC-05, AC-36 |
| CP-05 | Spatial conflict classification is symmetric under the same geometry versions, CRS, tolerance, legal context and candidate-set filters | AC-11 |
| CP-06 | Geometry exchange round-trips preserve the required topology/coordinates within approved tolerance and CRS conventions; no arbitrary degree tolerance substitutes for survey accuracy | AC-11 |
| CP-07 | Repeating the same authorized revocation command causes one logical transition; authoritative terminal revocation cannot be undone by verification calls | AC-19 |
| CP-08 | Authorization is consistent for the same current principal/grants/resource/purpose/state/policy, not merely the same role string | AC-03 |
| CP-09 | Measurements are reproducible from accepted geometry and approved method/version within specified numerical tolerance; that does not prove real-world survey accuracy | AC-11 |
| CP-10 | Affected operational rights, history, certificate non-current status, audit and follow-up intent commit together; external services reconcile separately | AC-17 |
| CP-11 | Ordinary principals cannot mutate audit history; privileged tampering must be detectable under the selected control model | AC-24 |
| CP-12 | Official parcel references remain unique/stable and are not silently reused/rewritten; authorized corrections/splits preserve explicit lineage | AC-12 |
| CP-13 | A prohibiting effective encumbrance at final transfer commit prevents completion under the current policy | AC-16, AC-17 |
| CP-14 | A valid transfer-blocking dispute hold or unresolved mandatory eligibility prevents completion; intake alone does not automatically adjudicate ownership | AC-16, AC-22 |
| CP-15 | Same principal/operation/payload replay has one accepted effect; reused keys with different payload/principal do not | AC-08 |
| CP-16 | Accepted document bytes and their immutable version fingerprint agree through storage/retrieval; changed content creates a new version | AC-31 |
| CP-17 | Every recorded rights change preserves predecessor/successor evidence; known gaps in imported history are explicit rather than invented | AC-14 |
| CP-18 | Revoked/superseded certificates cannot become valid; a suspended certificate can be reinstated only through an authorized new event with fresh checks | AC-19 |
| CP-19 | Survey signature verification succeeds only for the exact accepted manifest and eligible signer/key context; material tampering fails | AC-10 |
| CP-20 | Accepted registered boundary geometry satisfies approved validity/topology policy; invalid proposed/raw observations may remain private evidence pending correction | AC-11, AC-12 |

## Eleven MVP priority gates

| Master §39 priority | Required acceptance evidence |
| --- | --- |
| Authentication and roles | AC-01–AC-03, scoped-grant and MFA policy |
| Land-registration applications | AC-04–AC-06, enabled tenure procedure |
| Parcel GIS management | AC-11/AC-12 and survey-authority control fixtures |
| Surveyor workflow | AC-07–AC-10/AC-29 on actual pilot devices |
| Ownership registration | AC-13/AC-14 with supported holder/tenure fixtures |
| Blockchain anchoring | AC-32/AC-33 and agreed institutional governance |
| Certificate generation | AC-18/AC-19 with approved signature/issuance policy |
| QR verification | AC-19/AC-20 and approved public allowlist |
| Ownership history | AC-14, CP-17 and authorized disclosure |
| Transfer workflow | AC-15–AC-17/AC-21 with concurrent restrictions |
| Audit logs | AC-24 plus operational integrity/recovery evidence |

Notification, file, public/privacy, reporting, capacity and recovery scenarios remain release requirements even when absent from the short eleven-item list. Minimum restrictions must exist before transfer completion acceptance in Phase 13; they cannot wait until later modules to protect transfers.

## Deferred backlog and phase sequence

| ID | Deferred scope | Activation condition / intended phase |
| --- | --- | --- |
| B-01 | Full mortgage servicing, leases, discharge institutional portal | Safety holds first in Phases 13/14; broader workflows after stable foundation and validated agreements |
| B-02 | Full mediation/hearing/appeal case management | Intake/referral/holds in Phase 15; deeper scope after validated legal process |
| B-03 | Live national identity, tax/payment and court integrations | Governed adapter requirements in Phase 2; later integration after source availability/authority; no mock clearance |
| B-04 | Mass historical digitization, OCR, deduplication and migration | Controlled pilot capture in Phase 23; larger migration only with provenance/legal acceptance and reconciliation |
| B-05 | Advanced national analytics and optional AI assistance | Basic reports in Phase 19; later data-quality/privacy validation; never autonomous legal adjudication |
| B-06 | Multi-district/national scaling, additional Fabric institutions and advanced HA/DR | Phase 24 after pilot success; pilot itself still requires tested backups and recovery |
| B-07 | Broad iOS field support, institution/community portals and expanded optional channels | After device/operator/provider feasibility and validated need; keep mandatory pilot participation possible through assisted paths |

Retain Phases 0–24 in the master order. This SRS does not relabel later implementation as Phase 1 or skip architecture/database design. Continuous security, testing and basic CI accompany implementation; Phases 20–22 consolidate those capabilities.

## Phase 1 gates and current status

| Gate | Required evidence | Status in this session |
| --- | --- | --- |
| G-1 Documentation handoff | Nine artifacts, retained IDs, linked stories/rules/workflows/tests, known contradictions resolved or owned, no implementation scope creep | Complete; structural/reference checks passed as recorded below |
| G-2 Institutional requirements acceptance | Named accountable reviewers and evidence resolving applicable D/LV decisions, pilot scope and measurable quality targets | OPEN; no sign-off or interviews supplied |
| G-3 Architecture readiness | User authorization for Phase 2; explicit constraints, assumptions, critical interfaces, state/transaction boundaries and decision owners | Handoff specified; Phase 2 not started |
| G-4 Live pilot release | All eleven MVP gates, applicable AC/NF/CP evidence, legal/data/governance validation, trained operations, security/remediation and consistent restore | Future Phases 20–23; not evaluated |

Open legal/policy questions do not prevent documenting architecture alternatives against explicit assumptions. They do prevent accepting a dependent legal workflow, authoritative schema policy or live release as validated.

## Exact Phase 2 handoff

When Phase 2 is authorized, produce:

1. System-context architecture with human/institutional ownership and external trust boundaries.
2. Container architecture for web/mobile/API, identity, data/objects, workers, supported Fabric integration and operations.
3. Component architecture showing domain use cases, authorization, policy/versioning, repositories, evidence and events.
4. Deployment architecture for separated environments, network/TLS/secrets, capacity, backups, recovery and operational ownership.
5. Security architecture and threat model covering privilege/approval abuse, privacy, uploads, keys, public verification, devices and supply chain.
6. Blockchain architecture: governance, participants, MSP/CA/key custody, endorsement/channel/PDC needs, chaincode boundaries, commitment format and receipt/retry reconciliation.
7. GIS architecture: approved/provisional CRS strategy, original observations, accepted geometry versions, transformations, indexes/query approach, topology and concurrent registration controls.
8. Offline mobile architecture: native compatibility decision, encryption/keys/attachments, scoped provisioning/unlock, durable sync, conflict handling, mapping and recovery.
9. Formal ADRs for consequential choices, alternatives, constraints and migration impacts; interface/state/data ownership contracts sufficient for Phase 3 ERD/schema/GIS design.

Do not implement production services or choose legal parameters solely to unblock architecture. Carry every unresolved D/LV item with a specific dependent decision and evidence owner.

## Documentation verification record

Checks passed on 2026-09-22: nine required files exist; local links and Markdown fences resolve; all 78 legacy functional IDs remain; six additions yield 84 SRS requirements; traceability enumerates all 84 exactly once. Definitions and references resolve for 24 stories, 36 acceptance scenarios, 36 business rules, 12 workflows, 16 quality requirements, 20 correctness properties, eight legal validation items, 18 open decisions, 22 conflicts, ten proposed target profiles and 11 interfaces. SHA-256 comparisons confirmed that the master prompt, both Phase 0 documents and all seven prior draft/configuration files are unchanged. The workspace additions are nine Markdown artifacts; only root README and AGENTS were updated.

Mermaid diagrams were reviewed as text and were not rendered. No application/security/performance/recovery tests were run in this documentation phase. Document-check results do not satisfy G-2 or G-4.
