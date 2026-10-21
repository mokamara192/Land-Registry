import { RoleHomeScreen } from '../shared/RoleHomeScreen';

export function CitizenHomeScreen() {
  return (
    <RoleHomeScreen
      heading="My land"
      intro="Apply to register land, track your applications and view your certificates."
      scopePath="/api/v1/citizen/scope"
      upcoming={[
        { label: 'New land registration application', milestone: 'PR1-M4' },
        { label: 'Document upload and draft saving', milestone: 'PR1-M4' },
        { label: 'Application status tracking', milestone: 'PR1-M4' },
        { label: 'My properties and certificates', milestone: 'PR1-M8' },
        { label: 'Certificate QR verification', milestone: 'PR1-M8' },
        { label: 'Ownership transfer request', milestone: 'PR1-M9' },
      ]}
    />
  );
}
