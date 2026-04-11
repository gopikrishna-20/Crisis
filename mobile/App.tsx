import "react-native-gesture-handler";
import { StatusBar } from "expo-status-bar";
import { NavigationContainer, DefaultTheme } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";
import HomeScreen from "./src/screens/HomeScreen";
import MapScreen from "./src/screens/MapScreen";
import CameraScreen from "./src/screens/CameraScreen";
import IncidentDetailScreen from "./src/screens/IncidentDetailScreen";
import { AppStackParamList } from "./src/types/navigation";
import { colors } from "./src/theme/colors";
import { DemoLocationProvider } from "./src/context/DemoLocationContext";

const Stack = createNativeStackNavigator<AppStackParamList>();

const navTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    background: colors.background,
    card: colors.surface,
    text: colors.textPrimary,
    border: colors.border,
  },
};

export default function App() {
  return (
    <SafeAreaProvider>
    <DemoLocationProvider>
    <NavigationContainer theme={navTheme}>
      <StatusBar style="light" />
      <Stack.Navigator
        initialRouteName="Home"
        screenOptions={{
          headerStyle: { backgroundColor: colors.surface },
          headerTintColor: colors.textPrimary,
          headerTitleStyle: { fontWeight: "800" },
        }}
      >
        <Stack.Screen name="Home" component={HomeScreen} options={{ title: "Fusion HQ" }} />
        <Stack.Screen name="Map" component={MapScreen} options={{ title: "Incident Map" }} />
        <Stack.Screen name="Camera" component={CameraScreen} options={{ title: "Capture" }} />
        <Stack.Screen name="IncidentDetail" component={IncidentDetailScreen} options={{ title: "Incident Intelligence" }} />
      </Stack.Navigator>
    </NavigationContainer>
    </DemoLocationProvider>
    </SafeAreaProvider>
  );
}
