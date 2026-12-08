import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:smartfood_ai/core/app_state.dart';
import 'package:smartfood_ai/core/l10n.dart';
import 'package:smartfood_ai/main.dart';
import 'package:smartfood_ai/screens/auth_screens.dart';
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
}
