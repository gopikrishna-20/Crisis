import { Text, View } from "react-native";
import { colors } from "../theme/colors";

export default function ConfidenceTimeline({ history }: { history: number[] }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      {history.map((c, idx) => (
        <View key={idx} style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 6 }}>
          <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>Report {idx + 1}</Text>
          <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{c.toFixed(2)}</Text>
        </View>
      ))}
    </View>
  );
}

