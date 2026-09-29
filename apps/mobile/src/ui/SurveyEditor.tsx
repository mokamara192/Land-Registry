import { useRef, useState } from "react";
import { Alert, Modal, ScrollView, Text, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as Location from "expo-location";
import * as DocumentPicker from "expo-document-picker";
import * as Crypto from "expo-crypto";
import { File, Paths } from "expo-file-system";
import type { Draft, Observation } from "../domain/types.ts";
import { closeBoundary } from "../domain/geometry.ts";
import { queueSurvey, saveDraft } from "../domain/surveys.ts";
import { Vault } from "../native/vault.ts";
import { authorizeCapture } from "../native/transport.ts";
import { BoundaryMap } from "./BoundaryMap.tsx";
import { Button, Card, Copy, Heading, Input, Busy, styles } from "./components.tsx";

export function SurveyEditor({ initial, vault, principalId, onBack, registerFlush, obscured }: {
  initial: Draft; vault: Vault; principalId: string; obscured: boolean; onBack(): void; registerFlush(flush: () => Promise<unknown>): void;
}) {
  const [draft, setDraft] = useState(initial), current = useRef(initial);
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [cameraOpen, setCameraOpen] = useState(false);
  const [permission, requestPermission] = useCameraPermissions(), camera = useRef<CameraView>(null);
  const [instrument, setInstrument] = useState(false), [x, setX] = useState(""), [y, setY] = useState("");
  const [srid, setSrid] = useState(""), [crs, setCrs] = useState(""), [accuracy, setAccuracy] = useState("");
  const tail = useRef<Promise<unknown>>(Promise.resolve());
  registerFlush(() => tail.current);
  function edit(change: (draft: Draft) => Draft): Promise<void> {
    const next = tail.current.then(async () => {
      const authorization = await authorizeCapture(vault, principalId, current.current.assignment);
      const updated = await saveDraft(vault, { ...change(current.current), offlineGrantIds: [...new Set([...current.current.offlineGrantIds, authorization.grantId])], savedAt: new Date().toISOString() }, current.current.revision);
      current.current = updated; setDraft(updated);
    });
    tail.current = next.catch(() => {});
    return next;
  }
  function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError("");
    void action().catch(failure => setError(failure instanceof Error ? failure.message : "The action could not finish. Saved work is retained.")).finally(() => setBusy(false));
  }
  async function append(point: Observation) {
    await edit(value => {
      if (value.points.length >= 999 || value.points.some(p => p.role === "RING_CLOSURE")) throw new Error("The boundary is closed or full. Start a reviewed correction to change it.");
      if (value.points.some(p => p.sourceSrid !== point.sourceSrid || p.axes !== point.axes || p.unit !== point.unit)) throw new Error("Keep one source coordinate frame per boundary.");
      return { ...value, points: [...value.points, point] };
    });
  }
  async function gps() {
    await authorizeCapture(vault, principalId, current.current.assignment);
    if ((await Location.requestForegroundPermissionsAsync()).status !== "granted") throw new Error("Location access is needed to capture a GPS observation.");
    const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Highest });
    if (position.mocked) throw new Error("Mock location was reported. Capture an actual observation or use the instrument form.");
    await append({ id: Crypto.randomUUID(), x: String(position.coords.longitude), y: String(position.coords.latitude),
      z: position.coords.altitude === null ? null : String(position.coords.altitude), sourceSrid: 4326, sourceCrs: "WGS 84 (phone GNSS)",
      axes: "LONGITUDE_LATITUDE", unit: "degree", verticalDatum: "DEVICE_REPORTED_UNVERIFIED",
      accuracyM: position.coords.accuracy === null ? null : String(position.coords.accuracy), method: "PHONE_GNSS",
      observedAt: new Date(position.timestamp).toISOString(), role: "OBSERVATION" });
  }
  async function manualPoint() {
    if (![x, y].every(value => /^-?\d+(\.\d+)?$/.test(value) && Number.isFinite(Number(value))) || !/^[1-9]\d{0,5}$/.test(srid) || !crs.trim() ||
      (accuracy && (!/^\d+(\.\d+)?$/.test(accuracy) || Number(accuracy) < 0))) throw new Error("Enter the instrument's source coordinates, projected metre CRS and reported accuracy.");
    await append({ id: Crypto.randomUUID(), x, y, z: null, sourceSrid: Number(srid), sourceCrs: crs,
      axes: "EASTING_NORTHING", unit: "m", verticalDatum: null, accuracyM: accuracy || null,
      method: "INSTRUMENT_MANUAL_TRANSCRIPTION", observedAt: new Date().toISOString(), role: "OBSERVATION" });
    setX(""); setY("");
  }
  async function attach(uri: string, mediaType: "image/jpeg" | "image/png" | "application/pdf", purpose: "PHOTO" | "SURVEY_PLAN") {
    await authorizeCapture(vault, principalId, current.current.assignment);
    if (current.current.attachments.length >= 20) throw new Error("This submission already contains 20 attachments.");
    const file = await vault.importAttachment(uri, mediaType, purpose);
    await edit(value => ({ ...value, attachments: [...value.attachments, file] }));
    // Only an owned temporary copy is removed, after durable encrypted storage and draft commit.
    if (uri.startsWith(Paths.cache.uri.replace(/\/$/, "") + "/")) new File(uri).delete();
  }
  async function photo() {
    const picture = await camera.current?.takePictureAsync({ quality: 0.8, exif: false });
    if (!picture) throw new Error("Camera capture was interrupted.");
    await attach(picture.uri, "image/jpeg", "PHOTO"); setCameraOpen(false);
  }
  async function plan() {
    await authorizeCapture(vault, principalId, current.current.assignment);
    const result = await DocumentPicker.getDocumentAsync({ type: ["application/pdf", "image/jpeg", "image/png"], copyToCacheDirectory: true, multiple: false });
    const file = !result.canceled && result.assets[0];
    if (!file) return;
    if (!["image/jpeg", "image/png", "application/pdf"].includes(file.mimeType ?? "")) throw new Error("Choose a JPEG, PNG or PDF survey plan.");
    await attach(file.uri, file.mimeType as "application/pdf", "SURVEY_PLAN");
  }
  function sign() {
    Alert.alert("Queue this survey?", "The boundary, notes and attachments will be signed as one preserved submission. Uploading sends it for professional review.", [
      { text: "Keep editing", style: "cancel" }, { text: "Sign and queue", onPress: () => run(async () => {
        await tail.current;
        const device = await authorizeCapture(vault, principalId, current.current.assignment);
        await queueSurvey(vault, current.current, { principalId, deviceId: device.deviceId }, Crypto.randomUUID(), new Date().toISOString(), bytes => vault.sign(bytes));
        onBack();
      }) },
    ]);
  }
  return <>
    <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
      <Button title="Back to assignments" secondary onPress={() => run(async () => { await tail.current; onBack(); })} disabled={busy}/>
      <Heading>{draft.assignment.reference}</Heading>
      <Copy>Saved revision {draft.revision} · {new Date(draft.savedAt).toLocaleTimeString()}</Copy>
      {error ? <Text accessibilityLiveRegion="assertive" style={styles.error}>{error}</Text> : null}
      {busy && <Busy message="Saving or checking this action…"/>}
      <BoundaryMap points={draft.points}/>
      <Card><Heading>Boundary observations</Heading>
        <Copy>{draft.points.filter(p => p.role === "OBSERVATION").length} observations. Keep the original CRS and instrument accuracy.</Copy>
        {draft.points.map((point, index) => <Copy key={point.id}>{index + 1}. {point.x}, {point.y} · {point.role === "RING_CLOSURE" ? "ring closure" : `accuracy ${point.accuracyM ?? "unknown"} m`}</Copy>)}
        <Button title="Capture GPS point" disabled={busy} onPress={() => run(gps)}/>
        <Button title="Enter instrument observation" secondary disabled={busy} onPress={() => setInstrument(!instrument)}/>
        {instrument && <View style={{ gap: 10 }}>
          <Input label="Source EPSG code" value={srid} onChangeText={setSrid} maxLength={6}/>
          <Input label="Source CRS / instrument reference" value={crs} onChangeText={setCrs} maxLength={200}/>
          <Input label="Easting (metres)" value={x} onChangeText={setX} maxLength={32}/>
          <Input label="Northing (metres)" value={y} onChangeText={setY} maxLength={32}/>
          <Input label="Reported horizontal accuracy (metres, optional)" value={accuracy} onChangeText={setAccuracy} maxLength={20}/>
          <Button title="Save instrument point" disabled={busy} onPress={() => run(manualPoint)}/>
        </View>}
        <Button title="Close boundary ring" secondary disabled={busy || draft.points.length < 3 || draft.points.some(p => p.role === "RING_CLOSURE")} onPress={() => run(() => edit(value => ({ ...value, points: closeBoundary(value.points, Crypto.randomUUID()) })))}/>
        <Button title={draft.points.at(-1)?.role === "RING_CLOSURE" ? "Reopen boundary for editing" : "Undo last observation"} secondary disabled={busy || !draft.points.length} onPress={() => run(() => edit(value => ({ ...value, points: value.points.slice(0, -1) })))}/>
        <Copy>Each edit preserves the earlier draft revision and any signed submission.</Copy>
      </Card>
      <Card><Heading>Evidence</Heading><Copy>{draft.attachments.length} encrypted attachments saved on this device.</Copy>
        {draft.attachments.map((file, index) => <Copy key={file.fileId}>{index + 1}. {file.purpose === "PHOTO" ? "Photo" : "Survey plan"} · {(Number(file.byteLength) / 1024).toFixed(0)} KiB</Copy>)}
        <Button title="Take evidence photo" disabled={busy} onPress={() => run(async () => {
          await authorizeCapture(vault, principalId, current.current.assignment);
          if (!permission?.granted && !(await requestPermission()).granted) throw new Error("Camera access is needed to take an evidence photo.");
          setCameraOpen(true);
        })}/>
        <Button title="Attach survey plan" secondary disabled={busy} onPress={() => run(plan)}/>
      </Card>
      <Card><Heading>Field notes</Heading>
        <Input label="Observations" value={draft.notes} multiline onChangeText={notes => void edit(value => ({ ...value, notes })).catch(error => setError(error.message))}/>
        <Input label="Landmarks" value={draft.landmarks} multiline maxLength={2000} onChangeText={landmarks => void edit(value => ({ ...value, landmarks })).catch(error => setError(error.message))}/>
        <Input label="Neighbouring parcels" value={draft.neighboringParcels} multiline maxLength={2000} onChangeText={neighboringParcels => void edit(value => ({ ...value, neighboringParcels })).catch(error => setError(error.message))}/>
      </Card>
      <Button title="Review, sign and queue" disabled={busy} onPress={sign}/>
      <Copy>Queuing preserves a signed copy. Professional acceptance and legal registration are separate decisions.</Copy>
    </ScrollView>
    <Modal visible={cameraOpen && !obscured} onRequestClose={() => setCameraOpen(false)}>
      <CameraView ref={camera} style={{ flex: 1 }} facing="back" mode="picture"/>
      <View style={styles.content}>{error ? <Text style={styles.error}>{error}</Text> : null}<Button title="Capture and save photo" disabled={busy} onPress={() => run(photo)}/><Button title="Cancel camera" secondary onPress={() => setCameraOpen(false)}/></View>
    </Modal>
  </>;
}
