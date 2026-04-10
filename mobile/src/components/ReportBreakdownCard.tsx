import { Text, View } from "react-native";
import { IncidentReport } from "../types/incident";
import { colors } from "../theme/colors";

export default function ReportBreakdownCard({ reports }: { reports: IncidentReport[] }) {
  return (
    <View style={{ backgroundColor: colors.surface2, borderRadius: 14, borderWidth: 1, borderColor: colors.border, padding: 12 }}>
      {reports.map((r, idx) => (
        <View
          key={`${r.type}-${idx}`}
          style={{
            paddingVertical: 10,
            borderBottomWidth: idx === reports.length - 1 ? 0 : 1,
            borderBottomColor: colors.border,
          }}
        >
          <Text style={{ color: colors.textPrimary, fontWeight: "900", textTransform: "uppercase" }}>{r.type}</Text>
          <Text style={{ color: colors.textSecondary, marginTop: 4 }}>{r.content}</Text>
          <Text style={{ color: colors.textPrimary, marginTop: 6, fontWeight: "800" }}>
            Contribution: +{r.contribution.toFixed(2)}
          </Text>
        </View>
      ))}
    </View>
  );
}

