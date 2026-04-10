import { View, Text } from "react-native";
import { colors } from "../theme/colors";

export default function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.max(0, Math.min(1, value));
  return (
    <View>
      <Text style={{ fontWeight: "800", marginBottom: 6, color: colors.textPrimary }}>Confidence {(pct * 100).toFixed(0)}%</Text>
      <View style={{ height: 10, borderRadius: 10, backgroundColor: "#0b1220", overflow: "hidden", borderWidth: 1, borderColor: colors.border }}>
        <View style={{ width: `${pct * 100}%`, height: "100%", backgroundColor: colors.primary }} />
      </View>
    </View>
  );
}
