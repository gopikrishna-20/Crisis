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

/** Backend fusion verification (caps LLM severity); see app/services/severity_service.py */
export type VerificationState =
  | "UNVERIFIED"
  | "UNVERIFIED_HIGH_POTENTIAL"
  | "PARTIALLY_VERIFIED"
  | "VERIFIED"
  | "ESCALATED_FOR_HUMAN_REVIEW"
  | "SUSPICIOUS";

export function verificationStateLabel(state: string): string {
  const m: Record<string, string> = {
    UNVERIFIED: "Unverified",
    UNVERIFIED_HIGH_POTENTIAL: "Unverified · high potential",
    PARTIALLY_VERIFIED: "Partially verified",
    VERIFIED: "Verified",
    ESCALATED_FOR_HUMAN_REVIEW: "Escalated for review",
    SUSPICIOUS: "Suspicious / conflicting signals",
  };
  return m[state] ?? state.replace(/_/g, " ");
}

export type Incident = {
  incident_id: string | number;
  primary_type: string;
  confidence: number;
  /** Fusion verification tier from API (drives severity cap server-side) */
  verification_state: VerificationState | string;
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
