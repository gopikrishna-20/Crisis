import { StyleSheet } from "react-native";
import { colors } from "./colors";

export const ui = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: colors.background,
    padding: 16,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 14,
    marginBottom: 12,
  },
  heading: {
    fontSize: 24,
    fontWeight: "800",
    color: colors.textPrimary,
  },
  subheading: {
    fontSize: 14,
    color: colors.textSecondary,
  },
  mono: {
    fontFamily: "monospace",
  },
});
