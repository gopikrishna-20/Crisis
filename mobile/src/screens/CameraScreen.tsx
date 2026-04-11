import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { CameraView, useCameraPermissions, useMicrophonePermissions } from "expo-camera";
import { AppScreenProps } from "../types/navigation";
import { colors } from "../theme/colors";
import { submitImageReport, submitVideoReport } from "../services/api";
import { useReportLocation } from "../context/DemoLocationContext";
import { ui } from "../theme/styles";

const types = ["fire", "explosion", "accident", "smoke"] as const;

export default function CameraScreen({ navigation }: AppScreenProps<"Camera">) {
  const insets = useSafeAreaInsets();
  const cameraRef = useRef<CameraView>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [microphonePermission, requestMicrophonePermission] = useMicrophonePermissions();
  const [mode, setMode] = useState<"photo" | "video">("photo");
  const [busy, setBusy] = useState(false);
  const [isRecordingVideo, setIsRecordingVideo] = useState(false);
  const [videoDurationSec, setVideoDurationSec] = useState(0);
  const [previewUri, setPreviewUri] = useState<string | null>(null);
  const [detectedType, setDetectedType] = useState<(typeof types)[number]>("fire");
  const [detectedConfidence, setDetectedConfidence] = useState(0.74);
  const [error, setError] = useState("");
  const { effectiveLat, effectiveLon, usingManualCoords } = useReportLocation();

  useEffect(() => {
    if (!isRecordingVideo) return;
    const startedAt = Date.now();
    const id = setInterval(() => {
      setVideoDurationSec(Math.floor((Date.now() - startedAt) / 1000));
    }, 250);
    return () => clearInterval(id);
  }, [isRecordingVideo]);

  const formatDuration = (seconds: number) => {
    const min = Math.floor(seconds / 60)
      .toString()
      .padStart(2, "0");
    const sec = Math.floor(seconds % 60)
      .toString()
      .padStart(2, "0");
    return `${min}:${sec}`;
  };

  const capture = async () => {
    if (!cameraRef.current) return;
    if (mode === "video") {
      if (isRecordingVideo) {
        cameraRef.current.stopRecording();
        return;
      }
      if (!microphonePermission?.granted) {
        const mic = await requestMicrophonePermission();
        if (!mic.granted) {
          setError("Microphone permission is required for video recording.");
          return;
        }
      }
      setBusy(true);
      setError("");
      setVideoDurationSec(0);
      setIsRecordingVideo(true);
      try {
        const result = await cameraRef.current.recordAsync({ maxDuration: 30 });
        const videoUri = result?.uri;
        if (!videoUri) {
          setError("Video recording failed. Please try again.");
          return;
        }
        setDetectedType(types[Math.floor(Math.random() * types.length)]);
        setDetectedConfidence(Math.round((0.55 + Math.random() * 0.35) * 100) / 100);
        setPreviewUri(videoUri);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to record video.");
      } finally {
        setIsRecordingVideo(false);
        setBusy(false);
      }
      return;
    }

    setBusy(true);
    setError("");
    try {
      const result = await cameraRef.current.takePictureAsync();
      if (!result?.uri) return;
      setDetectedType(types[Math.floor(Math.random() * types.length)]);
      setDetectedConfidence(Math.round((0.62 + Math.random() * 0.33) * 100) / 100);
      setPreviewUri(result.uri);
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
          ? await submitImageReport({ uri: previewUri, lat: effectiveLat, lon: effectiveLon })
          : await submitVideoReport({ uri: previewUri, lat: effectiveLat, lon: effectiveLon });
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
        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={[ui.scrollContent, { paddingBottom: Math.max(24, insets.bottom + 16) }]}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator
        >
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
                Location: {effectiveLat.toFixed(4)}, {effectiveLon.toFixed(4)}
                {usingManualCoords ? " · synthetic demo" : ""}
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
        </ScrollView>
      ) : (
        <View style={{ flex: 1, backgroundColor: "#000" }}>
          <CameraView ref={cameraRef} style={{ flex: 1 }} mode={mode === "video" ? "video" : "picture"} />
          <View style={{ position: "absolute", left: 0, right: 0, bottom: 28, alignItems: "center" }}>
            {mode === "video" ? (
              <Text style={{ color: "#fff", marginBottom: 8, fontWeight: "900" }}>
                {isRecordingVideo ? `Recording ${formatDuration(videoDurationSec)} (tap to stop)` : "Tap to start video"}
              </Text>
            ) : null}
            <View style={{ flexDirection: "row", gap: 8, marginBottom: 12 }}>
              <Pressable
                onPress={() => {
                  if (isRecordingVideo) return;
                  setMode("photo");
                }}
                disabled={isRecordingVideo}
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
                onPress={() => {
                  setMode("video");
                }}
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
                backgroundColor: isRecordingVideo ? "#ff4d4f" : "#fff",
                borderWidth: 5,
                borderColor: colors.primary,
                alignItems: "center",
                justifyContent: "center",
              }}
              disabled={busy && !isRecordingVideo}
            >
              {busy && !isRecordingVideo ? (
                <ActivityIndicator color={colors.primary} />
              ) : (
                <Text style={{ fontSize: 26 }}>{mode === "photo" ? "📸" : isRecordingVideo ? "⏹" : "🎬"}</Text>
              )}
            </Pressable>
            {error ? <Text style={{ color: "#ffb4b4", marginTop: 10, fontWeight: "700" }}>{error}</Text> : null}
          </View>
        </View>
      )}
    </View>
  );
}
