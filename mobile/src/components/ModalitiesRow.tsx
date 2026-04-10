import { MaterialCommunityIcons } from "@expo/vector-icons";
import { Text, View } from "react-native";
import { Modality } from "../types/domain";
import { colors } from "../theme/colors";

const iconByModality: Record<Modality, keyof typeof MaterialCommunityIcons.glyphMap> = {
  text: "text-box-outline",
  voice: "microphone-outline",
  image: "image-outline",
  video: "video-outline",
};

export default function ModalitiesRow({ modalities }: { modalities: Modality[] }) {
  return (
    <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
      {modalities.map((m) => (
        <View
          key={m}
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: 5,
            backgroundColor: "#fff1f2",
            borderColor: colors.border,
            borderWidth: 1,
            borderRadius: 999,
            paddingVertical: 5,
            paddingHorizontal: 10,
          }}
        >
          <MaterialCommunityIcons name={iconByModality[m]} size={16} color={colors.primaryDark} />
          <Text style={{ fontWeight: "700", textTransform: "capitalize" }}>{m}</Text>
        </View>
      ))}
    </View>
  );
}
