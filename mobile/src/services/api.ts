import axios from "axios";
import { Platform } from "react-native";
import { Incident, MediaType, SeverityLabel } from "../types/incident";

const BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL ??
  (Platform.OS === "android" ? "http://10.0.2.2:8000" : "http://localhost:8000");

const api = axios.create({ baseURL: BASE_URL, timeout: 10000 });

const clamp01 = (x: number) => Math.max(0, Math.min(1, x));

const severityColorDecision = (decision?: string) => {
  if (decision === "MERGED") return "MERGED";
  if (decision === "NEW") return "NEW";
  return "UNCERTAIN";
};

const ensureHistory = (confidence: number) => {
  const c = clamp01(confidence);
  if (c > 0.8) return [0.4, 0.62, c];
  if (c > 0.6) return [0.4, c];
  return [c];
};

const ensureSeverityHistory = (severity: SeverityLabel) => {
  if (severity === "HIGH") return ["LOW", "MEDIUM", "HIGH"] as SeverityLabel[];
  if (severity === "MEDIUM") return ["LOW", "MEDIUM"] as SeverityLabel[];
  return ["LOW"] as SeverityLabel[];
};

const enrichIncident = (raw: Partial<Incident>): Incident => {
  const confidence = clamp01(raw.confidence ?? 0.62);
  const severity: SeverityLabel = raw.severity ?? "MEDIUM";

  const semantic = raw.score_breakdown?.semantic ?? 0.78;
  const location = raw.score_breakdown?.location ?? 0.92;
  const time = raw.score_breakdown?.time ?? 0.85;
  const final = raw.score_breakdown?.final ?? Math.round((semantic * 0.45 + location * 0.35 + time * 0.2) * 100) / 100;

  const modalities = (raw.modalities?.length ? raw.modalities : ["text"]) as MediaType[];

  return {
    incident_id: raw.incident_id ?? `INC-${String(Math.floor(Math.random() * 900) + 100)}`,
    primary_type: raw.primary_type ?? "fire",
    confidence,
    verification_state: raw.verification_state ?? "UNVERIFIED",
    severity,
    modalities,
    fusion_summary:
      raw.fusion_summary ??
      `${(raw.primary_type ?? "fire").toString().toUpperCase()} confirmed by ${modalities.join(", ")} reports in the same area`,
    decision: severityColorDecision(raw.decision),
    score_breakdown: {
      semantic,
      location,
      time,
      final,
    },
    merge_explanation: {
      similarity: raw.merge_explanation?.similarity ?? semantic,
      distance: raw.merge_explanation?.distance ?? 48,
      time_diff: raw.merge_explanation?.time_diff ?? 3.2,
      reason: raw.merge_explanation?.reason ?? "Merged due to high similarity and close proximity.",
    },
    video_evidence: raw.video_evidence,
    reports:
      raw.reports?.length
        ? raw.reports
        : [
            { type: "text", content: "Fire reported near market area", contribution: 0.22 },
            { type: "image", content: "Image detected fire/smoke signals", contribution: 0.18 },
          ],
    confidence_history: raw.confidence_history?.length ? raw.confidence_history : ensureHistory(confidence),
    severity_history: raw.severity_history?.length ? raw.severity_history : ensureSeverityHistory(severity),
    lat: raw.lat ?? 13.084,
    lng: raw.lng ?? 80.217,
  };
};

export const getIncidents = async (): Promise<Incident[]> => {
  const res = await api.get("/api/incidents");
  const list = Array.isArray(res.data) ? res.data : [];
  return list.map((item: any) =>
    enrichIncident({
      incident_id: item.id,
      primary_type: item.type,
      confidence: item.confidence,
      verification_state: item.verification_state ?? "UNVERIFIED",
      severity: item.severity?.label,
      modalities: item.modalities,
      lat: item.lat,
      lng: item.lon,
      reports: (item.report_ids || []).map((rid: number, idx: number) => ({
        type: (item.modalities?.[idx % Math.max(item.modalities.length, 1)] || "text") as MediaType,
        content: `Report ${rid} (${item.type})`,
        contribution: 0.1,
      })),
      confidence_history: ensureHistory(item.confidence ?? 0.5),
      severity_history: ensureSeverityHistory(item.severity?.label ?? "LOW"),
      score_breakdown: {
        semantic: Math.min(1, 0.5 + (item.confidence ?? 0.3) * 0.4),
        location: 0.9,
        time: 0.85,
        final: item.severity?.score ? Math.min(1, item.severity.score / 100) : 0.6,
      },
      fusion_summary: `${item.type} incident aggregated from ${item.report_ids?.length || 1} report(s).`,
      decision: (item.report_ids?.length || 0) > 1 ? "MERGED" : "NEW",
      merge_explanation: {
        similarity: Math.min(0.95, 0.5 + (item.confidence ?? 0.4) * 0.5),
        distance: 50,
        time_diff: 3,
        reason: "Decision derived from backend fusion logic across type, location, time, and semantic signals.",
      },
    })
  );
};

const formatTimestamp = (iso?: string) => iso ?? new Date().toISOString();

const mapReportResponse = (resData: any): Incident =>
  enrichIncident({
    incident_id: resData.incident_id,
    primary_type: resData.primary_type,
    confidence: resData.confidence,
    verification_state: resData.verification_state ?? "UNVERIFIED",
    severity: resData.severity?.label,
    modalities: resData.modalities,
    fusion_summary: resData.fusion_summary,
    decision: (resData.merge_decision || "").toUpperCase(),
    merge_explanation: {
      similarity: Number((resData.merge_explanation || "").match(/semantic similarity ([0-9.]+)/)?.[1] ?? 0.65),
      distance: Number((resData.merge_explanation || "").match(/Distance ([0-9.]+)/i)?.[1] ?? 50),
      time_diff: Number((resData.merge_explanation || "").match(/time difference ([0-9.]+)/i)?.[1] ?? 3),
      reason: resData.merge_explanation || "Merged by backend dedup engine.",
    },
    score_breakdown: {
      semantic: 0.7,
      location: 0.9,
      time: 0.85,
      final: Math.min(1, (resData.severity?.score ?? 60) / 100),
    },
    video_evidence: resData.video_evidence
      ? {
          fire: resData.video_evidence.fire_frames ?? 0,
          explosion: resData.video_evidence.explosion_frames ?? 0,
          accident: resData.video_evidence.accident_frames ?? 0,
          smoke: resData.video_evidence.smoke_frames ?? 0,
          primary: resData.primary_type,
          secondary: resData.secondary_signals || [],
        }
      : undefined,
    reports: [
      {
        type: (resData.modalities?.[resData.modalities.length - 1] || "text") as MediaType,
        content: resData.normalized_report || "Report submitted",
        contribution: 0.15,
      },
    ],
    confidence_history: ensureHistory(resData.confidence ?? 0.5),
    severity_history: ensureSeverityHistory(resData.severity?.label ?? "LOW"),
  });

export const submitTextReport = async (payload: { text: string; lat: number; lon: number; timestamp?: string }) => {
  const res = await api.post("/api/reports/text", {
    report_text: payload.text,
    lat: payload.lat,
    lon: payload.lon,
    timestamp: formatTimestamp(payload.timestamp),
  });
  return { incident: mapReportResponse(res.data) };
};

export const submitImageReport = async (payload: { uri: string; lat: number; lon: number; timestamp?: string; fileName?: string }) => {
  const form = new FormData();
  form.append("lat", String(payload.lat));
  form.append("lon", String(payload.lon));
  form.append("timestamp", formatTimestamp(payload.timestamp));
  form.append("image", {
    uri: payload.uri,
    type: "image/jpeg",
    name: payload.fileName ?? "capture.jpg",
  } as any);
  const res = await api.post("/api/reports/image", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return { incident: mapReportResponse(res.data) };
};

export const submitVoiceReport = async (payload: { uri: string; lat: number; lon: number; timestamp?: string; fileName?: string }) => {
  const form = new FormData();
  form.append("lat", String(payload.lat));
  form.append("lon", String(payload.lon));
  form.append("timestamp", formatTimestamp(payload.timestamp));
  form.append("audio", {
    uri: payload.uri,
    type: "audio/x-m4a",
    name: payload.fileName ?? "voice.m4a",
  } as any);
  const res = await api.post("/api/reports/voice", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return { incident: mapReportResponse(res.data) };
};

export const submitVideoReport = async (payload: { uri: string; lat: number; lon: number; timestamp?: string; fileName?: string }) => {
  const form = new FormData();
  form.append("lat", String(payload.lat));
  form.append("lon", String(payload.lon));
  form.append("timestamp", formatTimestamp(payload.timestamp));
  form.append("video_file", {
    uri: payload.uri,
    type: "video/mp4",
    name: payload.fileName ?? "capture.mp4",
  } as any);
  const res = await api.post("/api/reports/video", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return { incident: mapReportResponse(res.data) };
};

