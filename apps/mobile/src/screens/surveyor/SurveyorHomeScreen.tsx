import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import {
  accuracyQuality,
  localGeometryWarnings,
  PROTOTYPE_ACCURACY_NOTICE,
  type AccuracyQuality,
  type LocalSurvey,
} from '../../features/surveys/domain';
import {
  captureFieldPoint,
  describeOutcome,
  downloadForFieldwork,
  queueFieldworkSync,
  queueSubmissionWorkflow,
  synchronise,
} from '../../features/surveys/fieldWorkflow';
import { liveSyncApi } from '../../features/surveys/liveSyncApi';
import { surveyOfflineStore, type LocalPhoto } from '../../features/surveys/offlineStore';
import {
  feedbackView,
  formatRetrievedAt,
  SUBMITTED_OUTCOME_NOTICE,
  toQaFeedback,
  type QaFeedback,
} from '../../features/surveys/qaFeedback';
import { listAssignedSurveys, type AssignedSurvey } from '../../features/surveys/surveyApi';
import { connectivity, type ConnectivityHint } from '../../native/connectivity';
import { FieldPhotoCapture, type CapturedFieldPhoto } from '../../native/FieldPhotoCapture';
import { geolocation } from '../../native/geolocation';
import { theme } from '../../theme';
import { BoundaryMap } from './BoundaryMap';
import { QaFeedbackPanel } from './QaFeedbackPanel';

type Screen = 'list' | 'detail' | 'camera' | 'review' | 'submitted';

const ACCURACY_LABEL: Record<AccuracyQuality, string> = {
  ACCEPTABLE: 'Within prototype threshold',
  WARNING: 'Marginal — check before relying on it',
  UNACCEPTABLE: 'Outside prototype threshold',
};

export function SurveyorHomeScreen() {
  const [screen, setScreen] = useState<Screen>('list');
  const [assignments, setAssignments] = useState<readonly AssignedSurvey[]>([]);
  const [local, setLocal] = useState<LocalSurvey | null>(null);
  const [photos, setPhotos] = useState<readonly LocalPhoto[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [notes, setNotes] = useState('');
  const [hint, setHint] = useState<ConnectivityHint | null>(null);
  // C-7: when the assignment list was last received from the server, and the copies saved on
  // this device (shown only when the server cannot be reached).
  const [listedAt, setListedAt] = useState<string | null>(null);
  const [deviceSurveys, setDeviceSurveys] = useState<readonly LocalSurvey[] | null>(null);
  // Structured QA feedback cached on this device (never derived from instruction text).
  const [deviceFeedback, setDeviceFeedback] = useState<ReadonlyMap<string, QaFeedback>>(new Map());
  const [localFeedback, setLocalFeedback] = useState<QaFeedback | null>(null);

  const geometryWarnings = useMemo(() => (local ? localGeometryWarnings(local.points) : []), [local]);

  const refreshLocal = useCallback(async (surveyId: string): Promise<void> => {
    const survey = await surveyOfflineStore.getSurvey(surveyId);
    setLocal(survey);
    setNotes(survey?.notes ?? '');
    setPhotos(await surveyOfflineStore.listPhotos(surveyId));
    setLocalFeedback(await surveyOfflineStore.getQaFeedback(surveyId));
  }, []);

  const loadAssignments = useCallback(async (): Promise<void> => {
    setLoading(true);
    try {
      const result = await liveSyncApi.getAccessToken().then(async (accessToken) => {
        if (accessToken === null) throw new Error('Your session has expired. Sign in again.');
        return listAssignedSurveys(accessToken);
      });
      if (result.ok) {
        setAssignments(result.data.items);
        setListedAt(new Date().toISOString());
        setDeviceSurveys(null);
        setMessage(null);
      } else if (result.status === 0) {
        setMessage('You are offline. Showing downloaded surveys only.');
        setDeviceSurveys(await surveyOfflineStore.listSurveys());
        setDeviceFeedback(await surveyOfflineStore.listQaFeedback());
      } else {
        setMessage(result.error);
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not reach the server.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAssignments();
    setHint(null);
    const unsubscribe = connectivity.subscribe(setHint);
    void connectivity.currentHint().then(setHint);
    return unsubscribe;
  }, [loadAssignments]);

  const openSurvey = async (assignment: AssignedSurvey): Promise<void> => {
    setBusy(true);
    setMessage(null);
    try {
      await downloadForFieldwork(surveyOfflineStore, assignment);
      setSelectedId(assignment.id);
      await refreshLocal(assignment.id);
      setScreen('detail');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not open the survey for fieldwork.');
    } finally {
      setBusy(false);
    }
  };

  /** Open a copy already saved on this device (offline); nothing is fetched or changed. */
  const openDeviceSurvey = async (surveyId: string): Promise<void> => {
    setBusy(true);
    setMessage(null);
    try {
      setSelectedId(surveyId);
      await refreshLocal(surveyId);
      setScreen('detail');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not open the saved survey.');
    } finally {
      setBusy(false);
    }
  };

  const capturePoint = async (): Promise<void> => {
    if (selectedId === null) return;
    setBusy(true);
    setMessage(null);
    try {
      const permission = await geolocation.requestPermission();
      if (permission !== 'granted') {
        setMessage(
          permission === 'restricted'
            ? 'Location is restricted on this device. Enable it in system settings to capture points.'
            : 'Location permission was denied. Capture needs your location to record a corner point.',
        );
        return;
      }
      const fix = await geolocation.getCurrentFix();
      await captureFieldPoint(surveyOfflineStore, selectedId, {
        latitude: fix.latitude,
        longitude: fix.longitude,
        accuracyM: fix.accuracyM,
        altitudeM: fix.altitudeM,
        capturedAt: fix.capturedAt,
        source: 'GNSS',
      });
      await refreshLocal(selectedId);
      const quality = accuracyQuality(fix.accuracyM);
      setMessage(
        `Point captured at ±${fix.accuracyM.toFixed(1)} m. ${ACCURACY_LABEL[quality]}. ${PROTOTYPE_ACCURACY_NOTICE}`,
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not capture a location fix. Try again in the open.');
    } finally {
      setBusy(false);
    }
  };

  const saveNotes = async (): Promise<void> => {
    if (selectedId === null) return;
    setBusy(true);
    try {
      await surveyOfflineStore.updateNotes(selectedId, notes.trim() ? notes.trim() : null);
      await refreshLocal(selectedId);
      setMessage('Survey notes saved to encrypted storage.');
    } finally {
      setBusy(false);
    }
  };

  const onPhotoCaptured = async (photo: CapturedFieldPhoto): Promise<void> => {
    if (selectedId === null) return;
    setScreen('detail');
    setBusy(true);
    try {
      await surveyOfflineStore.savePhoto({
        id: `${selectedId}-${Date.now()}`,
        surveyId: selectedId,
        filePath: photo.filePath,
        mimeType: photo.mimeType,
        sha256: null,
        capturedAt: new Date().toISOString(),
        uploaded: false,
        serverId: null,
      });
      await refreshLocal(selectedId);
      setMessage('Photo reference saved to encrypted storage and will upload in dependency order when you sync.');
    } finally {
      setBusy(false);
    }
  };

  const syncNow = async (): Promise<void> => {
    if (selectedId === null) return;
    setBusy(true);
    setMessage(null);
    try {
      await queueFieldworkSync(surveyOfflineStore, selectedId);
      const outcome = await synchronise(surveyOfflineStore, liveSyncApi);
      await refreshLocal(selectedId);
      setMessage(describeOutcome(outcome));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Sync could not complete. Your data is safe locally.');
    } finally {
      setBusy(false);
    }
  };

  const submit = async (): Promise<void> => {
    if (selectedId === null) return;
    setBusy(true);
    setMessage(null);
    try {
      await queueSubmissionWorkflow(surveyOfflineStore, selectedId);
      const outcome = await synchronise(surveyOfflineStore, liveSyncApi);
      await refreshLocal(selectedId);
      if (outcome.authRequired || outcome.conflicts.includes(selectedId)) {
        setMessage(describeOutcome(outcome));
        return;
      }
      const updated = await surveyOfflineStore.getSurvey(selectedId);
      if (updated?.state !== 'SUBMITTED_FOR_REVIEW') {
        setMessage(describeOutcome(outcome));
        return;
      }
      setScreen('submitted');
      Alert.alert('Submitted for review', 'This survey is now read-only on this device.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Submission could not complete. Your data is safe locally.');
    } finally {
      setBusy(false);
    }
  };

  if (loading && screen === 'list') {
    return <ActivityIndicator accessibilityLabel="Loading assigned surveys" style={styles.loading} />;
  }

  if (screen === 'camera' && selectedId !== null) {
    return <FieldPhotoCapture onCaptured={(photo) => void onPhotoCaptured(photo)} onCancel={() => setScreen('detail')} />;
  }

  if (screen === 'list') {
    return (
      <ScrollView contentContainerStyle={styles.page}>
        <Text style={styles.title}>My surveys</Text>
        <Text style={styles.intro}>
          Download an assignment, capture parcel corner points offline, then sync and submit for review. This
          prototype stops at review: it does not register land.
        </Text>
        <ConnectivityBanner hint={hint} />
        <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => void loadAssignments()}>
          <Text style={styles.secondaryText}>Refresh assignments</Text>
        </Pressable>
        {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
        {listedAt !== null ? (
          <Text style={styles.cardCaption}>
            Assignment list from the server at {formatRetrievedAt(listedAt) ?? listedAt}.
          </Text>
        ) : null}
        {assignments.length === 0 ? <Text style={styles.empty}>No open assignments.</Text> : null}
        {assignments.map((assignment) => {
          const feedback = toQaFeedback(assignment.qaFeedback);
          return (
            <Pressable
              key={assignment.id}
              accessibilityRole="button"
              style={styles.card}
              onPress={() => void openSurvey(assignment)}
              disabled={busy}
            >
              <Text style={styles.cardTitle}>{assignment.surveyPurpose}</Text>
              <Text style={styles.cardStatus}>{assignment.status}</Text>
              <Text style={styles.cardCaption}>
                {assignment.pointCount} point(s) on server · version {assignment.version}
              </Text>
              {feedback !== null ? (
                <QaFeedbackPanel view={feedbackView(feedback, 'SERVER', listedAt)} />
              ) : null}
              {assignment.assignmentInstructions ? (
                <Text style={styles.cardCaption}>Instructions: {assignment.assignmentInstructions}</Text>
              ) : null}
            </Pressable>
          );
        })}
        {deviceSurveys !== null ? (
          <View style={styles.panel}>
            <Text style={styles.subtitle}>Saved on this device</Text>
            <Text style={styles.cardCaption}>
              Encrypted copies from earlier downloads. They may be out of date until the server can be reached.
            </Text>
            {deviceSurveys.length === 0 ? (
              <Text style={styles.empty}>No surveys are saved on this device.</Text>
            ) : null}
            {deviceSurveys.map((survey) => {
              const feedback = deviceFeedback.get(survey.id) ?? null;
              return (
                <Pressable
                  key={survey.id}
                  accessibilityRole="button"
                  style={styles.card}
                  onPress={() => void openDeviceSurvey(survey.id)}
                  disabled={busy}
                >
                  <Text style={styles.cardTitle}>Survey {survey.id.slice(0, 8)}…</Text>
                  <Text style={styles.cardStatus}>State on this device: {survey.state}</Text>
                  <Text style={styles.cardCaption}>
                    {survey.points.length} point(s) on this device · version {survey.serverVersion}
                  </Text>
                  {feedback !== null ? (
                    <QaFeedbackPanel
                      view={feedbackView(
                        feedback,
                        'DEVICE',
                        null,
                        survey.state === 'SUBMITTED_FOR_REVIEW' ? 'SUBMITTED' : 'OPEN',
                      )}
                    />
                  ) : null}
                </Pressable>
              );
            })}
          </View>
        ) : null}
      </ScrollView>
    );
  }

  if (local === null) return null;
  const isSubmitted = local.state === 'SUBMITTED_FOR_REVIEW';

  if (screen === 'submitted' || isSubmitted) {
    return (
      <ScrollView contentContainerStyle={styles.page}>
        <Pressable accessibilityRole="button" onPress={() => { setScreen('list'); void loadAssignments(); }}>
          <Text style={styles.back}>← My surveys</Text>
        </Pressable>
        <Text style={styles.title}>Submitted for review</Text>
        <Text style={styles.submitted}>This survey is read-only. No further field edits are possible on this device.</Text>
        <Text style={styles.cardCaption}>{SUBMITTED_OUTCOME_NOTICE}</Text>
        {localFeedback !== null ? (
          <QaFeedbackPanel view={feedbackView(localFeedback, 'DEVICE', null, 'SUBMITTED')} standalone />
        ) : null}
        <SurveyFacts local={local} photos={photos} />
        <BoundaryMap points={local.points} />
      </ScrollView>
    );
  }

  if (screen === 'review') {
    const canSubmit = local.points.length >= 3 && geometryWarnings.length === 0;
    return (
      <ScrollView contentContainerStyle={styles.page}>
        <Pressable accessibilityRole="button" onPress={() => setScreen('detail')}>
          <Text style={styles.back}>← Back to capture</Text>
        </Pressable>
        <Text style={styles.title}>Review before submission</Text>
        <SurveyFacts local={local} photos={photos} />
        <View style={styles.panel}>
          <Text style={styles.subtitle}>Local checks (advisory)</Text>
          <Text style={styles.cardCaption}>
            These are device-side hints only. PostGIS on the server is the authority on geometry validity.
          </Text>
          {geometryWarnings.length === 0
            ? <Text style={styles.ok}>No local geometry warnings.</Text>
            : geometryWarnings.map((warning) => <Text key={warning} style={styles.warn}>{warning}</Text>)}
        </View>
        <BoundaryMap points={local.points} />
        {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
        <Pressable
          accessibilityRole="button"
          style={[styles.primary, !canSubmit && styles.disabled]}
          onPress={() => void submit()}
          disabled={busy || !canSubmit}
        >
          <Text style={styles.primaryText}>
            {busy ? 'Submitting…' : canSubmit ? 'Submit for review' : 'Capture at least three valid points'}
          </Text>
        </Pressable>
      </ScrollView>
    );
  }

  const latest = local.points[local.points.length - 1];
  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Pressable accessibilityRole="button" onPress={() => { setScreen('list'); void loadAssignments(); }}>
        <Text style={styles.back}>← My surveys</Text>
      </Pressable>
      <Text style={styles.title}>Field capture</Text>
      <Text style={styles.status}>State: {local.state}</Text>
      <ConnectivityBanner hint={hint} />
      {local.lastError ? <Text style={styles.warn}>Attention: {local.lastError}</Text> : null}
      {localFeedback !== null ? (
        <QaFeedbackPanel view={feedbackView(localFeedback, 'DEVICE')} standalone />
      ) : null}
      <Text style={styles.notice}>{PROTOTYPE_ACCURACY_NOTICE}</Text>

      <View style={styles.panel}>
        <Text style={styles.subtitle}>Boundary points ({local.points.length})</Text>
        <BoundaryMap points={local.points} />
        {latest ? (
          <Text style={styles.cardCaption}>
            Last: {latest.latitude.toFixed(6)}, {latest.longitude.toFixed(6)} · ±
            {latest.horizontalAccuracyM === null ? '—' : latest.horizontalAccuracyM.toFixed(1)} m ·{' '}
            {ACCURACY_LABEL[accuracyQuality(latest.horizontalAccuracyM)]}
          </Text>
        ) : <Text style={styles.cardCaption}>No points captured yet.</Text>}
        <Pressable accessibilityRole="button" style={styles.primary} onPress={() => void capturePoint()} disabled={busy}>
          <Text style={styles.primaryText}>{busy ? 'Working…' : 'Capture GPS point'}</Text>
        </Pressable>
      </View>

      <View style={styles.panel}>
        <Text style={styles.subtitle}>Photos ({photos.length})</Text>
        {photos.map((photo) => (
          <Text key={photo.id} style={styles.cardCaption} numberOfLines={1}>
            {photo.uploaded
              ? `✓ uploaded · ${photo.sha256?.slice(0, 12) ?? ''}…`
              : '• queued locally; sync uploads it after points and before submission'}
          </Text>
        ))}
        <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => setScreen('camera')} disabled={busy}>
          <Text style={styles.secondaryText}>Add a parcel photo</Text>
        </Pressable>
      </View>

      <View style={styles.panel}>
        <Text style={styles.subtitle}>Survey notes</Text>
        <TextInput
          accessibilityLabel="Survey notes"
          multiline
          style={[styles.input, styles.multiline]}
          value={notes}
          onChangeText={setNotes}
        />
        <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => void saveNotes()} disabled={busy}>
          <Text style={styles.secondaryText}>Save notes</Text>
        </Pressable>
      </View>

      {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
      <Pressable accessibilityRole="button" style={styles.secondary} onPress={() => void syncNow()} disabled={busy}>
        <Text style={styles.secondaryText}>{busy ? 'Syncing…' : 'Sync fieldwork now'}</Text>
      </Pressable>
      <Pressable accessibilityRole="button" style={styles.primary} onPress={() => setScreen('review')} disabled={busy}>
        <Text style={styles.primaryText}>Review and submit</Text>
      </Pressable>
    </ScrollView>
  );
}

function ConnectivityBanner({ hint }: { hint: ConnectivityHint | null }) {
  if (hint === null) return null;
  return (
    <Text style={styles.connectivity}>
      {hint.likelyOnline ? 'Likely online' : 'Likely offline'} ({hint.transport}
      {hint.expensive ? ', metered' : ''}). Advisory only — sync still verifies with the server.
    </Text>
  );
}

function SurveyFacts({ local, photos }: { local: LocalSurvey; photos: readonly LocalPhoto[] }) {
  return (
    <View style={styles.panel}>
      <Text style={styles.cardCaption}>Points: {local.points.length}</Text>
      <Text style={styles.cardCaption}>Photos: {photos.length} ({photos.filter((photo) => photo.uploaded).length} uploaded)</Text>
      <Text style={styles.cardCaption}>Server version: {local.serverVersion}</Text>
      <Text style={styles.cardCaption}>Last successful sync: {local.lastSuccessfulSyncAt ?? 'never'}</Text>
      {local.notes ? <Text style={styles.cardCaption}>Notes: {local.notes}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  page: { backgroundColor: theme.colour.page, gap: theme.spacing.md, padding: theme.spacing.md, paddingBottom: theme.spacing.xl },
  loading: { flex: 1, backgroundColor: theme.colour.page },
  title: { color: theme.colour.ink, fontSize: theme.fontSize.title, fontWeight: '700' },
  subtitle: { color: theme.colour.ink, fontSize: theme.fontSize.subtitle, fontWeight: '700' },
  intro: { color: theme.colour.inkMuted, fontSize: theme.fontSize.body, lineHeight: 22 },
  notice: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, fontSize: theme.fontSize.small, fontWeight: '700', padding: theme.spacing.sm },
  connectivity: { color: theme.colour.inkMuted, fontSize: theme.fontSize.small },
  primary: { alignItems: 'center', backgroundColor: theme.colour.accent, borderRadius: theme.radius.md, padding: theme.spacing.md },
  primaryText: { color: theme.colour.onAccent, fontWeight: '700' },
  disabled: { opacity: 0.5 },
  secondary: { alignItems: 'center', borderColor: theme.colour.accent, borderRadius: theme.radius.md, borderWidth: 1, padding: theme.spacing.md },
  secondaryText: { color: theme.colour.accent, fontWeight: '700' },
  card: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.xs, padding: theme.spacing.md },
  panel: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.sm, padding: theme.spacing.md },
  cardTitle: { color: theme.colour.ink, fontSize: theme.fontSize.body, fontWeight: '700' },
  cardStatus: { color: theme.colour.accent, fontWeight: '700' },
  cardCaption: { color: theme.colour.inkMuted, fontSize: theme.fontSize.small, lineHeight: 18 },
  empty: { color: theme.colour.inkMuted, fontSize: theme.fontSize.body },
  message: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, padding: theme.spacing.sm },
  back: { color: theme.colour.accent, fontWeight: '700' },
  status: { color: theme.colour.accent, fontWeight: '700' },
  submitted: { color: theme.colour.warningInk, fontWeight: '700' },
  ok: { color: theme.colour.up, fontWeight: '700' },
  warn: { color: theme.colour.down, fontWeight: '700' },
  input: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.ink, minHeight: 44, padding: theme.spacing.sm },
  multiline: { minHeight: 88, textAlignVertical: 'top' },
});
