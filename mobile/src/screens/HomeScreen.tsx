import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Switch, Text, TextInput, View } from "react-native";
import { Audio } from "expo-av";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { AppScreenProps } from "../types/navigation";
import { colors } from "../theme/colors";
import { ui } from "../theme/styles";
import { useReportLocation } from "../context/DemoLocationContext";
import { getIncidents, submitTextReport, submitVoiceReport } from "../services/api";
import IncidentCard from "../components/IncidentCard";
import { Incident } from "../types/incident";

type SubmitState = "idle" | "loading" | "success" | "error";

const detectType = (text: string) => {
  const x = text.toLowerCase();
  if (x.includes("blast") || x.includes("explosion")) return "explosion";
  if (x.includes("crash") || x.includes("collision") || x.includes("accident")) return "accident";
  if (x.includes("smoke")) return "smoke";
  if (x.includes("power")) return "power_outage";
  return "fire";
};

export default function HomeScreen({ navigation }: AppScreenProps<"Home">) {
  const [text, setText] = useState("");
  const [submitState, setSubmitState] = useState<SubmitState>("idle");
  const [message, setMessage] = useState("");
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [recording, setRecording] = useState<Audio.Recording | null>(null);
  const [voiceDurationSec, setVoiceDurationSec] = useState(0);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(true);
  const {
    effectiveLat,
    effectiveLon,
    gpsLat,
    gpsLon,
    gpsLoading,
    gpsError,
    demoModeEnabled,
    setDemoModeEnabled,
    demoLatStr,
    demoLonStr,
    setDemoLatStr,
    setDemoLonStr,
    demoCoordsValid,
    usingManualCoords,
  } = useReportLocation();
  const [demoSectionOpen, setDemoSectionOpen] = useState(false);
  const insets = useSafeAreaInsets();
  const type = useMemo(() => detectType(text || "fire"), [text]);

  const refreshIncidents = async () => {
    setIncidentsLoading(true);
    try {
      setIncidents(await getIncidents());
    } finally {
      setIncidentsLoading(false);
    }
  };

  useEffect(() => {
    void refreshIncidents();
    const id = setInterval(() => {
      void refreshIncidents();
    }, 8000);
    return () => clearInterval(id);
  }, []);

  const submit = async (bodyText: string) => {
    setSubmitState("loading");
    setMessage("Submitting report to fusion engine...");
    try {
      const response = await submitTextReport({ text: bodyText, lat: effectiveLat, lon: effectiveLon });
      setSubmitState("success");
      setMessage(`Success. Opened incident ${response.incident.incident_id}.`);
      await refreshIncidents();
      navigation.navigate("IncidentDetail", { incidentId: String(response.incident.incident_id) });
    } catch (e) {
      setSubmitState("error");
      setMessage(e instanceof Error ? e.message : "Failed to submit report.");
    }
  };

  useEffect(() => {
    if (!recording) {
      setVoiceDurationSec(0);
      return;
    }
    const startedAt = Date.now();
    const id = setInterval(() => {
      setVoiceDurationSec(Math.floor((Date.now() - startedAt) / 1000));
    }, 250);
    return () => clearInterval(id);
  }, [recording]);

  const formatDuration = (seconds: number) => {
    const min = Math.floor(seconds / 60)
      .toString()
      .padStart(2, "0");
    const sec = Math.floor(seconds % 60)
      .toString()
      .padStart(2, "0");
    return `${min}:${sec}`;
  };

  const startVoiceRecording = async () => {
    try {
      setVoiceBusy(true);
      const permission = await Audio.requestPermissionsAsync();
      if (!permission.granted) {
        setMessage("Microphone permission denied.");
        setSubmitState("error");
        return;
      }
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: true,
        playsInSilentModeIOS: true,
      });
      const rec = new Audio.Recording();
      await rec.prepareToRecordAsync(Audio.RecordingOptionsPresets.HIGH_QUALITY);
      await rec.startAsync();
      setRecording(rec);
      setVoiceDurationSec(0);
      setSubmitState("idle");
      setMessage("Voice recording started.");
    } catch (e) {
      setSubmitState("error");
      setMessage(e instanceof Error ? e.message : "Failed to start recording.");
    } finally {
      setVoiceBusy(false);
    }
  };

  const stopVoiceRecordingAndSubmit = async () => {
    if (!recording) return;
    try {
      setVoiceBusy(true);
      await recording.stopAndUnloadAsync();
      const uri = recording.getURI();
      setRecording(null);
      if (!uri) throw new Error("No audio captured.");
      setMessage("Voice recording stopped. Submitting...");
      const response = await submitVoiceReport({ uri, lat: effectiveLat, lon: effectiveLon });
      setSubmitState("success");
      setMessage(`Voice submitted. Incident ${response.incident.incident_id}.`);
      await refreshIncidents();
      navigation.navigate("IncidentDetail", { incidentId: String(response.incident.incident_id) });
    } catch (e) {
      setSubmitState("error");
      setMessage(e instanceof Error ? e.message : "Voice submission failed.");
    } finally {
      setVoiceBusy(false);
    }
  };

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.background }}
      contentContainerStyle={[
        ui.scrollContent,
        { paddingBottom: Math.max(40, insets.bottom + 28) },
      ]}
      keyboardShouldPersistTaps="handled"
      keyboardDismissMode="on-drag"
      nestedScrollEnabled
      showsVerticalScrollIndicator
    >
      <Text style={ui.heading}>Multimodal Fusion Console</Text>
      <Text style={[ui.subheading, { marginBottom: 14 }]}>
        Submit reports and inspect why the system decides <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>MERGED</Text> vs{" "}
        <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>NEW</Text>.
      </Text>

      <View style={[ui.card, { padding: 0, overflow: "hidden" }]}>
        <TextInput
          placeholder="Describe incident (text report)…"
          value={text}
          onChangeText={setText}
          multiline
          style={{ minHeight: 150, padding: 16, fontSize: 18, color: colors.textPrimary }}
          placeholderTextColor="#64748b"
        />
        <View style={{ position: "absolute", right: 12, bottom: 12 }}>
          <Pressable
            onPress={() => setVoiceOpen((x) => !x)}
            style={{
              backgroundColor: colors.primary,
              width: 44,
              height: 44,
              borderRadius: 22,
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Text style={{ color: "#fff", fontSize: 18 }}>🎙</Text>
          </Pressable>
        </View>
      </View>

      <Text style={{ marginBottom: 8, color: colors.textSecondary }}>
        Detected type: <Text style={{ fontWeight: "900", color: colors.textPrimary }}>{type}</Text>
      </Text>
      <Text style={{ marginBottom: 14, color: colors.textSecondary }}>
        Location: {effectiveLat.toFixed(4)}, {effectiveLon.toFixed(4)}
        {gpsLoading && !usingManualCoords ? " (GPS loading...)" : ""}
        {usingManualCoords ? " · synthetic demo" : ""}
      </Text>
      {gpsError && !usingManualCoords ? <Text style={{ color: colors.error, marginBottom: 8 }}>{gpsError}</Text> : null}
      {demoModeEnabled && !demoCoordsValid ? (
        <Text style={{ color: colors.medium, marginBottom: 8, fontWeight: "700" }}>
          Manual coords invalid — using GPS until lat/lon are valid numbers.
        </Text>
      ) : null}

      {voiceOpen ? (
        <View style={[ui.card, { borderStyle: "dashed" }]}>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginBottom: 6 }}>Voice input</Text>
          <Text style={{ color: colors.textSecondary, marginBottom: 10 }}>
            Record and send real voice audio to backend (`/api/reports/voice`).
          </Text>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginBottom: 10 }}>
            {recording ? `Recording: ${formatDuration(voiceDurationSec)}` : "Recording: 00:00"}
          </Text>
          <Pressable
            onPress={() => void (recording ? stopVoiceRecordingAndSubmit() : startVoiceRecording())}
            style={{ backgroundColor: colors.surface2, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: colors.border }}
            disabled={voiceBusy}
          >
            {voiceBusy ? (
              <ActivityIndicator color={colors.textPrimary} />
            ) : (
              <Text style={{ textAlign: "center", color: colors.textPrimary, fontWeight: "900" }}>
                {recording ? "Stop & Submit Voice" : "Start Voice Recording"}
              </Text>
            )}
          </Pressable>
        </View>
      ) : null}

      <Pressable
        onPress={() => void submit(text || "Text: fire reported near city market")}
        style={{ backgroundColor: colors.primary, borderRadius: 12, padding: 14, marginBottom: 10 }}
      >
        <Text style={{ textAlign: "center", color: "#fff", fontWeight: "900" }}>Submit</Text>
      </Pressable>

      <Pressable onPress={() => navigation.navigate("Map")} style={{ borderColor: colors.primary, borderWidth: 1, borderRadius: 12, padding: 14, marginBottom: 10 }}>
        <Text style={{ textAlign: "center", color: colors.textPrimary, fontWeight: "900" }}>Open Map</Text>
      </Pressable>

      <Pressable onPress={() => navigation.navigate("Camera")} style={{ alignSelf: "center", marginTop: 6, backgroundColor: colors.primaryDark, width: 72, height: 72, borderRadius: 36, alignItems: "center", justifyContent: "center" }}>
        <Text style={{ color: "#fff", fontSize: 30 }}>📷</Text>
      </Pressable>

      {submitState !== "idle" ? (
        <View style={[ui.card, { marginTop: 16 }]}>
          {submitState === "loading" ? <ActivityIndicator color={colors.primary} style={{ marginBottom: 8 }} /> : null}
          <Text
            style={{
              color: submitState === "error" ? colors.error : submitState === "success" ? colors.success : colors.textPrimary,
              fontWeight: "800",
            }}
          >
            {message}
          </Text>
        </View>
      ) : null}

      <View style={{ marginTop: 16, marginBottom: 8, flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text style={{ color: colors.textPrimary, fontSize: 18, fontWeight: "900" }}>Incidents</Text>
        <Pressable onPress={() => void refreshIncidents()} style={{ paddingVertical: 6, paddingHorizontal: 10, borderRadius: 10, borderWidth: 1, borderColor: colors.border }}>
          <Text style={{ color: colors.textPrimary, fontWeight: "800" }}>Refresh</Text>
        </Pressable>
      </View>

      {incidentsLoading ? (
        <View style={[ui.card, { alignItems: "center" }]}>
          <ActivityIndicator color={colors.primary} />
          <Text style={{ color: colors.textSecondary, marginTop: 10 }}>Loading incidents…</Text>
        </View>
      ) : incidents.length ? (
        incidents.map((incident) => (
          <IncidentCard
            key={String(incident.incident_id)}
            incident={incident}
            onPress={() => navigation.navigate("IncidentDetail", { incidentId: String(incident.incident_id) })}
          />
        ))
      ) : (
        <View style={ui.card}>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginBottom: 6 }}>No incidents yet</Text>
          <Text style={{ color: colors.textSecondary }}>Submit a report above to see the fusion engine produce a fused incident.</Text>
        </View>
      )}

      <Pressable
        onPress={() => setDemoSectionOpen((o) => !o)}
        style={{
          marginTop: 20,
          paddingVertical: 12,
          paddingHorizontal: 4,
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <Text style={{ color: colors.textSecondary, fontWeight: "800", fontSize: 13 }}>
          {demoSectionOpen ? "▼" : "▸"} Synthetic demo location (optional)
        </Text>
        {usingManualCoords ? (
          <Text style={{ color: colors.uncertain, fontWeight: "800", fontSize: 12 }}>manual ON</Text>
        ) : null}
      </Pressable>

      {demoSectionOpen ? (
        <View style={[ui.card, { borderStyle: "dashed", borderColor: colors.border }]}>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginBottom: 6 }}>Bypass GPS for multi-location tests</Text>
          <Text style={{ color: colors.textSecondary, marginBottom: 12, fontSize: 13, lineHeight: 18 }}>
            Turn on and enter lat/lon. Text, voice, and camera submissions use these coordinates until you switch off.
          </Text>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
            <Text style={{ color: colors.textPrimary, fontWeight: "800" }}>Use manual lat / lon</Text>
            <Switch
              value={demoModeEnabled}
              onValueChange={setDemoModeEnabled}
              trackColor={{ false: colors.border, true: colors.primaryDark }}
              thumbColor={demoModeEnabled ? colors.uncertain : colors.textSecondary}
            />
          </View>
          <Text style={{ color: colors.textSecondary, fontSize: 12, marginBottom: 6 }}>Latitude</Text>
          <TextInput
            value={demoLatStr}
            onChangeText={setDemoLatStr}
            keyboardType="numbers-and-punctuation"
            placeholder="e.g. 13.0840"
            placeholderTextColor="#64748b"
            editable={demoModeEnabled}
            style={{
              borderWidth: 1,
              borderColor: colors.border,
              borderRadius: 10,
              padding: 12,
              color: colors.textPrimary,
              marginBottom: 10,
              opacity: demoModeEnabled ? 1 : 0.5,
            }}
          />
          <Text style={{ color: colors.textSecondary, fontSize: 12, marginBottom: 6 }}>Longitude</Text>
          <TextInput
            value={demoLonStr}
            onChangeText={setDemoLonStr}
            keyboardType="numbers-and-punctuation"
            placeholder="e.g. 80.2170"
            placeholderTextColor="#64748b"
            editable={demoModeEnabled}
            style={{
              borderWidth: 1,
              borderColor: colors.border,
              borderRadius: 10,
              padding: 12,
              color: colors.textPrimary,
              marginBottom: 8,
              opacity: demoModeEnabled ? 1 : 0.5,
            }}
          />
          <Text style={{ color: colors.textSecondary, fontSize: 11, lineHeight: 15 }}>
            GPS reference (read-only): {gpsLoading ? "…" : `${gpsLat.toFixed(4)}, ${gpsLon.toFixed(4)}`}
          </Text>
        </View>
      ) : null}
    </ScrollView>
  );
}
