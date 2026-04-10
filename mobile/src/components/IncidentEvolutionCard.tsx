import { Text, View } from "react-native";
import { SeverityLabel } from "../types/incident";
import { colors } from "../theme/colors";

const dotColor = (sev: SeverityLabel) => (sev === "HIGH" ? colors.high : sev === "MEDIUM" ? colors.medium : colors.low);

export default function IncidentEvolutionCard({ severityHistory }: { severityHistory: SeverityLabel[] }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      {severityHistory.map((s, idx) => (
        <View key={`${s}-${idx}`} style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: 8 }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
            <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: dotColor(s) }} />
            <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>
              {idx === 0 ? "Initial" : idx === severityHistory.length - 1 ? "Final" : "Updated"}
            </Text>
          </View>
          <Text style={{ color: colors.textPrimary, fontWeight: "900" }}>{s}</Text>
        </View>
      ))}
    </View>
  );
}

