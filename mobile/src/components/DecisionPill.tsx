import { Text, View } from "react-native";
import { DecisionLabel } from "../types/incident";
import { colors } from "../theme/colors";

export default function DecisionPill({ decision }: { decision: DecisionLabel }) {
  const bg = decision === "MERGED" ? colors.merged : decision === "NEW" ? colors.new : colors.uncertain;
  const text = decision === "UNCERTAIN" ? "#111827" : "#0b0f14";
  return (
    <View style={{ backgroundColor: bg, borderRadius: 999, paddingVertical: 6, paddingHorizontal: 10, alignSelf: "flex-start" }}>
      <Text style={{ fontWeight: "900", letterSpacing: 0.4, color: text }}>{decision}</Text>
    </View>
  );
}

