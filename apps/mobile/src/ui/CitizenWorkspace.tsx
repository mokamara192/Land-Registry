import { useEffect, useRef, useState } from "react";
import { Modal, ScrollView, Text, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as SecureStore from "expo-secure-store";
import { Session } from "../native/auth.ts";
import { CitizenClient } from "../native/citizen.ts";
import {
  advanceReadMarker, caseStateLabel, citizenErrorMessage, parseVerificationReference,
  unreadCount, verificationOutcomeLabel,
} from "../domain/citizen.ts";
import type {
  CaseHistory, CaseSummary, CertificateItem, NotificationItem, PropertyItem, VerificationResult,
} from "../domain/citizen.ts";
import { SyncFailure } from "../domain/sync.ts";
import { Button, Card, Copy, Heading, Busy, Input, styles } from "./components.tsx";

type Screen = "home" | "applications" | "case" | "properties" | "certificates" | "notifications" | "verify";
type OpenCase = { summary: CaseSummary; history: CaseHistory["items"] };

const readMarkerKey = (principalId: string) => `citizen.last-seen.${principalId}`;

export function CitizenWorkspace({ onExit, obscured }: { onExit(): void; obscured: boolean }) {
  const [session, setSession] = useState<Session | null>(null);
  const [client, setClient] = useState<CitizenClient | null>(null);
  const [screen, setScreen] = useState<Screen>("home");
  const [applications, setApplications] = useState<CaseSummary[]>([]);
  const [properties, setProperties] = useState<PropertyItem[]>([]);
  const [certificates, setCertificates] = useState<CertificateItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [lastSeen, setLastSeen] = useState<string | null>(null);
  const [openCase, setOpenCase] = useState<OpenCase | null>(null);
  const [verification, setVerification] = useState<VerificationResult | null>(null);
  const [manual, setManual] = useState("");
  const [scanner, setScanner] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [permission, requestPermission] = useCameraPermissions();
  const background = useRef<ReturnType<typeof setTimeout> | null>(null);
  const handled = useRef(false);

  function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError("");
    void action().catch(failure => setError(
      failure instanceof SyncFailure ? citizenErrorMessage(failure.status)
        : failure instanceof Error ? failure.message : "The action could not finish.",
    )).finally(() => setBusy(false));
  }

  async function refresh(active: Session, transport: CitizenClient) {
    const [apps, held, issued, feed] = await Promise.all([
      transport.applications(), transport.properties(), transport.certificates(), transport.notifications(),
    ]);
    const marker = await SecureStore.getItemAsync(readMarkerKey(active.principal.id));
    setApplications(apps); setProperties(held); setCertificates(issued); setNotifications(feed);
    setLastSeen(marker ?? null);
  }

  function signIn() {
    return run(async () => {
      const active = await Session.signIn();
      const transport = new CitizenClient(active);
      setSession(active); setClient(transport);
      await refresh(active, transport);
      setScreen("home");
    });
  }

  function reload() {
    if (!session || !client) return signIn();
    return run(() => refresh(session, client));
  }

  function signOut() {
    const active = session; setSession(null); setClient(null);
    setApplications([]); setProperties([]); setCertificates([]); setNotifications([]);
    setLastSeen(null); setOpenCase(null); setVerification(null); setScreen("home");
    void active?.logout().catch(() => {});
    onExit();
  }

  function open(summary: CaseSummary) {
    if (!client) return;
    run(async () => {
      const [detail, history] = await Promise.all([
        client.caseDetail(summary.caseId), client.caseHistory(summary.caseId),
      ]);
      setOpenCase({ summary: detail, history });
      setScreen("case");
    });
  }

  function verify(raw: string) {
    if (!client) return signIn();
    return run(async () => {
      const reference = parseVerificationReference(raw);
      setVerification(await client.verify(reference));
      setScreen("verify");
    });
  }

  function markRead() {
    if (!session) return;
    const marker = advanceReadMarker(lastSeen, notifications);
    setLastSeen(marker);
    if (marker) void SecureStore.setItemAsync(readMarkerKey(session.principal.id), marker).catch(() => {});
  }

  useEffect(() => {
    if (!obscured) {
      if (background.current) clearTimeout(background.current);
      background.current = null;
      return;
    }
    background.current = setTimeout(() => { void activeLogout(); }, 30_000);
    return () => { if (background.current) clearTimeout(background.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [obscured]);

  async function activeLogout() {
    const active = session; setSession(null); setClient(null);
    setApplications([]); setProperties([]); setCertificates([]); setNotifications([]);
    setOpenCase(null); setVerification(null); setScreen("home");
    await active?.logout().catch(() => {});
  }

  const unread = unreadCount(notifications, lastSeen);

  return <View style={{ flex: 1 }}>
    <View style={{ flex: 1, opacity: obscured ? 0 : 1 }} pointerEvents={obscured ? "none" : "auto"}
      accessibilityElementsHidden={obscured} importantForAccessibility={obscured ? "no-hide-descendants" : "auto"}>
      <View style={styles.header}>
        <Text style={styles.eyebrow}>SIERRA LEONE · LAND REGISTRY</Text>
        <Text style={styles.title}>My records</Text>
        <Text style={styles.subtitle}>Synthetic development · citizen workspace</Text>
      </View>
      <ScrollView contentContainerStyle={styles.content}>
        {error ? <Text accessibilityLiveRegion="assertive" style={styles.error}>{error}</Text> : null}
        {busy && <Busy message="Contacting the registry…"/>}
        {!session ? <Card>
          <Heading>Your land records, in one place</Heading>
          <Copy>Sign in to follow your applications, see registered properties and certificates, read case updates and verify certificate QR codes.</Copy>
          <Button title="Sign in securely" disabled={busy} onPress={signIn}/>
          <Copy>Records are read-only. Registration, issuance and legal decisions remain with authorized registry officers.</Copy>
        </Card> : screen === "home" ? <>
          <Card>
            <Heading>Welcome</Heading>
            <Copy>{applications.length} applications · {properties.length} properties · {certificates.length} certificates</Copy>
            <Button title="Refresh records" secondary disabled={busy} onPress={reload}/>
            <Button title="Sign out" secondary disabled={busy} onPress={signOut}/>
            <Button title="Switch workspace" secondary disabled={busy} onPress={signOut}/>
          </Card>
          <Heading>Applications</Heading>
          <Card>
            <Copy>Follow every application filed for you and its current stage.</Copy>
            <Button title="Open applications" disabled={busy} onPress={() => setScreen("applications")}/>
          </Card>
          <Heading>Properties</Heading>
          <Card>
            <Copy>Registered rights held by you, with the current legal effect.</Copy>
            <Button title="Open properties" disabled={busy} onPress={() => setScreen("properties")}/>
          </Card>
          <Heading>Certificates</Heading>
          <Card>
            <Copy>Certificates recorded for your properties, when issued.</Copy>
            <Button title="Open certificates" disabled={busy} onPress={() => setScreen("certificates")}/>
          </Card>
          <Heading>Updates</Heading>
          <Card>
            <Copy>{unread ? `${unread} unread case updates.` : "Case updates for your applications."}</Copy>
            <Button title="Open notifications" disabled={busy} onPress={() => setScreen("notifications")}/>
          </Card>
          <Heading>Verify a QR code</Heading>
          <Card>
            <Copy>Scan the QR code printed on a certificate to check it against the registry.</Copy>
            <Button title="Scan verification code" disabled={busy} onPress={() => run(async () => {
              if (!permission?.granted && !(await requestPermission()).granted) throw new Error("Camera access is needed to scan a QR code.");
              handled.current = false; setScanner(true);
            })}/>
          </Card>
        </> : screen === "applications" ? <>
          <Button title="Back to overview" secondary disabled={busy} onPress={() => setScreen("home")}/>
          <Heading>Your applications</Heading>
          {!applications.length && <Copy>Applications filed on your behalf appear here once the registry records them.</Copy>}
          {applications.map(item => <Card key={item.caseId}>
            <Heading>{item.reference}</Heading>
            <Copy>{caseStateLabel(item.state)} · record {item.recordState.replaceAll("_", " ")}</Copy>
            {item.officialNumber && <Copy>Official number {item.officialNumber}</Copy>}
            <Button title="Track this application" disabled={busy} onPress={() => open(item)}/>
          </Card>)}
        </> : screen === "case" && openCase ? <>
          <Button title="Back to applications" secondary disabled={busy} onPress={() => setScreen("applications")}/>
          <Card>
            <Heading>{openCase.summary.reference}</Heading>
            <Copy>Status: {caseStateLabel(openCase.summary.state)}</Copy>
            <Copy>Record: {openCase.summary.recordState.replaceAll("_", " ")} · legal effect {openCase.summary.legalEffect.replaceAll("_", " ")}</Copy>
            <Copy>Certificate: {openCase.summary.certificateStatus.replaceAll("_", " ")}</Copy>
            {openCase.summary.officialNumber && <Copy>Official number {openCase.summary.officialNumber}</Copy>}
            <Copy>Synthetic development record. Legal registration is confirmed only by the registry.</Copy>
          </Card>
          <Heading>Tracking history</Heading>
          {!openCase.history.length && <Copy>No recorded steps yet.</Copy>}
          {openCase.history.slice().reverse().map(step => <Card key={step.version}>
            <Heading>{caseStateLabel(step.toState)}</Heading>
            <Copy>{step.action.replaceAll("_", " ")} · {new Date(step.recordedAt).toLocaleString()}</Copy>
            {step.fromState && <Copy>From {caseStateLabel(step.fromState)}</Copy>}
          </Card>)}
        </> : screen === "properties" ? <>
          <Button title="Back to overview" secondary disabled={busy} onPress={() => setScreen("home")}/>
          <Heading>Your properties</Heading>
          {!properties.length && <Copy>No registered rights are linked to your account yet.</Copy>}
          {properties.map(item => <Card key={item.entryId}>
            <Heading>{item.officialNumber ?? "Registered parcel"}</Heading>
            <Copy>{item.rightKind.replaceAll("_", " ")} · {item.interestModel.toLowerCase()} interest · {item.legalEffect === "OPERATIVE" ? "operative now" : "recorded, pending effect"}</Copy>
            <Copy>{item.tenureTypeLabel}{item.fractionNumerator ? ` · share ${item.fractionNumerator}/${item.fractionDenominator}` : ""}</Copy>
            <Copy>Holder capacity {item.capacityCode.replaceAll("_", " ").toLowerCase()} · record {item.recordState.replaceAll("_", " ")}</Copy>
          </Card>)}
        </> : screen === "certificates" ? <>
          <Button title="Back to overview" secondary disabled={busy} onPress={() => setScreen("home")}/>
          <Heading>Your certificates</Heading>
          {!certificates.length && <Copy>No certificates are recorded for your properties yet. Issuance happens through the registry.</Copy>}
          {certificates.map(item => <Card key={item.certificateId}>
            <Heading>{item.certificateNumber ?? "Certificate in preparation"}</Heading>
            <Copy>{item.lifecycleState ? (item.lifecycleState === "VALID" ? "Valid" : item.lifecycleState.toLowerCase()) : `Preparation ${item.preparationState.toLowerCase()}`}</Copy>
            {item.issuedAt && <Copy>Issued {new Date(item.issuedAt).toLocaleDateString()}</Copy>}
            {item.publishedAt && <Copy>Published {new Date(item.publishedAt).toLocaleDateString()}</Copy>}
            {item.publishedAt && <Button title="Verify this certificate" disabled={busy} onPress={() => verify(item.verificationReference)}/>}
          </Card>)}
        </> : screen === "notifications" ? <>
          <Button title="Back to overview" secondary disabled={busy} onPress={() => setScreen("home")}/>
          <Heading>Case updates</Heading>
          {!notifications.length && <Copy>Updates about your applications will appear here.</Copy>}
          {unread > 0 && <Copy>{unread} unread updates.</Copy>}
          {notifications.map(item => <Card key={item.id}>
            <Heading>{caseStateLabel(item.toState)}</Heading>
            <Copy>{item.reference} · {item.action.replaceAll("_", " ")} · {new Date(item.recordedAt).toLocaleString()}</Copy>
            {item.fromState && <Copy>Previous stage: {caseStateLabel(item.fromState)}</Copy>}
          </Card>)}
          {notifications.length > 0 && <Button title="Mark all as read" secondary disabled={busy} onPress={markRead}/>}
        </> : screen === "verify" ? <>
          <Button title="Back to overview" secondary disabled={busy} onPress={() => setScreen("home")}/>
          <Heading>Verification result</Heading>
          {verification ? <Card>
            <Heading>{verificationOutcomeLabel(verification.outcome)}</Heading>
            {verification.certificateNumber && <Copy>Certificate {verification.certificateNumber}</Copy>}
            {verification.issuedAt && <Copy>Issued {new Date(verification.issuedAt).toLocaleDateString()}</Copy>}
            <Copy>Reference {verification.reference}</Copy>
            <Copy>{verification.proofCheckedAt ? `Proof checked ${new Date(verification.proofCheckedAt).toLocaleString()}` : "Registry status only; no blockchain or document proof is claimed here."}</Copy>
            <Copy>Synthetic development verification.</Copy>
          </Card> : <Copy>Scan a certificate QR code or enter its reference.</Copy>}
          <Input label="Verification reference (UUID)" value={manual} onChangeText={setManual} maxLength={64}/>
          <Button title="Verify reference" disabled={busy || !manual.trim()} onPress={() => verify(manual)}/>
          <Button title="Scan QR code" secondary disabled={busy} onPress={() => run(async () => {
            if (!permission?.granted && !(await requestPermission()).granted) throw new Error("Camera access is needed to scan a QR code.");
            handled.current = false; setScanner(true);
          })}/>
        </> : null}
      </ScrollView>
    </View>
    {obscured && <View style={{ position: "absolute", top: 0, bottom: 0, left: 0, right: 0, backgroundColor: "#f4f6ef", justifyContent: "center", padding: 24 }}>
      <Text style={styles.title}>Registry protected</Text>
    </View>}
    <Modal visible={scanner && !obscured} onRequestClose={() => setScanner(false)}>
      <CameraView style={{ flex: 1 }} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
        onBarcodeScanned={event => {
          if (handled.current) return;
          handled.current = true; setScanner(false);
          void verify(event.data);
        }}/>
      <View style={styles.content}>
        <Copy>Point the camera at the QR code printed on the certificate.</Copy>
        <Button title="Cancel scan" secondary onPress={() => setScanner(false)}/>
      </View>
    </Modal>
  </View>;
}

