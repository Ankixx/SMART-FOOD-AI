import 'package:flutter/material.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';

class ProductResultScreen extends StatelessWidget {
  final AppState appState;
  final Map<String, dynamic> product;
  final Map<String, dynamic> recommendation;
  final String? originalOcrText;

  const ProductResultScreen({
    super.key,
    required this.appState,
    required this.product,
    required this.recommendation,
    this.originalOcrText,
  });

  @override
  Widget build(BuildContext context) {
    final verdict = (recommendation['verdict'] as String?) ?? 'VERIFY BEFORE BUYING';
    final reasons = List<String>.from(recommendation['main_reasons'] ?? const []);
    final missing = List<String>.from(recommendation['missing_information'] ?? const []);
    final verifySteps = List<String>.from(recommendation['verification_instructions'] ?? const []);
    final limitations = List<String>.from(recommendation['limitations'] ?? const []);

    final nutrition = (product['nutrition'] as Map<String, dynamic>?) ?? const {};
    final nutrients = (nutrition['nutrients'] as Map<String, dynamic>?) ?? const {};
    final additives = List<Map<String, dynamic>>.from(product['additives_detected'] ?? const []);
    final explicitAll = List<Map<String, dynamic>>.from(product['explicit_allergens'] ?? const []);
    final precAll = List<Map<String, dynamic>>.from(product['precautionary_allergens'] ?? const []);

    final ml = (product['ml_predictions'] as Map<String, dynamic>?) ?? const {};
    final nova = (ml['nova'] as Map<String, dynamic>?) ?? const {};
    final grade = (ml['nutrition_grade'] as Map<String, dynamic>?) ?? const {};

    return Scaffold(
      appBar: AppBar(title: Text((product['name'] as String?) ?? (product['product_name'] as String?) ?? 'Food Analysis')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                VerdictBadge(verdict: verdict),
                const SizedBox(height: 10),
                Text((recommendation['simple_explanation'] as String?) ?? ''),
                const SizedBox(height: 8),
                Text(
                  'Profile: ${(recommendation['profile_summary']?['profile_label'] as String?) ?? appState.activeProfileLabel}',
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          if (reasons.isNotEmpty)
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Key Reasons', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                  const SizedBox(height: 6),
                  ...reasons.map((r) => Padding(
                        padding: const EdgeInsets.only(bottom: 4),
                        child: Text('• $r'),
                      )),
                ],
              ),
            ),
          const SizedBox(height: 12),

          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Nutrition (${nutrition['basis_detected'] ?? 'per_100g'})',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
                const SizedBox(height: 8),
                ...nutrients.entries.map((e) {
                  final m = e.value as Map<String, dynamic>;
                  final val = m['value'];
                  final display = val == null ? 'Unavailable' : '$val ${m['unit']} (${m['status']})';
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 3),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(e.key.replaceAll('_', ' ')),
                        Text(display, style: const TextStyle(fontWeight: FontWeight.w600)),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
          const SizedBox(height: 12),

          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Allergens & Additives', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Text('Explicit Allergens: ${explicitAll.isEmpty ? 'None detected' : explicitAll.map((a) => a['name']).join(', ')}'),
                Text('May Contain (Precautionary): ${precAll.isEmpty ? 'None detected' : precAll.map((a) => a['name']).join(', ')}'),
                const SizedBox(height: 8),
                if (additives.isEmpty)
                  const Text('Additives Detected: None')
                else
                  ...additives.map((a) => Padding(
                        padding: const EdgeInsets.only(bottom: 4),
                        child: Text('• ${a['code']} (${a['name']}) — ${a['functional_class']}: ${a['purpose_explanation']}'),
                      )),
              ],
            ),
          ),
          const SizedBox(height: 12),

          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('AI/ML Prototype Estimates', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Text('NOVA Class: ${nova['nova_class'] ?? 'Unavailable'}'),
                Text('Estimated Nutrition Grade: ${grade['grade'] ?? 'Unavailable'}'),
                const SizedBox(height: 6),
                ...missing.map((m) => Text('Missing: $m', style: const TextStyle(color: Color(0xFFD97706), fontSize: 12))),
                ...verifySteps.map((v) => Text('Verify: $v', style: const TextStyle(fontSize: 12))),
                const SizedBox(height: 4),
                ...limitations.map((l) => Text('Note: $l', style: const TextStyle(fontSize: 11))),
                if (originalOcrText != null && originalOcrText!.isNotEmpty) ...[
                  const Divider(),
                  Text('Preserved Raw OCR Text:\n$originalOcrText', style: const TextStyle(fontSize: 11)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
