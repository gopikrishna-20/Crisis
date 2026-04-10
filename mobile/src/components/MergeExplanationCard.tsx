import { Text, View } from "react-native";
import { MergeExplanation } from "../types/incident";
import { colors } from "../theme/colors";

export default function MergeExplanationCard({ explanation }: { explanation: MergeExplanation }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
        <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>Similarity</Text>
        <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{explanation.similarity.toFixed(2)}</Text>
      </View>
      <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
        <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>Distance</Text>
        <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{Math.round(explanation.distance)} m</Text>
      </View>
      <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
        <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>Time difference</Text>
        <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{explanation.time_diff.toFixed(1)} min</Text>
      </View>
      <View style={{ height: 1, backgroundColor: colors.border, marginVertical: 8 }} />
      <Text style={{ color: colors.textPrimary, lineHeight: 20 }}>{explanation.reason}</Text>
    </View>
  );
}

