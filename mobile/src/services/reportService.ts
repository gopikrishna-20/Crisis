import { ingestMockReport } from "./mockFusionEngine";
import { IngestResponse, PrimaryType, VideoEvidence } from "../types/domain";

type SubmitPayload = {
  text: string;
  lat: number;
  lon: number;
  timestamp: string;
  detectedType: PrimaryType;
};

const unstableNetwork = async () => {
  if (Math.random() < 0.12) {
    throw new Error("Mock network failure while ingesting report.");
  }
};

export const sendTextReport = async (data: SubmitPayload): Promise<IngestResponse> => {
  await unstableNetwork();
  return ingestMockReport("text", {
    lat: data.lat,
    lon: data.lon,
    timestamp: data.timestamp,
    detectedType: data.detectedType,
    content: data.text,
  });
};

export const sendVoiceReport = async (transcript: SubmitPayload): Promise<IngestResponse> => {
  await unstableNetwork();
  return ingestMockReport("voice", {
    lat: transcript.lat,
    lon: transcript.lon,
    timestamp: transcript.timestamp,
    detectedType: transcript.detectedType,
    content: transcript.text,
  });
};

export const sendImageReport = async (data: Omit<SubmitPayload, "text"> & { uri: string }): Promise<IngestResponse> => {
  await unstableNetwork();
  return ingestMockReport("image", {
    lat: data.lat,
    lon: data.lon,
    timestamp: data.timestamp,
    detectedType: data.detectedType,
    content: `Image analysis detected ${data.detectedType} signals`,
    preview: data.uri,
  });
};

export const sendVideoReport = async (
  data: Omit<SubmitPayload, "text"> & { uri: string; evidence: VideoEvidence }
): Promise<IngestResponse> => {
  await unstableNetwork();
  return ingestMockReport("video", {
    lat: data.lat,
    lon: data.lon,
    timestamp: data.timestamp,
    detectedType: data.detectedType,
    content: `Video shows ${data.detectedType} with multimodal evidence`,
    preview: data.uri,
    videoEvidence: data.evidence,
  });
};
