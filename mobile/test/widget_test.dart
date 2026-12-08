import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:smartfood_ai/core/app_state.dart';
import 'package:smartfood_ai/core/l10n.dart';
import 'package:smartfood_ai/main.dart';
import 'package:smartfood_ai/screens/auth_screens.dart';
import 'package:smartfood_ai/screens/family_profiles_screen.dart';
import 'package:smartfood_ai/screens/health_profile_screen.dart';
import 'package:smartfood_ai/screens/home_dashboard_screen.dart';
import 'package:smartfood_ai/screens/product_result_screen.dart';
import 'package:smartfood_ai/screens/product_search_screen.dart';
import 'package:smartfood_ai/widgets/common_widgets.dart';

void main() {
  testWidgets('SmartFoodApp renders onboarding, transitions to LoginScreen, and navigates to RegisterScreen', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async => http.Response('{}', 200));
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);

    await tester.pumpWidget(SmartFoodApp(appState: appState));
    await tester.pumpAndSettle();

    expect(find.text('Scan Barcodes & Food Labels'), findsOneWidget);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();

    expect(find.byType(LoginScreen), findsOneWidget);
    expect(find.text('SmartFood AI'), findsOneWidget);

    await tester.tap(find.text('Create Account'));
    await tester.pumpAndSettle();
    expect(find.byType(RegisterScreen), findsOneWidget);
  });

  testWidgets('AppL10n translates into English, Kannada, and Hindi', (tester) async {
    expect(const AppL10n('en').t('login'), 'Sign In');
    expect(const AppL10n('kn').t('login'), 'ಲಾಗಿನ್ ಆಗಿ');
    expect(const AppL10n('hi').t('login'), 'लॉग इन करें');
  });

  testWidgets('VerdictBadge renders all four verdict texts with icons', (tester) async {
    const verdicts = [
      'BUY — CONDITIONAL CHOICE',
      'BUY WITH CAUTION',
      'AVOID BUYING',
      'VERIFY BEFORE BUYING',
    ];
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Column(
            children: verdicts.map((v) => VerdictBadge(verdict: v)).toList(),
          ),
        ),
      ),
    );
    for (final v in verdicts) {
      expect(find.text(v), findsOneWidget);
    }
  });

  testWidgets('Milestone 5B Dashboard, HealthProfile, FamilyProfiles, Search & Result render cleanly', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async => http.Response('{"products":[]}', 200));
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeDashboardScreen(appState: appState, onNavigateTab: (_) {}),
        ),
      ),
    );
    expect(find.text('Quick Actions'), findsOneWidget);
    expect(find.text('Barcode Scan'), findsOneWidget);
    expect(find.text('Product Search'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: HealthProfileScreen(appState: appState)));
    expect(find.text('Optional Health Profile'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, -600));
    await tester.pump();
    expect(find.text('Save Health Profile'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: FamilyProfilesScreen(appState: appState)));
    expect(find.text('Family Profiles'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: ProductSearchScreen(appState: appState)));
    expect(find.text('Product Search'), findsOneWidget);

    await tester.pumpWidget(
      MaterialApp(
        home: ProductResultScreen(
          appState: appState,
          product: const {
            'name': 'Test Oats',
            'nutrition': {
              'basis_detected': 'per_100g',
              'nutrients': {
                'energy_kcal': {'value': 375.0, 'unit': 'kcal', 'status': 'verified'},
                'trans_fat_g': {'value': null, 'unit': 'g', 'status': 'unavailable'},
              },
            },
          },
          recommendation: const {
            'verdict': 'BUY — CONDITIONAL CHOICE',
            'simple_explanation': 'Clean oats.',
            'main_reasons': ['No concerns found.'],
            'missing_information': [],
            'verification_instructions': ['Check pack.'],
            'limitations': ['Prototype screening rules.'],
          },
        ),
      ),
    );
    expect(find.text('Test Oats'), findsOneWidget);
    expect(find.text('Unavailable'), findsOneWidget);
    expect(find.text('BUY — CONDITIONAL CHOICE'), findsOneWidget);
  });
}
