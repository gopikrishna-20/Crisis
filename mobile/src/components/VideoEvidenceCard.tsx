import { Text, View } from "react-native";
import { VideoEvidence } from "../types/incident";
import { colors } from "../theme/colors";

const Stat = ({ label, value }: { label: string; value: number | string }) => (
  <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
    <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>{label}</Text>
    <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{value}</Text>
  </View>
);

export default function VideoEvidenceCard({ evidence }: { evidence: VideoEvidence }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      <Stat label="Primary type" value={evidence.primary} />
      <Stat label="Secondary signals" value={evidence.secondary.length ? evidence.secondary.join(", ") : "—"} />
      <View style={{ height: 1, backgroundColor: colors.border, marginVertical: 8 }} />
      <Stat label="Fire frames" value={evidence.fire} />
      <Stat label="Explosion frames" value={evidence.explosion} />
      <Stat label="Accident frames" value={evidence.accident} />
      <Stat label="Smoke frames" value={evidence.smoke} />
    </View>
  );
}

