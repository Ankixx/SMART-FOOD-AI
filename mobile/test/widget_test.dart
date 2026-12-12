import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:smartfood_ai/core/app_state.dart';
import 'package:smartfood_ai/core/copilot_controller.dart';
import 'package:smartfood_ai/core/l10n.dart';
import 'package:smartfood_ai/main.dart';
import 'package:smartfood_ai/screens/ai_assistant_screen.dart';
import 'package:smartfood_ai/screens/alternatives_screen.dart';
import 'package:smartfood_ai/screens/auth_screens.dart';
import 'package:smartfood_ai/screens/compare_alternatives_screens.dart'
    hide AlternativesScreen;
import 'package:smartfood_ai/screens/family_profiles_screen.dart';
import 'package:smartfood_ai/screens/health_profile_screen.dart';
import 'package:smartfood_ai/screens/home_dashboard_screen.dart';
import 'package:smartfood_ai/screens/library_hub_screen.dart';
import 'package:smartfood_ai/screens/main_shell.dart';
import 'package:smartfood_ai/screens/product_comparison_screen.dart';
import 'package:smartfood_ai/screens/product_result_screen.dart';
import 'package:smartfood_ai/screens/product_search_screen.dart';
import 'package:smartfood_ai/screens/scan_hub_screen.dart';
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

    await tester.ensureVisible(find.text('Create Account'));
    await tester.tap(find.text('Create Account'));
    await tester.pumpAndSettle();
    expect(find.byType(RegisterScreen), findsOneWidget);
  });

  testWidgets('AppL10n translates into English, Kannada, and Hindi', (tester) async {
    expect(const AppL10n('en').t('aiAssistant'), 'AI Food Assistant');
    expect(const AppL10n('kn').t('aiAssistant'), 'AI ಆಹಾರ ಸಹಾಯಕ');
    expect(const AppL10n('hi').t('aiAssistant'), 'AI फूड असिस्टेंट');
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
    expect(find.text('BUY — CONDITIONAL CHOICE'), findsOneWidget);
    expect(find.text('BUY WITH CAUTION'), findsOneWidget);
    expect(find.text('AVOID BUYING'), findsOneWidget);
    expect(find.text('VERIFY BEFORE BUYING'), findsOneWidget);
  });

  testWidgets('Milestone 5B Dashboard, HealthProfile, FamilyProfiles & Search render cleanly', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async => http.Response('{"products":[]}', 200));
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);
    final copilot = CopilotController(appState);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeDashboardScreen(appState: appState, copilot: copilot, onSwitchTab: (_) {}),
        ),
      ),
    );
    expect(find.text('Quick Actions'), findsOneWidget);
    expect(find.text('AI Assistant'), findsOneWidget);
    expect(find.text('Compare Products'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: HealthProfileScreen(appState: appState)));
    expect(find.text('Optional Health Profile'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, -600));
    await tester.pump();
    expect(find.text('Save Health Profile'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: FamilyProfilesScreen(appState: appState)));
    expect(find.text('Family Profiles'), findsOneWidget);

    await tester.pumpWidget(MaterialApp(home: ProductSearchScreen(appState: appState)));
    expect(find.text('Product Search'), findsOneWidget);
  });

  testWidgets('Milestone 5C ProductResultScreen displays nutrition, additives, ML & conflicts', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async => http.Response('{}', 200));
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);

    await tester.pumpWidget(
      MaterialApp(
        home: ProductResultScreen(
          appState: appState,
          product: const {
            'name': 'Choco Cream Biscuit',
            'brand': 'TestCo',
            'barcode': '8901063151536',
            'category': 'Biscuits',
            'quantity_text': '100 g',
            'ingredients_text': 'Wheat Flour, Sugar, Milk Solids, INS 322',
            'matched_ingredients': [
              {'canonical_name': 'Sugar', 'category': 'Sweetener', 'description': 'Refined sucrose.'}
            ],
            'additives_detected': [
              {'code': 'INS 322', 'name': 'Lecithins', 'functional_class': 'Emulsifier', 'purpose_explanation': 'Blends fat and water.'}
            ],
            'explicit_allergens': [
              {'name': 'Milk & Dairy'}
            ],
            'precautionary_allergens': [],
            'nutrition': {
              'basis_detected': 'per_100g',
              'completeness_ratio': 0.75,
              'nutrients': {
                'energy_kcal': {'value': 485.0, 'unit': 'kcal', 'status': 'verified'},
                'trans_fat_g': {'value': null, 'unit': 'g', 'status': 'unavailable'},
              },
            },
            'ml_predictions': {
              'nova': {'status': 'predicted', 'nova_class': 4, 'confidence': 0.91},
              'nutrition_grade': {'status': 'predicted', 'grade': 'E'},
            },
          },
          recommendation: const {
            'verdict': 'AVOID BUYING',
            'simple_explanation': 'Contains Milk & Dairy.',
            'main_reasons': ['Milk allergy match.'],
            'allergy_concerns': [{'reason': 'Contains Milk & Dairy.'}],
            'dietary_conflicts': [],
            'nutrition_concerns': [],
            'missing_information': ['Unavailable: trans_fat_g'],
            'verification_instructions': ['Check physical pack.'],
            'limitations': ['Prototype screening rules.'],
            'evidence_and_sources': {
              'sources': ['open_food_facts'],
              'nutrient_conflicts': [
                {'nutrient_key': 'total_sugars_g', 'source_a': 'barcode_db', 'value_a': 30, 'source_b': 'ocr', 'value_b': 15}
              ],
            },
          },
        ),
      ),
    );

    expect(find.text('Choco Cream Biscuit'), findsAtLeastNWidgets(1));
    expect(find.text('AVOID BUYING'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Unavailable'), 260);
    expect(find.text('Unavailable'), findsOneWidget);
    expect(find.text('Assistant'), findsOneWidget);
    expect(find.text('Compare'), findsOneWidget);
    expect(find.text('Alternatives'), findsOneWidget);
    await tester.ensureVisible(find.text('Compare'));
    await tester.tap(find.text('Compare'));
    await tester.pumpAndSettle();
    expect(find.byType(ProductComparisonScreen), findsOneWidget);
    expect(find.text('Add by product name'), findsOneWidget);
    expect(find.text('First Product Barcode'), findsNothing);
  });

  testWidgets('Milestone 5C AiAssistantScreen, ProductComparisonScreen & AlternativesScreen work with API', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async {
      const jsonHeaders = {'content-type': 'application/json; charset=utf-8'};
      if (request.url.path.endsWith('/recommendations/assistant')) {
        return http.Response.bytes(
          utf8.encode(
            jsonEncode({
              'answer': 'INS 330 (Citric Acid) is an acidity regulator.',
              'verdict': 'BUY — CONDITIONAL CHOICE',
              'citations': ['knowledge_base:INS 330'],
            }),
          ),
          200,
          headers: jsonHeaders,
        );
      }
      if (request.url.path.endsWith('/recommendations/compare')) {
        return http.Response.bytes(
          utf8.encode(
            jsonEncode({
              'ranking_status': 'ranked',
              'goal_fit_explanation': 'Oat Biscuit best fits reduce_sugar.',
              'refusal_reasons': [],
              'products': [
                {
                  'name': 'Oat Biscuit',
                  'personalized_verdict': 'BUY — CONDITIONAL CHOICE',
                  'nutrition_basis': 'per_100g',
                  'nova_class': 3,
                  'nutrition_grade': 'B',
                  'metrics': {'energy_kcal': 420, 'total_sugars_g': 8, 'protein_g': 9},
                  'additives_count': 1,
                  'explicit_allergens': ['Wheat & Gluten'],
                },
                {
                  'name': 'Cream Biscuit',
                  'personalized_verdict': 'BUY WITH CAUTION',
                  'nutrition_basis': 'per_100g',
                  'nova_class': 4,
                  'nutrition_grade': 'C',
                  'metrics': {
                    'total_sugars_g': 22,
                    'added_sugars_g': 20,
                    'saturated_fat_g': 5,
                    'sodium_mg': 360,
                    'fibre_g': 3,
                    'protein_g': 5,
                  },
                  'additives_count': 0,
                  'explicit_allergens': ['Wheat & Gluten'],
                }
              ],
            }),
          ),
          200,
          headers: jsonHeaders,
        );
      }
      if (request.url.path.endsWith('/recommendations/alternatives')) {
        return http.Response.bytes(
          utf8.encode(
            jsonEncode({
              'status': 'found',
              'note': 'Real category records.',
              'alternatives': [
                {
                  'name': 'Wholegrain Oat Cracker',
                  'brand': 'GoodBake',
                  'nutrition_grade': 'A',
                  'nova_class': 2,
                  'personalized_verdict': 'BUY — CONDITIONAL CHOICE',
                  'reasons': ['Lower sugars (2g vs 30g)'],
                }
              ],
            }),
          ),
          200,
          headers: jsonHeaders,
        );
      }
      return http.Response('{}', 200, headers: jsonHeaders);
    });
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);

    // 1. AI Assistant sends suggested question and displays grounded answer
    await tester.pumpWidget(MaterialApp(home: AiAssistantScreen(appState: appState)));
    await tester.tap(find.text('Should I buy this product?'));
    await tester.pumpAndSettle();
    expect(find.textContaining('acidity regulator'), findsOneWidget);

    // 2. Product Comparison renders ranked summary
    await tester.pumpWidget(
      MaterialApp(
        home: ProductComparisonScreen(
          appState: appState,
          initialProducts: const [
            {'name': 'Oat Biscuit'},
            {'name': 'Cream Biscuit'},
          ],
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Oat Biscuit best fits reduce_sugar.'), findsOneWidget);
    expect(
      find.text(
          'Bars compare recorded amounts for the same nutrient and unit only; they are not daily-value percentages.'),
      findsOneWidget,
    );
    expect(find.text('Export Comparison PDF'), findsOneWidget);

    // 3. Alternatives Screen renders real category alternative
    await tester.pumpWidget(
      MaterialApp(
        home: AlternativesScreen(
          appState: appState,
          targetProduct: const {'name': 'Cream Biscuit', 'category': 'Biscuits'},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Wholegrain Oat Cracker'), findsOneWidget);
  });

  testWidgets('dashboard, shell, and legacy comparison routes open the enhanced screen', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async => http.Response('{}', 200));
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);
    final copilot = CopilotController(appState);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeDashboardScreen(
            appState: appState,
            copilot: copilot,
            onSwitchTab: (_) {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Compare Products').hitTestable(),
      250,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Compare Products'));
    await tester.pumpAndSettle();
    expect(find.byType(ProductComparisonScreen), findsOneWidget);
    expect(find.text('Scan / Select Label'), findsOneWidget);

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(MaterialApp(home: MainShell(appState: appState)));
    await tester.pumpAndSettle();
    await tester.tap(find.byIcon(Icons.person_outline_rounded));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Compare Products').hitTestable(),
      250,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.text('Compare Products'));
    await tester.pumpAndSettle();
    expect(find.byType(ProductComparisonScreen), findsOneWidget);
    expect(find.text('Add by product name'), findsOneWidget);

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(
      MaterialApp(
        home: CompareProductsScreen(appState: appState),
      ),
    );
    expect(find.text('Add by product name'), findsOneWidget);
    expect(find.text('First Product Barcode'), findsNothing);
  });

  testWidgets('saved product comparison action opens enhanced comparison', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final fakeClient = MockClient((request) async {
      if (request.url.path.endsWith('/saved-products')) {
        return http.Response(
          jsonEncode({
            'items': [
              {
                'id': 'saved-1',
                'product_id': 'product-1',
                'product': {
                  'id': 'product-1',
                  'name': 'Oat Biscuit',
                  'barcode': '8901234567890',
                },
              }
            ],
          }),
          200,
        );
      }
      if (request.url.path.endsWith('/products/product-1')) {
        return http.Response(
          jsonEncode({
            'product': {
              'product_id': 'product-1',
              'name': 'Oat Biscuit',
              'barcode': '8901234567890',
            },
          }),
          200,
        );
      }
      return http.Response('{}', 200);
    });
    final appState = AppState(tokenStore: MemoryTokenStore(), httpClient: fakeClient);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: LibraryHubScreen(appState: appState),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Compare this product'));
    await tester.pumpAndSettle();

    expect(find.byType(ProductComparisonScreen), findsOneWidget);
    expect(find.text('Oat Biscuit'), findsOneWidget);
    expect(find.text('First Product Barcode'), findsNothing);
  });

  testWidgets('scanner mode labels remain single-line at narrow phone width', (tester) async {
    tester.view.physicalSize = const Size(320, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    SharedPreferences.setMockInitialValues({});
    final appState = AppState(
      tokenStore: MemoryTokenStore(),
      httpClient: MockClient((request) async => http.Response('{}', 200)),
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: ScanHubScreen(appState: appState)),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Barcode'), findsOneWidget);
    expect(find.text('Manual'), findsOneWidget);
    expect(find.text('Search'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
