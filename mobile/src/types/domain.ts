export type Modality = "text" | "voice" | "image" | "video";
export type SeverityLabel = "LOW" | "MEDIUM" | "HIGH";
export type PrimaryType = "fire" | "explosion" | "accident" | "smoke" | "power_outage";

export type ReportEntry = {
  id: string;
  type: Modality;
  content: string;
  preview?: string;
  timestamp: string;
};

export type VideoEvidence = {
  frame_count: number;
  fire_frames: number;
  explosion_frames: number;
  accident_frames: number;
  smoke_frames: number;
};

export type Incident = {
  incident_id: string;
  primary_type: PrimaryType;
  severity: SeverityLabel;
  severity_score: number;
  confidence: number;
  lat: number;
  lon: number;
  modalities: Modality[];
  fusion_summary: string;
  reports: ReportEntry[];
  video_evidence?: VideoEvidence;
  merge_explanation: string;
  updated_at: string;
};

export type IngestResponse = {
  incident: Incident;
  merge_decision: "new" | "merged";
  merge_explanation: string;
};
