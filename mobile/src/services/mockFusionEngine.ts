import { Incident, IngestResponse, Modality, PrimaryType, ReportEntry, VideoEvidence } from "../types/domain";

type BasePayload = {
  lat: number;
  lon: number;
  timestamp: string;
  content: string;
  detectedType: PrimaryType;
  preview?: string;
  videoEvidence?: VideoEvidence;
};

let incidentCounter = 1;
let reportCounter = 1;
const incidents: Incident[] = [
  {
    incident_id: "INC-001",
    primary_type: "fire",
    severity: "HIGH",
    severity_score: 58,
    confidence: 0.82,
    lat: 13.084,
    lon: 80.217,
    modalities: ["text", "image", "video"],
    fusion_summary: "Fire incident confirmed by text, image and video reports",
    reports: [
      { id: "REP-001", type: "text", content: "Fire in T Nagar market", timestamp: new Date().toISOString() },
      { id: "REP-002", type: "image", content: "Image report", preview: "mock://image", timestamp: new Date().toISOString() },
      { id: "REP-003", type: "video", content: "Video report", preview: "mock://video", timestamp: new Date().toISOString() },
    ],
    video_evidence: { frame_count: 6, fire_frames: 4, explosion_frames: 2, accident_frames: 0, smoke_frames: 3 },
    merge_explanation: "Merged due to type match, proximity, and semantic similarity 0.79",
    updated_at: new Date().toISOString(),
  },
];

const baseSeverity: Record<PrimaryType, number> = {
  fire: 30,
  explosion: 40,
  accident: 20,
  smoke: 15,
  power_outage: 10,
};

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const distanceMeters = (aLat: number, aLon: number, bLat: number, bLon: number) => {
  const dx = (aLat - bLat) * 111_320;
  const dy = (aLon - bLon) * 111_320;
  return Math.sqrt(dx * dx + dy * dy);
};

const semanticSimilarity = (a: string, b: string) => {
  const aSet = new Set(a.toLowerCase().split(/\s+/));
  const bSet = new Set(b.toLowerCase().split(/\s+/));
  const inter = [...aSet].filter((word) => bSet.has(word)).length;
  return Math.min(0.95, 0.25 + inter * 0.18);
};

const pickSeverity = (score: number): Incident["severity"] => {
  if (score > 40) return "HIGH";
  if (score > 20) return "MEDIUM";
  return "LOW";
};

const makeFusionSummary = (modalities: Modality[], primary: PrimaryType) => {
  const list = [...new Set(modalities)].join(", ");
  return `${primary[0].toUpperCase() + primary.slice(1)} incident confirmed by ${list} reports in the same area`;
};

export const ingestMockReport = async (modality: Modality, payload: BasePayload): Promise<IngestResponse> => {
  await wait(900);

  const best = incidents
    .map((incident) => {
      const d = distanceMeters(payload.lat, payload.lon, incident.lat, incident.lon);
      const t = Math.abs(new Date(payload.timestamp).getTime() - new Date(incident.updated_at).getTime()) / 60000;
      const sim = semanticSimilarity(payload.content, incident.reports[incident.reports.length - 1]?.content ?? incident.fusion_summary);
      return { incident, d, t, sim };
    })
    .sort((a, b) => a.d - b.d)[0];

  const canMerge =
    !!best &&
    best.d < 750 &&
    best.t < 20 &&
    (best.incident.primary_type === payload.detectedType || best.sim > 0.55);

  const report: ReportEntry = {
    id: `REP-${String(reportCounter++).padStart(3, "0")}`,
    type: modality,
    content: payload.content,
    preview: payload.preview,
    timestamp: payload.timestamp,
  };

  if (canMerge && best) {
    best.incident.reports.push(report);
    best.incident.modalities = [...new Set([...best.incident.modalities, modality])];
    best.incident.video_evidence = payload.videoEvidence ?? best.incident.video_evidence;
    const oldConfidence = best.incident.confidence;
    const nextConfidence = Math.min(1, best.incident.reports.length / 5);
    best.incident.confidence = Math.max(oldConfidence, best.incident.reports.length === 1 ? 0.6 : nextConfidence);
    best.incident.severity_score = baseSeverity[best.incident.primary_type] + best.incident.reports.length * 6;
    best.incident.severity = pickSeverity(best.incident.severity_score);
    best.incident.fusion_summary = makeFusionSummary(best.incident.modalities, best.incident.primary_type);
    best.incident.merge_explanation = `Merged due to ${best.incident.primary_type} signal alignment, distance ${Math.round(
      best.d
    )}m, time gap ${best.t.toFixed(1)}min, semantic similarity ${best.sim.toFixed(2)}.`;
    best.incident.updated_at = payload.timestamp;
    return { incident: { ...best.incident }, merge_decision: "merged", merge_explanation: best.incident.merge_explanation };
  }

  const id = `INC-${String(++incidentCounter).padStart(3, "0")}`;
  const score = baseSeverity[payload.detectedType] + 6;
  const created: Incident = {
    incident_id: id,
    primary_type: payload.detectedType,
    severity_score: score,
    severity: pickSeverity(score),
    confidence: 0.6,
    lat: payload.lat,
    lon: payload.lon,
    modalities: [modality],
    fusion_summary: `${payload.detectedType} incident initiated by ${modality} report`,
    reports: [report],
    video_evidence: payload.videoEvidence,
    merge_explanation: "Created as new incident: no nearby candidate passed type/time/similarity checks.",
    updated_at: payload.timestamp,
  };
  incidents.push(created);
  return { incident: { ...created }, merge_decision: "new", merge_explanation: created.merge_explanation };
};

export const listMockIncidents = async (): Promise<Incident[]> => {
  await wait(500);
  return incidents.map((x) => ({ ...x }));
};

export const getMockIncidentById = async (id: string): Promise<Incident | undefined> => {
  await wait(250);
  const found = incidents.find((x) => x.incident_id === id);
  return found ? { ...found } : undefined;
};
