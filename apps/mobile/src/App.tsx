import { useEffect, useRef, useState } from "react";
import { AppState, ScrollView, Text, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Vault } from "./native/vault.ts";
import { Session, rememberedUser } from "./native/auth.ts";
import { config } from "./native/config.ts";
import { FieldClient, authorizeCapture } from "./native/transport.ts";
import { saveDraft } from "./domain/surveys.ts";
import { synchronize } from "./domain/sync.ts";
import type { Assignment, Draft, QueuedSurvey } from "./domain/types.ts";
import { SurveyEditor } from "./ui/SurveyEditor.tsx";
import { CitizenWorkspace } from "./ui/CitizenWorkspace.tsx";
import { Button, Card, Copy, Heading, Busy, styles } from "./ui/components.tsx";

type OpenWork = { vault: Vault; principalId: string; session: Session | null; client: FieldClient | null };
const stateLabels: Record<string, string> = { QUEUED: "Waiting to upload", UPLOADING: "Uploading", SERVER_VALIDATING: "Server is checking evidence", ACCEPTED: "Received for professional review", CONFLICT: "Human review required", AUTHORIZATION_REQUIRED: "Sign-in or renewed access needed", RETRY_REQUIRED: "Upload interrupted; evidence retained", PARTIAL: "Upload incomplete" };
export default function App() {
  const [work, setWork] = useState<OpenWork | null>(null), active = useRef<OpenWork | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]), [queue, setQueue] = useState<QueuedSurvey[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null), [lastRefresh, setLastRefresh] = useState<string | null>(null);
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const [workspace, setWorkspace] = useState(false), [citizen, setCitizen] = useState(false);
  const [obscured, setObscured] = useState(AppState.currentState !== "active");
  const flush = useRef<() => Promise<unknown>>(async () => {});
  const background = useRef<ReturnType<typeof setTimeout> | null>(null);
  async function refreshLocal(value: OpenWork) {
    const snapshot = await value.vault.transaction(async tx => ({ assignments: await tx.get<Assignment[]>("assignments") ?? [], queue: await tx.list<QueuedSurvey>("queue:"), lastRefresh: await tx.get<string>("lastRefresh") }));
    if (!value.client) {
      const permitted: Assignment[] = [];
      for (const assignment of snapshot.assignments) {
        try { await authorizeCapture(value.vault, value.principalId, assignment); permitted.push(assignment); } catch { /* Retain expired work without exposing it. */ }
      }
      snapshot.assignments = permitted;
    }
    const visible = new Set(snapshot.assignments.map(item => item.surveyId));
    snapshot.queue = snapshot.queue.filter(item => visible.has(item.surveyId));
    if (active.current !== value) return;
    setAssignments(snapshot.assignments); setQueue(snapshot.queue); setLastRefresh(snapshot.lastRefresh);
  }
  function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError("");
    void action().catch(failure => setError(failure instanceof Error ? failure.message : "The action could not finish. Saved work is retained.")).finally(() => setBusy(false));
  }
  async function lock() {
    const value = active.current; active.current = null;
    setWork(null); setDraft(null); setAssignments([]); setQueue([]); setLastRefresh(null);
    if (value) {
      await flush.current();
      await value.vault.lock();
      await value.session?.logout();
    }
  }
  useEffect(() => {
    const listener = AppState.addEventListener("change", state => {
      setObscured(state !== "active");
      if (background.current) clearTimeout(background.current);
      if (state !== "active") background.current = setTimeout(() => { void lock().catch(() => setError("Work is locked. Reopen the app to check saved status.")); }, 30_000);
    });
    return () => { listener.remove(); if (background.current) clearTimeout(background.current); };
  }, []);
  useEffect(() => {
    if (!work || work.client) return;
    const timer = setInterval(() => {
      if (draft) void authorizeCapture(work.vault, work.principalId, draft.assignment).catch(() => { void lock(); });
      else void refreshLocal(work).catch(() => { void lock(); });
    }, 1000);
    return () => clearInterval(timer);
  }, [work, draft]);
  async function open(online: boolean) {
    await lock();
    const session = online ? await Session.signIn() : null;
    const principalId = session?.principal.id ?? (await rememberedUser())?.principalId;
    if (!principalId) throw new Error("Sign in online once to prepare this device.");
    let vault: Vault | null = null;
    try {
      vault = await Vault.open(config.issuer, principalId);
      const value: OpenWork = { vault, principalId, session, client: session ? new FieldClient(session, vault) : null };
      if (value.client) await value.client.assignments();
      active.current = value; setWork(value); await refreshLocal(value);
    } catch (failure) { await vault?.lock(); await session?.logout(); active.current = null; setWork(null); throw failure; }
  }
  async function edit(assignment: Assignment) {
    if (!work) return;
    if (work.client) await work.client.grant(assignment);
    await authorizeCapture(work.vault, work.principalId, assignment);
    let saved = await work.vault.transaction(tx => tx.get<Draft>(`draft:${assignment.surveyId}`));
    if (!saved) {
      const now = new Date().toISOString();
      saved = await saveDraft(work.vault, { surveyId: assignment.surveyId, revision: 0, assignment,
        points: [], attachments: [], offlineGrantIds: [], notes: "", landmarks: "", neighboringParcels: "", capturedFrom: now, savedAt: now }, 0);
    }
    if (saved.assignment.assignmentVersion !== assignment.assignmentVersion || saved.assignment.policyVersionId !== assignment.policyVersionId) throw new Error("The assignment changed. The earlier draft is retained for human review.");
    setDraft(saved);
  }
  async function sync() {
    if (!work?.client) throw new Error("Sign in online to synchronize. Offline work is retained.");
    const pending = await work.vault.transaction(tx => tx.list<QueuedSurvey>("queue:"));
    for (const submission of pending) {
      await synchronize(work.vault, work.client, submission.operationId, () => work.vault.assertUnlocked());
      await refreshLocal(work);
    }
    const current = await work.client.assignments();
    for (const assignment of current) await work.client.changes(assignment);
    await refreshLocal(work);
  }
  return <SafeAreaProvider><SafeAreaView style={styles.page}>
    {citizen ? <CitizenWorkspace onExit={() => setCitizen(false)} obscured={obscured}/> :
    <View style={{ flex: 1, opacity: obscured ? 0 : 1 }} pointerEvents={obscured ? "none" : "auto"} accessibilityElementsHidden={obscured} importantForAccessibility={obscured ? "no-hide-descendants" : "auto"}>
    <View style={styles.header}><Text style={styles.eyebrow}>SIERRA LEONE · LAND REGISTRY</Text>
      <Text style={styles.title}>{workspace ? "Field surveys" : "Choose workspace"}</Text>
      <Text style={styles.subtitle}>{workspace ? "Synthetic development · surveyor workspace" : "One application · permission-aware workspaces"}</Text></View>
    {work && draft ? <SurveyEditor key={draft.surveyId} initial={draft} vault={work.vault} principalId={work.principalId} obscured={obscured}
      registerFlush={value => { flush.current = value; }} onBack={() => { setDraft(null); void refreshLocal(work); }}/>
      : <ScrollView contentContainerStyle={styles.content}>
        {error ? <Text accessibilityLiveRegion="assertive" style={styles.error}>{error}</Text> : null}
        {busy && <Busy message="Working… Saved evidence stays on this device."/>}
        {!workspace ? <>
          <Card><Heading>Choose your workspace</Heading><Copy>Surveyors capture assigned fieldwork offline. Citizens follow applications, properties, certificates and updates, and verify certificate QR codes.</Copy><Button title="Citizen workspace" disabled={busy} onPress={() => setCitizen(true)}/><Button title="Surveyor workspace" secondary disabled={busy} onPress={() => setWorkspace(true)}/></Card>
          <Copy>This choice only selects the interface. The registry decides what each signed-in account may see.</Copy>
        </> : !work ? <>
          <Card><Heading>Your fieldwork, preserved</Heading><Copy>Sign in to prepare assigned surveys, then capture boundaries, photos and notes in the field.</Copy><Button title="Sign in securely" disabled={busy} onPress={() => run(() => open(true))}/><Button title="Unlock saved offline work" secondary disabled={busy} onPress={() => run(() => open(false))}/><Button title="Switch workspace" secondary disabled={busy} onPress={() => setWorkspace(false)}/></Card>
          <Copy>Offline capture needs a prepared assignment and an unexpired authorization. Signing out locks saved work without deleting it.</Copy>
        </> : <>
          <Card><Heading>{work.client ? "Online session" : "Offline workspace"}</Heading><Copy>{queue.filter(item => !["ACCEPTED", "CONFLICT"].includes(item.state)).length} submissions pending · {queue.filter(item => item.state === "CONFLICT").length} need review</Copy><Copy>Last assignment refresh: {lastRefresh ? new Date(lastRefresh).toLocaleString() : "Not refreshed"}</Copy>
            {work.client ? <Button title="Refresh assignments" secondary disabled={busy} onPress={() => run(async () => { await work.client!.assignments(); await refreshLocal(work); })}/> : <Button title="Sign in to synchronize" disabled={busy} onPress={() => run(() => open(true))}/>}
          </Card>
          <Heading>Assigned surveys</Heading>
          {!assignments.length && <Copy>No prepared assignments. Connect to refresh, or ask your reviewing officer to assign a survey.</Copy>}
          {assignments.map(assignment => <Card key={assignment.surveyId}><Heading>{assignment.reference}</Heading><Copy>{assignment.state.replaceAll("_", " ")} · assignment {assignment.assignmentVersion}</Copy><Button title="Open fieldwork" disabled={busy} onPress={() => run(() => edit(assignment))}/></Card>)}
          <Heading>Submission history</Heading>
          {!queue.length && <Copy>Signed submissions will appear here with their upload and review status.</Copy>}
          {queue.map(item => <Card key={item.operationId}><Heading>{stateLabels[item.state] ?? item.state}</Heading><Copy>Operation {item.operationId.slice(0, 8)} · saved draft {item.draftRevision}</Copy>
            {item.error && <Copy>{item.error}</Copy>}
            {item.state === "CONFLICT" && <Copy>Your original signed evidence remains saved. A reviewing officer must resolve the difference with server version {item.receipt?.serverVersionId ?? "unavailable"} before a new submission.</Copy>}
          </Card>)}
          <Button title="Synchronize pending submissions" disabled={busy || !work.client} onPress={() => run(sync)}/>
          <Button title="Lock and sign out" secondary disabled={busy} onPress={() => run(lock)}/>
        </>}
      </ScrollView>}
    </View>}
    {!citizen && obscured && <View style={{ position: "absolute", top: 0, bottom: 0, left: 0, right: 0, backgroundColor: "#f4f6ef", justifyContent: "center", padding: 24 }}><Text style={styles.title}>Fieldwork protected</Text></View>}
  </SafeAreaView></SafeAreaProvider>;
}
