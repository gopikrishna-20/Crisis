import { useEffect, useState } from "react";
import * as Location from "expo-location";

type GeoState = {
  lat: number;
  lon: number;
  loading: boolean;
  error?: string;
};

export const useCurrentLocation = () => {
  const [state, setState] = useState<GeoState>({ lat: 13.084, lon: 80.217, loading: true });

  useEffect(() => {
    const load = async () => {
      try {
        const { status } = await Location.requestForegroundPermissionsAsync();
        if (status !== "granted") {
          setState((prev) => ({ ...prev, loading: false, error: "Location permission denied" }));
          return;
        }
        const pos = await Location.getCurrentPositionAsync({});
        setState({
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          loading: false,
        });
      } catch {
        setState((prev) => ({ ...prev, loading: false, error: "Unable to fetch location" }));
      }
    };
    void load();
  }, []);

  return state;
};
