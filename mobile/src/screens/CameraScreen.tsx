import { useRef, useState } from "react";
import { ActivityIndicator, Image, Pressable, Text, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import { AppScreenProps } from "../types/navigation";
import { colors } from "../theme/colors";
import { submitImageReport, submitVideoReport } from "../services/api";
import { useCurrentLocation } from "../hooks/useCurrentLocation";
import { ui } from "../theme/styles";

const types = ["fire", "explosion", "accident", "smoke"] as const;

export default function CameraScreen({ navigation }: AppScreenProps<"Camera">) {
  const cameraRef = useRef<CameraView>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [mode, setMode] = useState<"photo" | "video">("photo");
  const [busy, setBusy] = useState(false);
  const [previewUri, setPreviewUri] = useState<string | null>(null);
  const [detectedType, setDetectedType] = useState<(typeof types)[number]>("fire");
  const [detectedConfidence, setDetectedConfidence] = useState(0.74);
  const [error, setError] = useState("");
  const { lat, lon } = useCurrentLocation();

  const capture = async () => {
    if (!cameraRef.current) return;
    setBusy(true);
    try {
      if (mode === "photo") {
        const result = await cameraRef.current.takePictureAsync();
        if (!result?.uri) return;
        setDetectedType(types[Math.floor(Math.random() * types.length)]);
        setDetectedConfidence(Math.round((0.62 + Math.random() * 0.33) * 100) / 100);
        setPreviewUri(result.uri);
        return;
      }
      const result = await cameraRef.current.recordAsync({ maxDuration: 8 });
      const fakeVideoUri = result?.uri ?? `mock://video/${Date.now()}`;
      setDetectedType(types[Math.floor(Math.random() * types.length)]);
      setDetectedConfidence(Math.round((0.55 + Math.random() * 0.35) * 100) / 100);
      setPreviewUri(fakeVideoUri);
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    if (!previewUri) return;
    setBusy(true);
    setError("");
    try {
      const response =
        mode === "photo"
          ? await submitImageReport({ uri: previewUri, lat, lon })
          : await submitVideoReport({ uri: previewUri, lat, lon });
      navigation.replace("IncidentDetail", { incidentId: String(response.incident.incident_id) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to submit media report.");
    } finally {
      setBusy(false);
    }
  };

  if (!permission) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator />
      </View>
    );
  }

  if (!permission.granted) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 16 }}>
        <Text style={{ marginBottom: 12, textAlign: "center", color: colors.textPrimary }}>
          Camera permission is required for image/video report ingestion.
        </Text>
        <Pressable onPress={() => void requestPermission()} style={{ backgroundColor: colors.primary, padding: 12, borderRadius: 10 }}>
          <Text style={{ color: "#fff", fontWeight: "700" }}>Grant Permission</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      {previewUri ? (
        <View style={ui.screen}>
          <Text style={[ui.heading, { marginBottom: 10 }]}>Preview</Text>
          <View style={[ui.card, { padding: 12 }]}>
            {mode === "photo" ? (
              <Image source={{ uri: previewUri }} style={{ width: "100%", height: 280, borderRadius: 14, backgroundColor: colors.surface2 }} />
            ) : (
              <View style={{ width: "100%", height: 280, borderRadius: 14, backgroundColor: colors.surface2, alignItems: "center", justifyContent: "center" }}>
                <Text style={{ fontSize: 44 }}>🎥</Text>
                <Text style={{ color: colors.textSecondary, marginTop: 6 }}>Video preview (mock)</Text>
              </View>
            )}
            <View style={{ marginTop: 12 }}>
              <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>Detected type</Text>
              <Text style={{ color: colors.textPrimary, fontWeight: "900", fontSize: 18, textTransform: "capitalize" }}>{detectedType}</Text>
              <Text style={{ color: colors.textSecondary, marginTop: 6, fontWeight: "700" }}>Model confidence</Text>
              <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{detectedConfidence.toFixed(2)}</Text>
              <Text style={{ color: colors.textSecondary, marginTop: 10 }}>
                Location: {lat.toFixed(4)}, {lon.toFixed(4)}
              </Text>
            </View>
          </View>

          {error ? (
            <View style={[ui.card, { borderColor: "#3b0a0f" }]}>
              <Text style={{ color: colors.error, fontWeight: "800" }}>{error}</Text>
            </View>
          ) : null}

          <Pressable onPress={() => void submit()} style={{ backgroundColor: colors.primary, borderRadius: 12, padding: 14, marginBottom: 10 }}>
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={{ textAlign: "center", color: "#fff", fontWeight: "900" }}>Submit Media Report</Text>}
          </Pressable>
          <Pressable
            onPress={() => setPreviewUri(null)}
            style={{ borderColor: colors.border, borderWidth: 1, borderRadius: 12, padding: 14 }}
            disabled={busy}
          >
            <Text style={{ textAlign: "center", color: colors.textPrimary, fontWeight: "900" }}>Retake</Text>
          </Pressable>
        </View>
      ) : (
        <View style={{ flex: 1, backgroundColor: "#000" }}>
          <CameraView ref={cameraRef} style={{ flex: 1 }} />
          <View style={{ position: "absolute", left: 0, right: 0, bottom: 28, alignItems: "center" }}>
            <View style={{ flexDirection: "row", gap: 8, marginBottom: 12 }}>
              <Pressable
                onPress={() => setMode("photo")}
                style={{
                  backgroundColor: mode === "photo" ? colors.primary : "#0b0f14cc",
                  borderRadius: 999,
                  paddingHorizontal: 16,
                  paddingVertical: 8,
                  borderWidth: 1,
                  borderColor: "#ffffff22",
                }}
              >
                <Text style={{ color: "#fff", fontWeight: "900" }}>Image</Text>
              </Pressable>
              <Pressable
                onPress={() => setMode("video")}
                style={{
                  backgroundColor: mode === "video" ? colors.primary : "#0b0f14cc",
                  borderRadius: 999,
                  paddingHorizontal: 16,
                  paddingVertical: 8,
                  borderWidth: 1,
                  borderColor: "#ffffff22",
                }}
              >
                <Text style={{ color: "#fff", fontWeight: "900" }}>Video</Text>
              </Pressable>
            </View>
            <Pressable
              onPress={() => void capture()}
              style={{
                width: 74,
                height: 74,
                borderRadius: 37,
                backgroundColor: "#fff",
                borderWidth: 5,
                borderColor: colors.primary,
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              {busy ? <ActivityIndicator color={colors.primary} /> : <Text style={{ fontSize: 26 }}>{mode === "photo" ? "📸" : "🎬"}</Text>}
            </Pressable>
          </View>
        </View>
      )}
    </View>
  );
}
