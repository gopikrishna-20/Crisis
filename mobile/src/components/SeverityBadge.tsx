import { Text, View } from "react-native";
import { colors } from "../theme/colors";

export default function SeverityBadge({ severity, score }: { severity: "LOW" | "MEDIUM" | "HIGH"; score: number }) {
  const bg = severity === "HIGH" ? colors.high : severity === "MEDIUM" ? colors.medium : colors.low;
  return (
    <View
      style={{
        backgroundColor: bg,
        borderRadius: 14,
        paddingHorizontal: 10,
        paddingVertical: 6,
        alignSelf: "flex-start",
        borderWidth: 1,
        borderColor: "#00000040",
      }}
    >
      <Text style={{ color: "#fff", fontWeight: "800" }}>
        {severity} ({score})
      </Text>
    </View>
  );
}
