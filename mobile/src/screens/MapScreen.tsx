import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import MapView, { Marker, Region } from "react-native-maps";
import { AppScreenProps } from "../types/navigation";
import { getIncidents } from "../services/api";
import { Incident } from "../types/incident";
import { colors } from "../theme/colors";

const severityColor = (sev: Incident["severity"]) => {
  if (sev === "HIGH") return colors.high;
  if (sev === "MEDIUM") return colors.medium;
  return colors.low;
};

export default function MapScreen({ navigation }: AppScreenProps<"Map">) {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [region, setRegion] = useState<Region>({
    latitude: 13.084,
    longitude: 80.217,
    latitudeDelta: 0.15,
    longitudeDelta: 0.15,
  });

  useEffect(() => {
    const run = async () => {
      try {
        setIncidents(await getIncidents());
      } finally {
        setLoading(false);
      }
    };
    void run();
  }, []);

  const showCluster = useMemo(() => region.latitudeDelta > 0.22, [region.latitudeDelta]);
  const clusterCenter = useMemo(
    () => ({
      latitude: incidents.reduce((sum, x) => sum + x.lat, 0) / Math.max(incidents.length, 1),
      longitude: incidents.reduce((sum, x) => sum + x.lng, 0) / Math.max(incidents.length, 1),
    }),
    [incidents]
  );

  if (loading) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator color={colors.primary} />
      </View>
    );
  }

  if (!incidents.length) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 20 }}>
        <Text style={{ fontSize: 22, fontWeight: "800", marginBottom: 8 }}>No incidents yet</Text>
        <Text style={{ textAlign: "center", color: colors.textSecondary }}>Once reports are submitted, fused incidents appear on map markers.</Text>
      </View>
    );
  }

  return (
    <MapView style={{ flex: 1 }} initialRegion={region} onRegionChangeComplete={setRegion}>
      {showCluster ? (
        <Marker coordinate={clusterCenter} title={`${incidents.length} incidents`} description="Zoom in to split clustered incidents" pinColor={colors.primaryDark} />
      ) : (
        incidents.map((incident) => (
          <Marker
            key={String(incident.incident_id)}
            coordinate={{ latitude: incident.lat, longitude: incident.lng }}
            pinColor={severityColor(incident.severity)}
            title={`${incident.primary_type.toUpperCase()} • ${incident.severity}`}
            description={incident.fusion_summary}
            onCalloutPress={() => navigation.navigate("IncidentDetail", { incidentId: String(incident.incident_id) })}
          />
        ))
      )}
    </MapView>
  );
}
