import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { useCurrentLocation } from "../hooks/useCurrentLocation";

type DemoLocationContextValue = {
  /** GPS from device (always available for fallback) */
  gpsLat: number;
  gpsLon: number;
  gpsLoading: boolean;
  gpsError?: string;
  /** When true, API calls use manual lat/lon if they parse as valid */
  demoModeEnabled: boolean;
  setDemoModeEnabled: (v: boolean) => void;
  demoLatStr: string;
  demoLonStr: string;
  setDemoLatStr: (s: string) => void;
  setDemoLonStr: (s: string) => void;
  demoCoordsValid: boolean;
  /** Use for all report submissions */
  effectiveLat: number;
  effectiveLon: number;
  /** True when manual coordinates are actively used */
  usingManualCoords: boolean;
};

const DemoLocationContext = createContext<DemoLocationContextValue | null>(null);

function parseCoord(latStr: string, lonStr: string): { lat: number; lon: number; valid: boolean } {
  const lat = parseFloat(latStr.trim().replace(",", "."));
  const lon = parseFloat(lonStr.trim().replace(",", "."));
  if (Number.isNaN(lat) || Number.isNaN(lon)) return { lat: 0, lon: 0, valid: false };
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return { lat: 0, lon: 0, valid: false };
  return { lat, lon, valid: true };
}

export function DemoLocationProvider({ children }: { children: ReactNode }) {
  const { lat: gpsLat, lon: gpsLon, loading: gpsLoading, error: gpsError } = useCurrentLocation();
  const [demoModeEnabled, setDemoModeEnabled] = useState(false);
  const [demoLatStr, setDemoLatStr] = useState("13.0840");
  const [demoLonStr, setDemoLonStr] = useState("80.2170");

  const { lat: pLat, lon: pLon, valid: demoCoordsValid } = useMemo(
    () => parseCoord(demoLatStr, demoLonStr),
    [demoLatStr, demoLonStr]
  );

  const usingManualCoords = demoModeEnabled && demoCoordsValid;
  const effectiveLat = usingManualCoords ? pLat : gpsLat;
  const effectiveLon = usingManualCoords ? pLon : gpsLon;

  const value = useMemo<DemoLocationContextValue>(
    () => ({
      gpsLat,
      gpsLon,
      gpsLoading,
      gpsError,
      demoModeEnabled,
      setDemoModeEnabled,
      demoLatStr,
      demoLonStr,
      setDemoLatStr,
      setDemoLonStr,
      demoCoordsValid,
      effectiveLat,
      effectiveLon,
      usingManualCoords,
    }),
    [
      gpsLat,
      gpsLon,
      gpsLoading,
      gpsError,
      demoModeEnabled,
      demoLatStr,
      demoLonStr,
      demoCoordsValid,
      effectiveLat,
      effectiveLon,
      usingManualCoords,
    ]
  );

  return <DemoLocationContext.Provider value={value}>{children}</DemoLocationContext.Provider>;
}

export function useReportLocation() {
  const ctx = useContext(DemoLocationContext);
  if (!ctx) throw new Error("useReportLocation must be used within DemoLocationProvider");
  return ctx;
}
