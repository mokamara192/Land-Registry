/**
 * Fixed wording for rights-register outcome codes (PR2-M2). Route handlers redirect
 * back with a CODE only. No key here overlaps an officer, certificate, transfer or
 * access code (`already_ended` is shared and keeps the access wording's meaning).
 */
export const REGISTER_OUTCOME_TEXT: Record<string, string> = {
  group_created: 'Landholding group registered. It is synthetic prototype data.',
  member_added: 'Member added. The membership is kept in the group history.',
  member_ended: 'Membership ended. The row stays in the group history.',
  representative_appointed: 'Representative appointed.',
  representative_replaced:
    'Representative replaced: the previous representative was ended (kept in history) and the new one appointed, in one step.',
  representative_ended: 'Representative ended. The row stays in the group history.',
  consent_recorded:
    'Consent / acknowledgment evidence recorded. The system does not count it or decide sufficiency.',
  right_registered: 'Right registered in the PROTOTYPE rights register.',
  right_ended: 'Right ended. It stays in the register with its history.',
  restriction_recorded:
    'Restriction recorded. RECORDED ONLY: it does not block any transaction in PR2-M2.',
  restriction_released: 'Restriction released. It stays in the register with its history.',
  classification_set: 'Landholding classification recorded. The previous one stays in history.',
  invalid_text: 'A text field is too short or too long.',
  date_in_future: 'A date cannot be in the future.',
  end_before_start: 'An end date cannot be before the start date.',
  group_not_active: 'The landholding group is not active.',
  member_already_active: 'This person is already an active member of the group.',
  primary_representative_exists:
    'The group already has an active PRIMARY representative. Replace it, or end it first.',
  representative_already_active: 'This person is already an active representative.',
  same_representative: 'The replacement must be a different person.',
  respondent_not_active: 'The member or representative is no longer active.',
  subject_shape: 'The consent subject fields do not match the subject kind.',
  respondent_shape: 'Choose exactly one member or one representative.',
  classification_not_for_groups: 'This classification does not apply to groups.',
  classification_not_for_parcels: 'This classification does not apply to parcels.',
  classification_unchanged: 'The parcel already has this classification.',
  community_outside_district: 'The community does not belong to the chosen district.',
  ownership_is_pr1:
    'OWNERSHIP rights come only from PR1 registration and transfer; they are not registered here.',
  use_restriction_endpoint: 'Record restrictions with the restriction form.',
  not_a_restriction_type: 'That right type is not a restriction.',
  register_parcel_not_registered: 'Rights and restrictions are recorded only on REGISTERED parcels.',
  holder_not_allowed: 'This holder type is not allowed for the chosen right type.',
  holder_shape: 'Choose a holder type and a holder together, or neither.',
  share_rule: 'This right type requires a share, or takes none.',
  share_shape: 'Give both share fields, or neither.',
  ownership_share_exceeded:
    "The parcel's current ownership shares would exceed the whole. Nothing was recorded.",
  pr1_linked_right:
    'A PR1-linked OWNERSHIP right ends only with its PR1 ownership interest (transfer or correction).',
  use_release: 'Restrictions are released, not ended.',
  not_a_restriction: 'Only restrictions are released.',
  affected_right_invalid: 'A restriction may name only an ACTIVE non-restriction right.',
  source_required: 'A source authority and a source reference are required.',
  landholding_group_not_found: 'The landholding group was not found.',
  land_right_not_found: 'The right was not found.',
  affected_right_not_found: 'The affected right was not found on this parcel.',
  right_type_not_found: 'The right type was not found or is inactive.',
  person_not_found: 'The person was not found.',
  institution_not_found: 'The institution was not found.',
  member_not_found: 'The member was not found in this group.',
  representative_not_found: 'The representative was not found in this group.',
  district_not_found: 'The district was not found.',
};
