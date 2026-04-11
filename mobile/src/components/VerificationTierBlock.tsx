import { Text, View } from "react-native";
import { colors } from "../theme/colors";
import { verificationStateLabel } from "../types/incident";

/** Shows backend `verification_state` immediately below the confidence bar. */
export default function VerificationTierBlock({ verificationState }: { verificationState: string }) {
  const code = String(verificationState || "UNVERIFIED").trim() || "UNVERIFIED";
  return (
    <View style={{ marginTop: 10 }}>
      <Text style={{ fontSize: 12, fontWeight: "800", color: colors.textSecondary, marginBottom: 4 }}>Verification tier</Text>
      <Text style={{ fontSize: 15, fontWeight: "900", color: colors.textPrimary }}>{verificationStateLabel(code)}</Text>
      <Text
        style={{
          marginTop: 4,
          fontSize: 11,
          fontWeight: "700",
          letterSpacing: 0.3,
          color: colors.textSecondary,
        }}
      >
        {code}
      </Text>
    </View>
  );
}
