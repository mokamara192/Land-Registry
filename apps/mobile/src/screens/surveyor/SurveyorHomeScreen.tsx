import { RoleHomeScreen } from '../shared/RoleHomeScreen';

export function SurveyorHomeScreen() {
  return (
    <RoleHomeScreen
      heading="My surveys"
      intro="Work your assigned surveys, capture parcel boundaries in the field and synchronise when you have a connection."
      scopePath="/api/v1/surveyor/scope"
      upcoming={[
        { label: 'Assigned surveys list and task download', milestone: 'PR1-M5' },
        { label: 'Offline GPS boundary capture', milestone: 'PR1-M5' },
        { label: 'Parcel polygon and boundary map', milestone: 'PR1-M5' },
        { label: 'Parcel photographs and survey notes', milestone: 'PR1-M5' },
        { label: 'Encrypted offline storage and sync queue', milestone: 'PR1-M5' },
      ]}
    />
  );
}
