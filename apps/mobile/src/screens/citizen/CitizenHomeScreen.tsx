import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { getValidAccessToken } from '../../features/auth/authService';
import {
  createApplication,
  getApplication,
  isCitizenEditable,
  listApplications,
  readableStatus,
  saveApplication,
  submitApplication,
  uploadDocumentFromUri,
  type CitizenApplication,
  type DraftInput,
} from '../../features/applications/applicationApi';
import {
  certificateForParcel,
  isOpenableVerificationUrl,
  listMyCertificates,
  readableCertificateStatus,
  requestDownloadLink,
  type CitizenCertificate,
} from '../../features/certificates/certificateApi';
import { theme } from '../../theme';
import { TransferSection } from './TransferSection';

type Screen = 'list' | 'edit' | 'review';

interface DraftForm {
  applicantName: string;
  contactEmail: string;
  contactPhone: string;
  districtCode: string;
  communityCode: string;
  propertyDescription: string;
  approximateLocation: string;
  proposedLandUse: string;
  proposedTenureType: string;
  acquisitionBasis: string;
  neighbourDescriptions: string;
  supportingNotes: string;
}

function formFrom(application: CitizenApplication): DraftForm {
  return {
    applicantName: application.applicantName ?? '',
    contactEmail: application.contactEmail ?? '',
    contactPhone: application.contactPhone ?? '',
    districtCode: application.districtCode ?? '',
    communityCode: application.communityCode ?? '',
    propertyDescription: application.propertyDescription ?? '',
    approximateLocation: application.approximateLocation ?? '',
    proposedLandUse: application.proposedLandUse ?? '',
    proposedTenureType: application.proposedTenureType ?? '',
    acquisitionBasis: application.acquisitionBasis ?? '',
    neighbourDescriptions: application.neighbourDescriptions ?? '',
    supportingNotes: application.supportingNotes ?? '',
  };
}

function toDraftInput(form: DraftForm, version: number): DraftInput {
  const valueOrNull = (value: string): string | null => (value.trim() ? value.trim() : null);
  return {
    expectedVersion: version,
    applicantName: valueOrNull(form.applicantName),
    contactEmail: valueOrNull(form.contactEmail),
    contactPhone: valueOrNull(form.contactPhone),
    districtCode: valueOrNull(form.districtCode),
    communityCode: valueOrNull(form.communityCode),
    propertyDescription: valueOrNull(form.propertyDescription),
    approximateLocation: valueOrNull(form.approximateLocation),
    proposedLandUse: valueOrNull(form.proposedLandUse),
    proposedTenureType: valueOrNull(form.proposedTenureType),
    acquisitionBasis: valueOrNull(form.acquisitionBasis),
    neighbourDescriptions: valueOrNull(form.neighbourDescriptions),
    supportingNotes: valueOrNull(form.supportingNotes),
  };
}

function idempotencyKey(): string {
  return `mobile-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

const SESSION_EXPIRED = 'Your session has expired. Sign in again.';

type CertificateLoad =
  | { readonly state: 'loading' }
  | { readonly state: 'error'; readonly error: string }
  | { readonly state: 'loaded'; readonly certificate: CitizenCertificate | null };

/** Date part of an ISO timestamp, as sent by the server. */
function datePart(timestamp: string): string {
  return timestamp.slice(0, 10);
}

/**
 * Citizen "My prototype certificate" section (PR1-M8).
 *
 * Mounted once per opened REGISTERED application (keyed by application id), so
 * certificates load once per open. Shared code for Android and iOS; the only
 * platform touch-point is React Native core `Linking`, which hands the URL to
 * the OS. ANDROID NATIVE FIELD VALIDATION PENDING. IOS DEVICE VALIDATION PENDING.
 */
function PrototypeCertificateSection({
  parcelRef,
  getToken,
}: {
  readonly parcelRef: string;
  readonly getToken: () => Promise<string>;
}) {
  const [load, setLoad] = useState<CertificateLoad>({ state: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [opening, setOpening] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoad({ state: 'loading' });
    const run = async (): Promise<void> => {
      try {
        const result = await listMyCertificates(await getToken());
        if (!active) return;
        if (result.ok) {
          setLoad({ state: 'loaded', certificate: certificateForParcel(result.data.items, parcelRef) });
        } else {
          setLoad({ state: 'error', error: result.status === 401 ? SESSION_EXPIRED : result.error });
        }
      } catch (error) {
        if (active) {
          setLoad({
            state: 'error',
            error: error instanceof Error ? error.message : 'Could not load the prototype certificate.',
          });
        }
      }
    };
    void run();
    return () => {
      active = false;
    };
    // Reloads only on mount or an explicit retry. getToken is deliberately not
    // a dependency: it is a fresh closure on every parent render.
  }, [parcelRef, attempt]);

  const certificate = load.state === 'loaded' ? load.certificate : null;

  const openPdf = async (target: CitizenCertificate): Promise<void> => {
    setOpening(true);
    setNotice(null);
    try {
      const link = await requestDownloadLink(target.id, await getToken());
      if (!link.ok) {
        setNotice(link.status === 401 ? SESSION_EXPIRED : link.error);
        return;
      }
      await Linking.openURL(link.data.url);
      setNotice(
        `The certificate PDF was handed to your device's viewer. The download link expires after ${link.data.expiresInSeconds} seconds.`,
      );
    } catch (error) {
      setNotice(
        error instanceof Error && error.message === SESSION_EXPIRED
          ? SESSION_EXPIRED
          : 'The certificate PDF could not be opened on this device. Try again.',
      );
    } finally {
      setOpening(false);
    }
  };

  const openVerification = async (target: CitizenCertificate): Promise<void> => {
    setNotice(null);
    if (!isOpenableVerificationUrl(target.verificationUrl)) {
      setNotice('The public verification link is not a web address, so it was not opened.');
      return;
    }
    try {
      await Linking.openURL(target.verificationUrl);
    } catch {
      setNotice('The public verification page could not be opened on this device.');
    }
  };

  return (
    <View style={styles.documentBox}>
      <Text style={styles.subtitle}>Prototype certificate</Text>
      <Text accessibilityRole="text" style={styles.prototypeBanner}>
        PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE
      </Text>
      {load.state === 'loading' ? (
        <ActivityIndicator accessibilityLabel="Loading prototype certificate" />
      ) : null}
      {load.state === 'error' ? (
        <>
          <Text accessibilityLiveRegion="polite" style={styles.message}>{load.error}</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Retry loading the prototype certificate"
            style={styles.secondary}
            onPress={() => setAttempt((current) => current + 1)}
          >
            <Text style={styles.secondaryText}>Retry</Text>
          </Pressable>
        </>
      ) : null}
      {load.state === 'loaded' && certificate === null ? (
        <Text accessibilityLiveRegion="polite" style={styles.cardCaption}>
          No prototype certificate has been issued for this parcel yet.
        </Text>
      ) : null}
      {certificate !== null ? (
        <>
          <Text style={styles.cardTitle}>Certificate number: {certificate.certificateNumber}</Text>
          <Text style={styles.cardCaption}>Parcel reference: {certificate.parcelRef}</Text>
          <Text style={styles.cardStatus}>
            Status: {readableCertificateStatus(certificate.status)}
          </Text>
          <Text style={styles.cardCaption}>Certificate date: {certificate.certificateDate}</Text>
          {certificate.issuedAt ? (
            <Text style={styles.cardCaption}>Issued: {datePart(certificate.issuedAt)}</Text>
          ) : null}
          {certificate.revokedAt ? (
            <Text style={styles.cardCaption}>Revoked: {datePart(certificate.revokedAt)}</Text>
          ) : null}
          <Text style={styles.cardCaption}>Integrity record: {certificate.integrityRecordLabel}</Text>
          {certificate.notice ? <Text style={styles.cardCaption}>{certificate.notice}</Text> : null}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Open certificate PDF"
            accessibilityState={{ disabled: opening, busy: opening }}
            style={styles.primary}
            disabled={opening}
            onPress={() => void openPdf(certificate)}
          >
            <Text style={styles.primaryText}>{opening ? 'Opening…' : 'Open certificate PDF'}</Text>
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Open public verification page"
            style={styles.secondary}
            onPress={() => void openVerification(certificate)}
          >
            <Text style={styles.secondaryText}>Open public verification page</Text>
          </Pressable>
        </>
      ) : null}
      {notice ? <Text accessibilityLiveRegion="polite" style={styles.message}>{notice}</Text> : null}
    </View>
  );
}

export function CitizenHomeScreen() {
  const [screen, setScreen] = useState<Screen>('list');
  const [applications, setApplications] = useState<readonly CitizenApplication[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<CitizenApplication | null>(null);
  const [form, setForm] = useState<DraftForm | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [documentUri, setDocumentUri] = useState('');
  const [pendingSubmissionKey, setPendingSubmissionKey] = useState<string | null>(null);

  // Read-only once submitted, including every officer review state (PR1-M6).
  const isSubmitted = selected !== null && !isCitizenEditable(selected.status);
  const missing = useMemo(
    () => selected?.submissionRequirements.missingFields.join(', ') ?? '',
    [selected],
  );

  const token = async (): Promise<string> => {
    const accessToken = await getValidAccessToken();
    if (accessToken === null) {
      throw new Error('Your session has expired. Sign in again.');
    }
    return accessToken;
  };

  const refresh = async (requestedPage: number = 1, append: boolean = false): Promise<void> => {
    setLoading(true);
    try {
      const result = await listApplications(await token(), requestedPage);
      if (result.ok) {
        const nextItems = append
          ? [...applications, ...result.data.items.filter((item) => !applications.some((current) => current.id === item.id))]
          : result.data.items;
        setApplications(nextItems);
        setPage(result.data.page);
        setTotal(result.data.total);
        setMessage(null);
      } else {
        setMessage(result.error);
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not load applications.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const loadMore = (): void => {
    if (applications.length < total && !loading) {
      void refresh(page + 1, true);
    }
  };

  const start = async (): Promise<void> => {
    setSaving(true);
    try {
      const result = await createApplication(await token());
      if (!result.ok) {
        setMessage(result.error);
        return;
      }
      setSelected(result.data);
      setForm(formFrom(result.data));
      setScreen('edit');
      setApplications((current) => [result.data, ...current]);
      setTotal((current) => current + 1);
      setPage(1);
      setPendingSubmissionKey(null);
    } finally {
      setSaving(false);
    }
  };

  const open = (application: CitizenApplication): void => {
    setSelected(application);
    setForm(formFrom(application));
    setPendingSubmissionKey(null);
    setScreen(isCitizenEditable(application.status) ? 'edit' : 'review');
  };

  const save = async (): Promise<void> => {
    if (selected === null || form === null) return;
    setSaving(true);
    try {
      const result = await saveApplication(selected.id, toDraftInput(form, selected.version), await token());
      if (!result.ok) {
        setMessage(result.error);
        return;
      }
      setSelected(result.data);
      setForm(formFrom(result.data));
      setApplications((current) => current.map((item) => (item.id === result.data.id ? result.data : item)));
      setMessage('Draft saved. It is not a registered parcel or title.');
    } finally {
      setSaving(false);
    }
  };

  const submit = async (): Promise<void> => {
    if (selected === null) return;
    setSaving(true);
    try {
      const key = pendingSubmissionKey ?? idempotencyKey();
      if (pendingSubmissionKey === null) {
        setPendingSubmissionKey(key);
      }
      const result = await submitApplication(selected.id, selected.version, key, await token());
      if (!result.ok) {
        if (result.status === 409) {
          const latest = await getApplication(selected.id, await token());
          if (latest.ok && !isCitizenEditable(latest.data.status)) {
            setSelected(latest.data);
            setForm(formFrom(latest.data));
            setApplications((current) =>
              current.map((item) => (item.id === latest.data.id ? latest.data : item)),
            );
            setPendingSubmissionKey(null);
            setScreen('review');
            setMessage('Application submission was confirmed after retry.');
            return;
          }
        }
        setMessage(result.error);
        return;
      }
      setSelected(result.data);
      setForm(formFrom(result.data));
      setApplications((current) => current.map((item) => (item.id === result.data.id ? result.data : item)));
      setPendingSubmissionKey(null);
      setScreen('review');
      Alert.alert('Application submitted', `Your reference is ${result.data.referenceNo}.`);
    } finally {
      setSaving(false);
    }
  };

  const uploadClaim = async (): Promise<void> => {
    if (selected === null || !documentUri.trim()) {
      setMessage('Enter a readable local PDF file URI before uploading.');
      return;
    }
    setSaving(true);
    try {
      const uri = documentUri.trim();
      const result = await uploadDocumentFromUri(
        selected.id,
        selected.version,
        'PROOF_OF_CLAIM',
        uri,
        await token(),
      );
      if (!result.ok) {
        setMessage(result.error);
        return;
      }
      const refreshed = await getApplication(selected.id, await token());
      if (refreshed.ok) {
        setSelected(refreshed.data);
        setForm(formFrom(refreshed.data));
      }
      await refresh(1);
      setDocumentUri('');
      setMessage('Supporting document uploaded. The server verified its content and hash.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Document upload failed. Retry it.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <ActivityIndicator accessibilityLabel="Loading applications" style={styles.loading} />;
  }

  if (screen === 'list') {
    return (
      <ScrollView contentContainerStyle={styles.page}>
        <Text style={styles.title}>My applications</Text>
        <Text style={styles.intro}>
          Start, save and track a prototype land-registration application. Submission does not register land.
        </Text>
        <Pressable accessibilityRole="button" style={styles.primary} onPress={() => void start()} disabled={saving}>
          <Text style={styles.primaryText}>{saving ? 'Starting…' : 'Start new application'}</Text>
        </Pressable>
        {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
        <TransferSection getToken={token} />
        {applications.length === 0 ? <Text style={styles.empty}>No applications yet.</Text> : null}
        {applications.length < total ? (
          <Pressable accessibilityRole="button" style={styles.secondary} onPress={loadMore}>
            <Text style={styles.secondaryText}>Load more applications</Text>
          </Pressable>
        ) : null}
        {applications.map((application) => (
          <Pressable key={application.id} accessibilityRole="button" style={styles.card} onPress={() => open(application)}>
            <Text style={styles.cardTitle}>{application.referenceNo}</Text>
            <Text style={styles.cardStatus}>{readableStatus(application.status)}</Text>
            <Text style={styles.cardCaption}>Version {application.version}</Text>
          </Pressable>
        ))}
      </ScrollView>
    );
  }

  if (selected === null || form === null) {
    return null;
  }

  const update = (field: keyof DraftForm, value: string): void => setForm({ ...form, [field]: value });
  const field = (label: string, key: keyof DraftForm, multiline = false) => (
    <View key={key} style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        editable={!isSubmitted}
        multiline={multiline}
        style={[styles.input, multiline && styles.multiline, isSubmitted && styles.readonly]}
        value={form[key]}
        onChangeText={(value) => update(key, value)}
      />
    </View>
  );

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Pressable accessibilityRole="button" onPress={() => { setScreen('list'); void refresh(); }}>
        <Text style={styles.back}>← My applications</Text>
      </Pressable>
      <Text style={styles.title}>{selected.referenceNo}</Text>
      <Text style={styles.status}>{readableStatus(selected.status)}</Text>
      {isSubmitted ? <Text style={styles.submitted}>Submitted applications are read-only.</Text> : null}
      {selected.registeredParcelRef ? (
        <Text style={styles.submitted}>
          Prototype parcel reference: {selected.registeredParcelRef}. This is a synthetic prototype
          record, not a legally binding land title.
        </Text>
      ) : null}
      {selected.status === 'REGISTERED' && selected.registeredParcelRef ? (
        <PrototypeCertificateSection
          key={selected.id}
          parcelRef={selected.registeredParcelRef}
          getToken={token}
        />
      ) : null}
      {selected.status === 'REJECTED' && selected.decisionReason ? (
        <Text style={styles.submitted}>Reason: {selected.decisionReason}</Text>
      ) : null}
      {field('Applicant name', 'applicantName')}
      {field('Contact email', 'contactEmail')}
      {field('Contact phone', 'contactPhone')}
      {field('District code', 'districtCode')}
      {field('Community code', 'communityCode')}
      {field('Property / land description', 'propertyDescription', true)}
      {field('Approximate location', 'approximateLocation', true)}
      {field('Proposed land use', 'proposedLandUse')}
      {field('Proposed tenure / claim type', 'proposedTenureType')}
      {field('Acquisition / claim basis', 'acquisitionBasis', true)}
      {field('Known neighbours', 'neighbourDescriptions', true)}
      {field('Supporting notes', 'supportingNotes', true)}
      <View style={styles.documentBox}>
        <Text style={styles.label}>Supporting documents</Text>
        <Text style={styles.cardCaption}>Active documents: {selected.documents.filter((document) => document.status === 'ACTIVE').length}</Text>
        {!isSubmitted ? (
          <>
            <Text style={styles.cardCaption}>
              Attach a PDF by entering a readable local file URI (for example a file:// URI shared into the app).
              The API verifies size, magic bytes and SHA-256; a filename alone is never evidence.
            </Text>
            <TextInput
              accessibilityLabel="Supporting document file URI"
              autoCapitalize="none"
              placeholder="file:///…/supporting-document.pdf"
              style={styles.input}
              value={documentUri}
              onChangeText={setDocumentUri}
            />
            <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => void uploadClaim()} disabled={saving}>
              <Text style={styles.secondaryText}>{saving ? 'Uploading…' : 'Upload proof of claim PDF'}</Text>
            </Pressable>
          </>
        ) : null}
        <Text style={styles.cardCaption}>
          Native system file-picker integration is pending approved Android/iOS dependency validation. Do not treat a filename as uploaded evidence.
        </Text>
      </View>
      {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
      {!isSubmitted ? (
        <>
          <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => void save()} disabled={saving}>
            <Text style={styles.secondaryText}>{saving ? 'Saving…' : 'Save draft'}</Text>
          </Pressable>
          <Pressable accessibilityRole="button" style={styles.primary} onPress={() => setScreen('review')}>
            <Text style={styles.primaryText}>Review application</Text>
          </Pressable>
        </>
      ) : null}
      {screen === 'review' && !isSubmitted ? (
        <View style={styles.review}>
          <Text style={styles.subtitle}>Review before submission</Text>
          <Text style={styles.cardCaption}>
            {selected.submissionRequirements.complete
              ? 'All current API requirements are complete.'
              : `Still needed: ${missing || 'supporting documents'}.`}
          </Text>
          <Pressable accessibilityRole="button" style={styles.primary} onPress={() => void submit()} disabled={saving}>
            <Text style={styles.primaryText}>{saving ? 'Submitting…' : 'Submit application'}</Text>
          </Pressable>
        </View>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { backgroundColor: theme.colour.page, gap: theme.spacing.md, padding: theme.spacing.md, paddingBottom: theme.spacing.xl },
  loading: { flex: 1, backgroundColor: theme.colour.page },
  title: { color: theme.colour.ink, fontSize: theme.fontSize.title, fontWeight: '700' },
  subtitle: { color: theme.colour.ink, fontSize: theme.fontSize.subtitle, fontWeight: '700' },
  intro: { color: theme.colour.inkMuted, fontSize: theme.fontSize.body, lineHeight: 22 },
  primary: { alignItems: 'center', backgroundColor: theme.colour.accent, borderRadius: theme.radius.md, padding: theme.spacing.md },
  primaryText: { color: theme.colour.onAccent, fontWeight: '700' },
  secondary: { alignItems: 'center', borderColor: theme.colour.accent, borderRadius: theme.radius.md, borderWidth: 1, padding: theme.spacing.md },
  secondaryText: { color: theme.colour.accent, fontWeight: '700' },
  card: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.xs, padding: theme.spacing.md },
  cardTitle: { color: theme.colour.ink, fontSize: theme.fontSize.body, fontWeight: '700' },
  cardStatus: { color: theme.colour.accent, fontWeight: '700' },
  cardCaption: { color: theme.colour.inkMuted, fontSize: theme.fontSize.small, lineHeight: 18 },
  empty: { color: theme.colour.inkMuted, fontSize: theme.fontSize.body },
  message: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, padding: theme.spacing.sm },
  back: { color: theme.colour.accent, fontWeight: '700' },
  status: { color: theme.colour.accent, fontWeight: '700' },
  submitted: { color: theme.colour.warningInk, fontWeight: '700' },
  prototypeBanner: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, fontSize: theme.fontSize.body, fontWeight: '700', padding: theme.spacing.sm, textAlign: 'center' },
  field: { gap: theme.spacing.xs },
  label: { color: theme.colour.ink, fontSize: theme.fontSize.small, fontWeight: '700' },
  input: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.ink, minHeight: 44, padding: theme.spacing.sm },
  multiline: { minHeight: 88, textAlignVertical: 'top' },
  readonly: { backgroundColor: '#e8edf2', color: theme.colour.inkMuted },
  documentBox: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.xs, padding: theme.spacing.md },
  review: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.sm, padding: theme.spacing.md },
});
