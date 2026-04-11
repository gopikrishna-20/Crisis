import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { AppScreenProps } from "../types/navigation";
import { getIncidents } from "../services/api";
import { Incident, verificationStateLabel } from "../types/incident";
import { ui } from "../theme/styles";
import SeverityBadge from "../components/SeverityBadge";
import ConfidenceBar from "../components/ConfidenceBar";
import ModalityIcons from "../components/ModalityIcons";
import { colors } from "../theme/colors";
import DecisionPill from "../components/DecisionPill";
import ScoreBreakdown from "../components/ScoreBreakdown";
import MergeExplanationCard from "../components/MergeExplanationCard";
import VideoEvidenceCard from "../components/VideoEvidenceCard";
import ConfidenceTimeline from "../components/ConfidenceTimeline";
import ReportBreakdownCard from "../components/ReportBreakdownCard";
import IncidentEvolutionCard from "../components/IncidentEvolutionCard";

const Expand = ({
  title,
  open,
  onPress,
  children,
}: {
  title: string;
  open: boolean;
  onPress: () => void;
  children: React.ReactNode;
}) => (
  <View style={ui.card}>
    <Pressable onPress={onPress} style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
      <Text style={{ fontSize: 16, fontWeight: "800" }}>{title}</Text>
      <Text>{open ? "▲" : "▼"}</Text>
    </Pressable>
    {open ? <View style={{ marginTop: 10 }}>{children}</View> : null}
  </View>
);

export default function IncidentDetailScreen({ route }: AppScreenProps<"IncidentDetail">) {
  const insets = useSafeAreaInsets();
  const [incident, setIncident] = useState<Incident | null>(null);
  const [loading, setLoading] = useState(true);
  const [openReports, setOpenReports] = useState(true);
  const [openMerge, setOpenMerge] = useState(true);
  const [openVideo, setOpenVideo] = useState(true);
  const [openScore, setOpenScore] = useState(true);
  const [openConfidence, setOpenConfidence] = useState(true);
  const [openEvolution, setOpenEvolution] = useState(true);

  useEffect(() => {
    const run = async () => {
      try {
        const list = await getIncidents();
        setIncident(list.find((x) => String(x.incident_id) === route.params.incidentId) ?? null);
      } finally {
        setLoading(false);
      }
    };
    void run();
  }, [route.params.incidentId]);

  if (loading) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator color={colors.primary} />
      </View>
    );
  }

  if (!incident) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 20 }}>
        <Text style={{ fontSize: 22, fontWeight: "800" }}>Incident not found</Text>
      </View>
    );
  }

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.background }}
      contentContainerStyle={[ui.scrollContent, { paddingBottom: Math.max(32, insets.bottom + 24) }]}
      keyboardShouldPersistTaps="handled"
      keyboardDismissMode="on-drag"
      nestedScrollEnabled
      showsVerticalScrollIndicator
    >
      <View style={ui.card}>
        <Text style={ui.heading} numberOfLines={1}>
          {incident.primary_type}
        </Text>
        <Text style={{ color: colors.textSecondary, fontWeight: "800", marginTop: 4 }}>{incident.incident_id}</Text>
        <View style={{ marginTop: 10, flexDirection: "row", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
          <SeverityBadge severity={incident.severity} score={Math.round(incident.score_breakdown.final * 100)} />
          <DecisionPill decision={incident.decision} />
        </View>
        <View style={{ marginTop: 12 }}>
          <ConfidenceBar value={incident.confidence} />
        </View>
        <View style={{ marginTop: 12, backgroundColor: colors.surface2, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: colors.border }}>
          <Text style={{ color: colors.textSecondary, fontWeight: "800", marginBottom: 4 }}>Verification</Text>
          <Text style={{ color: colors.textPrimary, fontWeight: "800" }}>{verificationStateLabel(incident.verification_state)}</Text>
          <Text style={{ color: colors.textSecondary, fontSize: 12, marginTop: 6, lineHeight: 16 }}>
            Trust tier from fusion (with your server, this caps how high automated severity can go).
          </Text>
        </View>
        <Text style={{ marginTop: 12, marginBottom: 8, fontWeight: "900", color: colors.textPrimary }}>Modalities</Text>
        <ModalityIcons modalities={incident.modalities} />
        <View style={{ marginTop: 12, backgroundColor: colors.surface2, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: colors.border }}>
          <Text style={{ color: colors.textSecondary, fontWeight: "800", marginBottom: 6 }}>Fusion summary</Text>
          <Text style={{ color: colors.textPrimary, lineHeight: 20 }}>{incident.fusion_summary}</Text>
        </View>
      </View>

      <Expand title="Score Breakdown" open={openScore} onPress={() => setOpenScore((x) => !x)}>
        <ScoreBreakdown breakdown={incident.score_breakdown} />
        <View style={{ marginTop: 10 }}>
          <Text style={{ color: colors.textSecondary, fontWeight: "800" }}>Decision</Text>
          <Text style={{ color: colors.textPrimary, fontWeight: "900", marginTop: 4 }}>
            {incident.decision} (final score {incident.score_breakdown.final.toFixed(2)})
          </Text>
        </View>
      </Expand>

      <Expand title="🧠 Merge Explanation" open={openMerge} onPress={() => setOpenMerge((x) => !x)}>
        <MergeExplanationCard explanation={incident.merge_explanation} />
      </Expand>

      <Expand title="Reports List" open={openReports} onPress={() => setOpenReports((x) => !x)}>
        <ReportBreakdownCard reports={incident.reports} />
      </Expand>

      {incident.video_evidence ? (
        <Expand title="🎥 Video Evidence Breakdown" open={openVideo} onPress={() => setOpenVideo((x) => !x)}>
          <VideoEvidenceCard evidence={incident.video_evidence} />
        </Expand>
      ) : null}

      <Expand title="📊 Confidence Evolution" open={openConfidence} onPress={() => setOpenConfidence((x) => !x)}>
        <ConfidenceTimeline history={incident.confidence_history} />
      </Expand>

      <Expand title="📈 Incident Evolution" open={openEvolution} onPress={() => setOpenEvolution((x) => !x)}>
        <IncidentEvolutionCard severityHistory={incident.severity_history} />
      </Expand>
    </ScrollView>
  );
}
