import { Pressable, Text, View } from "react-native";
import { Incident, verificationStateLabel } from "../types/incident";
import { colors } from "../theme/colors";
import ConfidenceBar from "./ConfidenceBar";
import SeverityBadge from "./SeverityBadge";
import ModalityIcons from "./ModalityIcons";

export default function IncidentCard({ incident, onPress }: { incident: Incident; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      style={{
        backgroundColor: colors.surface,
        borderRadius: 18,
        borderWidth: 1,
        borderColor: colors.border,
        padding: 14,
        marginBottom: 12,
      }}
    >
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" }}>
        <View style={{ flex: 1, paddingRight: 10 }}>
          <Text style={{ color: colors.textSecondary, fontWeight: "700" }}>{incident.incident_id}</Text>
          <Text style={{ color: colors.textPrimary, fontSize: 18, fontWeight: "900", textTransform: "capitalize", marginTop: 2 }}>
            {incident.primary_type}
          </Text>
        </View>
        <SeverityBadge severity={incident.severity} score={Math.round(incident.score_breakdown.final * 100)} />
      </View>

      <View style={{ marginTop: 10 }}>
        <ConfidenceBar value={incident.confidence} />
      </View>
      <Text style={{ color: colors.textSecondary, fontSize: 12, fontWeight: "700", marginTop: 8 }}>
        {verificationStateLabel(incident.verification_state)}
      </Text>

      <View style={{ marginTop: 10, flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text style={{ color: colors.textSecondary, flex: 1 }} numberOfLines={2}>
          {incident.fusion_summary}
        </Text>
        <View style={{ marginLeft: 10 }}>
          <ModalityIcons modalities={incident.modalities} />
        </View>
      </View>
    </Pressable>
  );
}

