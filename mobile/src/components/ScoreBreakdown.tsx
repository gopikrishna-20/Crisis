import { Text, View } from "react-native";
import { ScoreBreakdown as Breakdown } from "../types/incident";
import { colors } from "../theme/colors";

const Row = ({ label, value }: { label: string; value: number }) => (
  <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
    <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>{label}</Text>
    <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{value.toFixed(2)}</Text>
  </View>
);

export default function ScoreBreakdown({ breakdown }: { breakdown: Breakdown }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      <Row label="Semantic similarity" value={breakdown.semantic} />
      <Row label="Location score" value={breakdown.location} />
      <Row label="Time score" value={breakdown.time} />
      <View style={{ height: 1, backgroundColor: colors.border, marginVertical: 6 }} />
      <Row label="Final score" value={breakdown.final} />
    </View>
  );
}

