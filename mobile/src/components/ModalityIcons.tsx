import { MaterialCommunityIcons } from "@expo/vector-icons";
import { View } from "react-native";
import { MediaType } from "../types/incident";
import { colors } from "../theme/colors";

const iconByType: Record<MediaType, keyof typeof MaterialCommunityIcons.glyphMap> = {
  text: "text-box-outline",
  voice: "microphone-outline",
  image: "image-outline",
  video: "video-outline",
};

export default function ModalityIcons({ modalities }: { modalities: MediaType[] }) {
  return (
    <View style={{ flexDirection: "row", gap: 10 }}>
      {modalities.map((m) => (
        <View
          key={m}
          style={{
            width: 34,
            height: 34,
            borderRadius: 10,
            backgroundColor: colors.surface2,
            borderWidth: 1,
            borderColor: colors.border,
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <MaterialCommunityIcons name={iconByType[m]} size={18} color={colors.textPrimary} />
        </View>
      ))}
    </View>
  );
}

