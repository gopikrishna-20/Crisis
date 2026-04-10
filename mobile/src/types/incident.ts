export type SeverityLabel = "LOW" | "MEDIUM" | "HIGH";
export type DecisionLabel = "MERGED" | "NEW" | "UNCERTAIN";
export type MediaType = "text" | "image" | "video" | "voice";

export type ScoreBreakdown = {
  semantic: number;
  location: number;
  time: number;
  final: number;
};

export type MergeExplanation = {
  similarity: number;
  distance: number;
  time_diff: number;
  reason: string;
};

export type VideoEvidence = {
  fire: number;
  explosion: number;
  accident: number;
  smoke: number;
  primary: string;
  secondary: string[];
};

export type IncidentReport = {
  type: MediaType;
  content: string;
  contribution: number;
};

export type Incident = {
  incident_id: string | number;
  primary_type: string;
  confidence: number;
  severity: SeverityLabel;
  modalities: MediaType[];
  fusion_summary: string;
  score_breakdown: ScoreBreakdown;
  decision: DecisionLabel;
  merge_explanation: MergeExplanation;
  video_evidence?: VideoEvidence;
  reports: IncidentReport[];
  confidence_history: number[];
  severity_history: SeverityLabel[];
  lat: number;
  lng: number;
};

export type SubmitReportRequest = {
  text: string;
  location: { lat: number; lng: number };
  media_type: MediaType;
  file?: any;
};

export type SubmitReportResponse = {
  incident_id: string | number;
};
