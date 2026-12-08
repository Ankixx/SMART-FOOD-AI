import 'package:flutter/material.dart';

import 'core/app_state.dart';
import 'core/theme.dart';
import 'screens/auth_screens.dart';
import 'screens/main_shell.dart';
import 'screens/onboarding_screen.dart';
import 'screens/splash_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(SmartFoodApp(appState: AppState()));
}

class SmartFoodApp extends StatefulWidget {
  final AppState appState;
  const SmartFoodApp({super.key, required this.appState});

  @override
  State<SmartFoodApp> createState() => _SmartFoodAppState();
}

class _SmartFoodAppState extends State<SmartFoodApp> {
  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.appState,
      builder: (context, _) {
        Widget home;
        if (!widget.appState.initialized) {
          home = SplashScreen(appState: widget.appState);
        } else if (!widget.appState.hasSeenOnboarding) {
          home = OnboardingScreen(appState: widget.appState);
        } else if (!widget.appState.isAuthenticated) {
          home = LoginScreen(appState: widget.appState);
        } else {
          home = MainShell(appState: widget.appState);
        }

        return MaterialApp(
          title: 'SmartFood AI',
          debugShowCheckedModeBanner: false,
          theme: SmartFoodTheme.light(),
          darkTheme: SmartFoodTheme.dark(),
          themeMode: widget.appState.themeMode,
          home: home,
        );
      },
    );
  }
}
