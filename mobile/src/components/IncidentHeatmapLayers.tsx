import { Fragment } from "react";
import { Circle } from "react-native-maps";
import { Incident } from "../types/incident";

/** RGB per severity — matches map pin / theme colors */
const severityRgb = (sev: Incident["severity"]): [number, number, number] => {
  if (sev === "HIGH") return [255, 45, 85];
  if (sev === "MEDIUM") return [255, 138, 0];
  return [34, 197, 94];
};

/**
 * Proximity “heatmap” via stacked translucent circles (react-native-maps has no Heatmap on all platforms).
 * Radius scales with corroboration (report count) and confidence; overlap builds intensity visually.
 */
export function IncidentHeatmapLayers({ incidents }: { incidents: Incident[] }) {
  return (
    <>
      {incidents.map((incident) => {
        const [r, g, b] = severityRgb(incident.severity);
        const reportCount = Math.max(1, incident.reports?.length ?? 1);
        const baseRadiusM = Math.min(
          950,
          Math.max(140, 150 + reportCount * 95 + incident.confidence * 240)
        );
        const center = { latitude: incident.lat, longitude: incident.lng };
        const layers: { radius: number; a: number }[] = [
          { radius: baseRadiusM * 2.1, a: 0.07 },
          { radius: baseRadiusM * 1.35, a: 0.11 },
          { radius: baseRadiusM * 0.75, a: 0.18 },
        ];
        return (
          <Fragment key={`heat-${String(incident.incident_id)}`}>
            {layers.map((layer, i) => (
              <Circle
                key={`${incident.incident_id}-${i}`}
                center={center}
                radius={layer.radius}
                strokeWidth={0}
                strokeColor="transparent"
                fillColor={`rgba(${r},${g},${b},${layer.a})`}
              />
            ))}
          </Fragment>
        );
      })}
    </>
  );
}
