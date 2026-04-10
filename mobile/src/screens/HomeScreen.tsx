import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { Audio } from "expo-av";
import { AppScreenProps } from "../types/navigation";
import { colors } from "../theme/colors";
import { ui } from "../theme/styles";
import { useCurrentLocation } from "../hooks/useCurrentLocation";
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
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(true);
  const { lat, lon, loading, error } = useCurrentLocation();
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
      const response = await submitTextReport({ text: bodyText, lat, lon });
      setSubmitState("success");
      setMessage(`Success. Opened incident ${response.incident.incident_id}.`);
      await refreshIncidents();
      navigation.navigate("IncidentDetail", { incidentId: String(response.incident.incident_id) });
    } catch (e) {
      setSubmitState("error");
      setMessage(e instanceof Error ? e.message : "Failed to submit report.");
    }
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
      setSubmitState("idle");
      setMessage("Recording voice report...");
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
      const response = await submitVoiceReport({ uri, lat, lon });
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
    <ScrollView contentContainerStyle={[ui.screen, { paddingBottom: 40 }]}>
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
        Location: {lat.toFixed(4)}, {lon.toFixed(4)} {loading ? "(loading...)" : ""}
      </Text>
      {error ? <Text style={{ color: colors.error, marginBottom: 8 }}>{error}</Text> : null}

      {voiceOpen ? (
        <View style={[ui.card, { borderStyle: "dashed" }]}>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginBottom: 6 }}>Voice input</Text>
          <Text style={{ color: colors.textSecondary, marginBottom: 10 }}>
            Record and send real voice audio to backend (`/api/reports/voice`).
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
    </ScrollView>
  );
}
