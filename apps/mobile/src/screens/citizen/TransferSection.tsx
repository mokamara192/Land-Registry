import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { newIdempotencyKey } from '../../features/surveys/idempotency';
import {
  MAX_NOTES_LENGTH,
  canCancel,
  cancelTransfer,
  getMyRecipientCode,
  isRecipientCode,
  listMyHoldings,
  listMyTransfers,
  normaliseRecipientCode,
  requestTransfer,
  resolveRecipient,
  transferProblemText,
  type CitizenTransfer,
  type Holding,
  type RecipientPreview,
} from '../../features/transfers/transferApi';
import { theme } from '../../theme';

/**
 * "My parcels and transfers" (PR1-M9): the citizen's current holdings, their own
 * recipient code, a transfer request with an explicit review step, and the
 * status and history of their transfers (outgoing, and incoming once approved).
 *
 * One shared component for Android and iOS: no Platform branching, no native
 * module (ADR-0011). The device decides nothing; the API checks ownership,
 * eligibility and the recipient. ANDROID NATIVE FIELD VALIDATION PENDING.
 * IOS DEVICE VALIDATION PENDING.
 *
 * A transfer here is a prototype workflow record, NOT a legally binding
 * conveyance. Transferee consent and every legal formality are not captured:
 * LEGAL VALIDATION REQUIRED.
 */

type Load =
  | { readonly state: 'loading' }
  | { readonly state: 'error'; readonly error: string }
  | {
      readonly state: 'loaded';
      readonly holdings: readonly Holding[];
      readonly transfers: readonly CitizenTransfer[];
      readonly code: string | null;
    };

interface Draft {
  readonly holding: Holding;
  readonly code: string;
  readonly notes: string;
  readonly preview: RecipientPreview | null;
  /** Generated once when the draft is reviewed and reused on every retry. */
  readonly key: string | null;
}

const NOTICE =
  'PROTOTYPE — a transfer here is NOT a legally binding conveyance and does not transfer land. ' +
  'LEGAL VALIDATION REQUIRED for every real transfer formality.';

export function TransferSection({ getToken }: { readonly getToken: () => Promise<string> }) {
  const [load, setLoad] = useState<Load>({ state: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoad({ state: 'loading' });
    const run = async (): Promise<void> => {
      try {
        const token = await getToken();
        const [holdings, transfers, code] = await Promise.all([
          listMyHoldings(token),
          listMyTransfers(token),
          getMyRecipientCode(token),
        ]);
        if (!active) return;
        if (!holdings.ok) {
          setLoad({ state: 'error', error: holdings.error });
          return;
        }
        if (!transfers.ok) {
          setLoad({ state: 'error', error: transfers.error });
          return;
        }
        setLoad({
          state: 'loaded',
          holdings: holdings.data,
          transfers: transfers.data,
          code: code.ok ? code.data : null,
        });
      } catch (error) {
        if (active) {
          setLoad({ state: 'error', error: error instanceof Error ? error.message : 'Loading failed.' });
        }
      }
    };
    void run();
    return () => {
      active = false;
    };
    // Reloads only on mount or an explicit refresh. getToken is deliberately not
    // a dependency: it is a fresh closure on every parent render.
  }, [attempt]);

  const reload = (): void => setAttempt((current) => current + 1);

  const begin = (holding: Holding): void => {
    setMessage(null);
    setDraft({ holding, code: '', notes: '', preview: null, key: null });
  };

  /** Step 1 -> 2: confirm the recipient (masked name only) before anything is submitted. */
  const review = async (): Promise<void> => {
    if (draft === null) return;
    setMessage(null);
    if (!isRecipientCode(draft.code)) {
      setMessage('Enter the recipient code exactly as the recipient gave it (RCP-XXXX-XXXX-XXXX).');
      return;
    }
    if (draft.notes.length > MAX_NOTES_LENGTH) {
      setMessage(`Notes are limited to ${MAX_NOTES_LENGTH} characters.`);
      return;
    }
    setBusy(true);
    try {
      const preview = await resolveRecipient(draft.code, await getToken());
      if (!preview.ok) {
        setMessage(preview.error);
        return;
      }
      setDraft({
        ...draft,
        code: normaliseRecipientCode(draft.code),
        preview: preview.data,
        key: draft.key ?? newIdempotencyKey('transfer'),
      });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'The recipient could not be checked.');
    } finally {
      setBusy(false);
    }
  };

  /** Step 2: submit. A retry after a lost response reuses the same key. */
  const submit = async (): Promise<void> => {
    if (draft === null || draft.preview === null || draft.key === null) return;
    const stateRef = draft.holding.ownershipStateRef;
    if (stateRef === null) {
      setMessage('The current ownership could not be confirmed. Refresh and try again.');
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const result = await requestTransfer(
        {
          parcelId: draft.holding.parcelId,
          recipientCode: draft.code,
          expectedOwnershipStateRef: stateRef,
          notes: draft.notes.trim() ? draft.notes.trim() : null,
        },
        draft.key,
        await getToken(),
      );
      if (!result.ok) {
        // The draft and its key are kept, so "Submit" again is a safe retry.
        setMessage(result.status === 0 ? `${result.error} Your request was kept; try again.` : result.error);
        return;
      }
      setDraft(null);
      setMessage(
        `Transfer ${result.data.transferRef} submitted. An officer will review it. Ownership does not change until it is approved.`,
      );
      reload();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'The transfer could not be submitted.');
    } finally {
      setBusy(false);
    }
  };

  const cancel = async (transfer: CitizenTransfer): Promise<void> => {
    setBusy(true);
    setMessage(null);
    try {
      const result = await cancelTransfer(transfer, await getToken());
      setMessage(result.ok ? `Transfer ${result.data.transferRef} cancelled.` : result.error);
      if (result.ok) reload();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'The transfer could not be cancelled.');
    } finally {
      setBusy(false);
    }
  };

  if (load.state === 'loading') {
    return <ActivityIndicator accessibilityLabel="Loading your parcels and transfers" />;
  }
  if (load.state === 'error') {
    return (
      <View style={styles.box}>
        <Text style={styles.subtitle}>My parcels and transfers</Text>
        <Text accessibilityLiveRegion="polite" style={styles.message}>{load.error}</Text>
        <Pressable accessibilityRole="button" style={styles.secondary} onPress={reload}>
          <Text style={styles.secondaryText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  if (draft !== null) {
    const reviewing = draft.preview !== null;
    return (
      <View style={styles.box}>
        <Text style={styles.subtitle}>{reviewing ? 'Review the transfer' : 'Request a transfer'}</Text>
        <Text accessibilityRole="text" style={styles.banner}>{NOTICE}</Text>
        <Text style={styles.caption}>Parcel: {draft.holding.parcelRef} · whole share {draft.holding.share}</Text>
        {reviewing ? (
          <>
            <Text style={styles.caption}>To: {draft.preview?.maskedName ?? 'Name not available'} (masked)</Text>
            <Text style={styles.caption}>Recipient code: {draft.code}</Text>
            <Text style={styles.caption}>Notes: {draft.notes.trim() ? draft.notes.trim() : 'None'}</Text>
            <Text style={styles.caption}>
              Check the masked name is the person you intend. The prototype does not record their
              consent or any legal formality (LEGAL VALIDATION REQUIRED).
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ disabled: busy, busy }}
              style={styles.primary}
              disabled={busy}
              onPress={() => void submit()}
            >
              <Text style={styles.primaryText}>{busy ? 'Submitting…' : 'Submit transfer request'}</Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              style={styles.secondary}
              disabled={busy}
              onPress={() => setDraft({ ...draft, preview: null })}
            >
              <Text style={styles.secondaryText}>Edit</Text>
            </Pressable>
          </>
        ) : (
          <>
            <View style={styles.field}>
              <Text style={styles.label}>Recipient code</Text>
              <TextInput
                accessibilityLabel="Recipient code"
                autoCapitalize="characters"
                autoCorrect={false}
                style={styles.input}
                value={draft.code}
                onChangeText={(code) => setDraft({ ...draft, code, key: null })}
              />
            </View>
            <View style={styles.field}>
              <Text style={styles.label}>Notes for the registry office (optional)</Text>
              <TextInput
                accessibilityLabel="Notes for the registry office"
                multiline
                maxLength={MAX_NOTES_LENGTH}
                style={[styles.input, styles.multiline]}
                value={draft.notes}
                onChangeText={(notes) => setDraft({ ...draft, notes, key: null })}
              />
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ disabled: busy, busy }}
              style={styles.primary}
              disabled={busy}
              onPress={() => void review()}
            >
              <Text style={styles.primaryText}>{busy ? 'Checking…' : 'Check recipient and review'}</Text>
            </Pressable>
          </>
        )}
        <Pressable accessibilityRole="button" style={styles.secondary} disabled={busy} onPress={() => setDraft(null)}>
          <Text style={styles.secondaryText}>Back</Text>
        </Pressable>
        {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
      </View>
    );
  }

  return (
    <View style={styles.box}>
      <Text style={styles.subtitle}>My parcels and transfers</Text>
      <Text accessibilityRole="text" style={styles.banner}>{NOTICE}</Text>
      {load.code !== null ? (
        <Text style={styles.caption}>
          Your recipient code: {load.code}. Give it only to someone who intends to transfer a
          prototype parcel to you; it reveals no contact details.
        </Text>
      ) : null}
      {message ? <Text accessibilityLiveRegion="polite" style={styles.message}>{message}</Text> : null}
      {load.holdings.length === 0 ? (
        <Text style={styles.caption}>You hold no registered prototype parcel.</Text>
      ) : null}
      {load.holdings.map((holding) => (
        <View key={holding.parcelId} style={styles.card}>
          <Text style={styles.cardTitle}>{holding.parcelRef}</Text>
          <Text style={styles.caption}>
            {[holding.community, holding.district].filter((part) => part).join(', ')} · share{' '}
            {holding.share} · owner since {holding.ownedSince}
          </Text>
          <Text style={styles.caption}>Integrity record: {holding.integrityRecordLabel}</Text>
          {holding.activeTransfer !== null ? (
            <Text style={styles.status}>
              Transfer {holding.activeTransfer.transferRef}: {holding.activeTransfer.statusLabel}
            </Text>
          ) : null}
          {holding.canRequestTransfer ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Request a transfer of ${holding.parcelRef}`}
              style={styles.secondary}
              onPress={() => begin(holding)}
            >
              <Text style={styles.secondaryText}>Request a transfer</Text>
            </Pressable>
          ) : (
            holding.transferProblems.map((problem) => (
              <Text key={problem} style={styles.caption}>
                Transfer not available: {transferProblemText(problem)}
              </Text>
            ))
          )}
        </View>
      ))}
      <Text style={styles.label}>My transfers</Text>
      {load.transfers.length === 0 ? <Text style={styles.caption}>No transfers yet.</Text> : null}
      {load.transfers.map((transfer) => (
        <View key={transfer.id} style={styles.card}>
          <Text style={styles.cardTitle}>
            {transfer.transferRef} · {transfer.parcelRef}
          </Text>
          <Text style={styles.status}>{transfer.statusLabel}</Text>
          <Text style={styles.caption}>
            {transfer.direction === 'OUTGOING' ? 'To' : 'From'}:{' '}
            {transfer.counterpartMaskedName ?? 'Not shown'} (masked) · requested{' '}
            {transfer.requestedAt.slice(0, 10)}
            {transfer.effectiveDate !== null ? ` · effective ${transfer.effectiveDate}` : ''}
          </Text>
          {transfer.rejectionReason !== null ? (
            <Text style={styles.caption}>Reason: {transfer.rejectionReason}</Text>
          ) : null}
          {transfer.status === 'APPROVED' ? (
            <>
              <Text style={styles.caption}>Integrity record: {transfer.integrityRecordLabel}</Text>
              {transfer.replacementCertificateLabel !== null ? (
                <Text style={styles.caption}>{transfer.replacementCertificateLabel}</Text>
              ) : null}
            </>
          ) : null}
          {canCancel(transfer) ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Cancel transfer ${transfer.transferRef}`}
              style={styles.secondary}
              disabled={busy}
              onPress={() => void cancel(transfer)}
            >
              <Text style={styles.secondaryText}>Cancel this request</Text>
            </Pressable>
          ) : null}
        </View>
      ))}
      <Pressable accessibilityRole="button" style={styles.secondary} onPress={reload}>
        <Text style={styles.secondaryText}>Refresh</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.sm, padding: theme.spacing.md },
  subtitle: { color: theme.colour.ink, fontSize: theme.fontSize.subtitle, fontWeight: '700' },
  banner: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, fontSize: theme.fontSize.small, fontWeight: '700', padding: theme.spacing.sm },
  caption: { color: theme.colour.inkMuted, fontSize: theme.fontSize.small, lineHeight: 18 },
  card: { borderColor: theme.colour.border, borderRadius: theme.radius.md, borderWidth: 1, gap: theme.spacing.xs, padding: theme.spacing.sm },
  cardTitle: { color: theme.colour.ink, fontSize: theme.fontSize.body, fontWeight: '700' },
  status: { color: theme.colour.accent, fontWeight: '700' },
  label: { color: theme.colour.ink, fontSize: theme.fontSize.small, fontWeight: '700' },
  field: { gap: theme.spacing.xs },
  input: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.ink, minHeight: 44, padding: theme.spacing.sm },
  multiline: { minHeight: 88, textAlignVertical: 'top' },
  primary: { alignItems: 'center', backgroundColor: theme.colour.accent, borderRadius: theme.radius.md, padding: theme.spacing.md },
  primaryText: { color: theme.colour.onAccent, fontWeight: '700' },
  secondary: { alignItems: 'center', borderColor: theme.colour.accent, borderRadius: theme.radius.md, borderWidth: 1, padding: theme.spacing.md },
  secondaryText: { color: theme.colour.accent, fontWeight: '700' },
  message: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, padding: theme.spacing.sm },
});
