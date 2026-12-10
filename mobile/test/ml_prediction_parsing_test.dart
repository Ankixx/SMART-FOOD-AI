import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfood_ai/models/food_models.dart';
import 'package:smartfood_ai/screens/analysis_result_screen.dart';

void main() {
  test('Parses insufficient_data nutrition grade without rendering Map', () {
    final summary = MlPredictionSummary.fromJson({
      'nova': {
        'status': 'low_confidence',
        'nova_class': null,
        'confidence': 0.34,
        'min_confidence': 0.50,
        'model_version': 'v1.0.0',
        'is_official_certification': false,
        'note': 'NOVA prediction abstained: ML confidence (34%) is below the 50% reliability threshold.',
      },
      'nutrition_grade': {
        'status': 'insufficient_data',
        'grade': null,
        'confidence': null,
        'model_version': null,
        'is_official_certification': false,
        'note': 'Only 2/9 nutrition features available (minimum 4 required).',
      },
    });

    expect(summary.nova.isReliable, isFalse);
    expect(summary.nova.novaClass, isNull);
    expect(summary.nova.displayValue, 'Unavailable');
    expect(summary.nova.displaySubtitle, contains('34%'));

    expect(summary.nutritionGradePred.isReliable, isFalse);
    expect(summary.nutritionGradePred.grade, isNull);
    expect(summary.nutritionGradePred.displayValue, 'Unavailable');
    expect(summary.nutritionGradePred.displayValue, isNot(contains('{')));
    expect(summary.nutritionGradePred.displaySubtitle, 'Only 2/9 nutrition features available (minimum 4 required).');
  });

  test('Separates raw OCR text from extracted ingredients when ingredients are missing', () {
    final viewData = FoodAnalysisViewData.fromLabelAnalysis(
      {
        'product_name': 'ice cream',
        'ocr_summary': {
          'selected_engine': 'RapidOCR PP-OCRv4',
          'mean_confidence': 0.92,
          'raw_text': 'MFD 12/2026 BEST BEFORE 6 MONTHS ENERGY 210 kcal',
        },
        'ingredients_extracted': <String>[],
        'additives_detected': <dynamic>[],
        'explicit_allergens': <dynamic>[],
        'precautionary_allergens': <dynamic>[],
        'nutrition': {'basis_detected': 'per_100g', 'nutrients': <String, dynamic>{}},
        'ml_predictions': {
          'nova': {'status': 'insufficient_data', 'nova_class': null},
          'nutrition_grade': {
            'status': 'insufficient_data',
            'grade': null,
            'note': 'Only 2/9 nutrition features available (minimum 4 required).',
          },
        },
      },
      recommendation: const RecommendationResult(
        verdict: 'VERIFY BEFORE BUYING',
        explanation: 'Ingredients and full nutrition facts are missing.',
        mainConcerns: ['Missing ingredients list'],
        personalizedReasons: [],
        missingInformation: ['Ingredients list', 'Nutrition panel'],
        suggestedNextAction: 'Check the physical package before buying.',
        alternatives: [],
      ),
    );

    expect(viewData.ingredientsText, isNull);
    expect(viewData.rawOcrText, 'MFD 12/2026 BEST BEFORE 6 MONTHS ENERGY 210 kcal');
    expect(viewData.mlPredictions.nova.displayValue, 'Unavailable');
    expect(viewData.mlPredictions.nutritionGradePred.displayValue, 'Unavailable');
  });

  testWidgets('AnalysisResultScreen renders honest unavailable states and VERIFY BEFORE BUYING', (tester) async {
    final viewData = FoodAnalysisViewData.fromLabelAnalysis(
      {
        'product_name': 'ice cream',
        'ocr_summary': {
          'selected_engine': 'RapidOCR PP-OCRv4',
          'mean_confidence': 0.92,
          'raw_text': 'ICE CREAM NET WT 500ML',
        },
        'ingredients_extracted': <String>[],
        'additives_detected': <dynamic>[],
        'explicit_allergens': <dynamic>[],
        'precautionary_allergens': <dynamic>[],
        'nutrition': {'basis_detected': 'per_100g', 'nutrients': <String, dynamic>{}},
        'ml_predictions': {
          'nova': {
            'status': 'low_confidence',
            'nova_class': null,
            'confidence': 0.34,
            'min_confidence': 0.50,
          },
          'nutrition_grade': {
            'status': 'insufficient_data',
            'grade': null,
            'note': 'Only 2/9 nutrition features available (minimum 4 required).',
          },
        },
      },
      recommendation: const RecommendationResult(
        verdict: 'VERIFY BEFORE BUYING',
        explanation: 'Insufficient label data.',
        mainConcerns: [],
        personalizedReasons: [],
        missingInformation: ['Ingredients list'],
        suggestedNextAction: 'Verify package.',
        alternatives: [],
      ),
    );

    await tester.pumpWidget(MaterialApp(home: AnalysisResultScreen(data: viewData)));
    expect(find.text('VERIFY BEFORE BUYING'), findsOneWidget);
    expect(find.textContaining('OCR confidence'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Nutrition Grade'), 200);
    expect(find.text('Unavailable'), findsNWidgets(2));
    await tester.scrollUntilVisible(find.text('Raw OCR Text (Unparsed Label Text)'), 200);
    expect(find.text('Raw OCR Text (Unparsed Label Text)'), findsOneWidget);
    final missing = find.textContaining('allergen screening could not be completed');
    await tester.scrollUntilVisible(missing, 200);
    expect(missing, findsOneWidget);
  });
}
