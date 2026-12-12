import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';
import 'ai_assistant_screen.dart';
import 'alternatives_screen.dart';
import 'product_comparison_screen.dart';
import '../widgets/family_suitability_card.dart';
import '../widgets/nutrient_bars.dart';

class ProductResultScreen extends StatefulWidget {
  final AppState appState;
  final Map<String, dynamic> product;
  final Map<String, dynamic> recommendation;
  final String? originalOcrText;
  final Map<String, dynamic>? fusionMeta;

  const ProductResultScreen({
    super.key,
    required this.appState,
    required this.product,
    required this.recommendation,
    this.originalOcrText,
    this.fusionMeta,
  });

  @override
  State<ProductResultScreen> createState() => _ProductResultScreenState();
}

class _ProductResultScreenState extends State<ProductResultScreen> {
  late Map<String, dynamic> _rec;
  bool _recalculating = false;
  String? _recalcError;

  @override
  void initState() {
    super.initState();
    _rec = widget.recommendation;
  }

  Future<void> _switchProfileAndRecalculate(String? familyId) async {
    widget.appState.selectActiveFamilyProfile(familyId);
    setState(() {
      _recalculating = true;
      _recalcError = null;
    });
    try {
      final updated = await widget.appState.api.postJson(
        '/recommendations/evaluate?lang=${widget.appState.languageCode}',
        {
          'product_payload': widget.product,
          if (widget.appState.activeScreeningProfileMap != null)
            'profile': widget.appState.activeScreeningProfileMap,
          'include_alternatives': true,
        },
      );
      if (mounted) setState(() => _rec = updated);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() => _recalcError = e.message);
      }
    } catch (_) {
      if (mounted) {
        setState(() => _recalcError = 'Failed to recalculate recommendation.');
      }
    } finally {
      if (mounted) {
        setState(() => _recalculating = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final prod = widget.product;
    final prodName = (prod['name'] as String?) ??
        (prod['product_name'] as String?) ??
        'Food Analysis';
    final imageUrl =
        (prod['images'] as Map<String, dynamic>?)?['front'] as String?;

    final verdict = (_rec['verdict'] as String?) ?? 'VERIFY BEFORE BUYING';
    final loc = _rec['localization'] as Map<String, dynamic>?;
    final displayExplanation = (loc != null && loc['is_translated'] == true)
        ? (loc['localized_explanation'] as String? ??
            _rec['simple_explanation'] as String? ??
            '')
        : (_rec['simple_explanation'] as String? ?? '');

    final reasons = List<String>.from(_rec['main_reasons'] ?? const []);
    final allergyConcerns =
        List<Map<String, dynamic>>.from(_rec['allergy_concerns'] ?? const []);
    final dietConflicts =
        List<Map<String, dynamic>>.from(_rec['dietary_conflicts'] ?? const []);
    final nutrConcerns =
        List<Map<String, dynamic>>.from(_rec['nutrition_concerns'] ?? const []);
    final missing = List<String>.from(_rec['missing_information'] ?? const []);
    final verifySteps =
        List<String>.from(_rec['verification_instructions'] ?? const []);
    final limitations = List<String>.from(_rec['limitations'] ?? const []);

    final nutrition = (prod['nutrition'] as Map<String, dynamic>?) ?? const {};
    final nutrients =
        (nutrition['nutrients'] as Map<String, dynamic>?) ?? const {};
    final completeness =
        ((nutrition['completeness_ratio'] as num?)?.toDouble() ?? 0.0)
            .clamp(0.0, 1.0);
    final basis = (nutrition['basis_detected'] as String?) ?? 'per_100g';

    final matchedIngredients = List<Map<String, dynamic>>.from(
        prod['matched_ingredients'] ?? const []);
    final additives =
        List<Map<String, dynamic>>.from(prod['additives_detected'] ?? const []);
    final explicitAll =
        List<Map<String, dynamic>>.from(prod['explicit_allergens'] ?? const []);
    final precAll = List<Map<String, dynamic>>.from(
        prod['precautionary_allergens'] ?? const []);

    final ml = (prod['ml_predictions'] as Map<String, dynamic>?) ?? const {};
    final nova = (ml['nova'] as Map<String, dynamic>?) ?? const {};
    final grade = (ml['nutrition_grade'] as Map<String, dynamic>?) ?? const {};

    final evidence =
        (_rec['evidence_and_sources'] as Map<String, dynamic>?) ?? const {};
    final sources = List<String>.from(evidence['sources'] ?? const []);
    final conflicts = List<Map<String, dynamic>>.from(
      widget.fusionMeta?['nutrient_conflicts'] ??
          evidence['nutrient_conflicts'] ??
          const [],
    );

    return Scaffold(
      appBar: AppBar(title: Text(prodName)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 1. Product Header Card
          SmartFoodCard(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (imageUrl != null && imageUrl.isNotEmpty)
                  ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: Image.network(
                      imageUrl,
                      width: 68,
                      height: 68,
                      fit: BoxFit.cover,
                      errorBuilder: (_, __, ___) =>
                          const Icon(Icons.fastfood_outlined, size: 48),
                    ),
                  )
                else
                  const Icon(Icons.fastfood_outlined, size: 48),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(prodName,
                          style: const TextStyle(
                              fontWeight: FontWeight.bold, fontSize: 16)),
                      Text('Brand: ${prod['brand'] ?? l10n.t('unavailable')}'),
                      Text(
                          'Barcode: ${prod['barcode'] ?? l10n.t('unavailable')}'),
                      Text(
                          'Category: ${prod['category'] ?? l10n.t('unavailable')}'),
                      Text(
                          'Qty: ${prod['quantity_text'] ?? l10n.t('unavailable')} • Serving: ${prod['serving_size_g'] != null ? '${prod['serving_size_g']} g' : l10n.t('unavailable')}'),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // 2. Profile Switcher & Personalized Purchase Recommendation
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Text(
                        'Profile: ${widget.appState.activeProfileLabel}',
                        style: const TextStyle(
                            fontWeight: FontWeight.bold, fontSize: 13),
                      ),
                    ),
                    PopupMenuButton<String?>(
                      onSelected:
                          _recalculating ? null : _switchProfileAndRecalculate,
                      itemBuilder: (ctx) => [
                        const PopupMenuItem<String?>(
                            value: null,
                            child: Text('Personal / General Profile')),
                        ...widget.appState.familyProfiles.map(
                          (fp) => PopupMenuItem<String?>(
                            value: fp.id,
                            child: Text(
                                '${fp.memberName} (${fp.relationshipLabel})'),
                          ),
                        ),
                      ],
                      child: const Chip(
                        label: Text('Switch Profile'),
                        avatar: Icon(Icons.swap_horiz, size: 16),
                      ),
                    ),
                  ],
                ),
                if (_recalculating) const LinearProgressIndicator(),
                if (_recalcError != null)
                  Text(_recalcError!,
                      style: const TextStyle(
                          color: Color(0xFFDC2626), fontSize: 12)),
                const SizedBox(height: 8),
                VerdictBadge(verdict: verdict),
                if (loc != null && loc['is_translated'] == true) ...[
                  const SizedBox(height: 4),
                  Text(
                    '${loc['localized_verdict']} — ${l10n.t('translatedNotice')}',
                    style: const TextStyle(
                        fontSize: 12, fontWeight: FontWeight.w600),
                  ),
                ],
                const SizedBox(height: 8),
                Text(displayExplanation),
                if (allergyConcerns.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  ...allergyConcerns.map((a) => Text(
                      'Allergy Alert: ${a['reason']}',
                      style: const TextStyle(
                          color: Color(0xFFDC2626),
                          fontWeight: FontWeight.w600))),
                ],
                if (dietConflicts.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  ...dietConflicts.map((d) => Text(
                      'Dietary Conflict (${d['preference']}): ${(d['reasons'] as List).join(', ')}',
                      style: const TextStyle(color: Color(0xFFDC2626)))),
                ],
                if (nutrConcerns.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  ...nutrConcerns.map((n) => Text('• ${n['reason']}')),
                ],
                if (reasons.isNotEmpty &&
                    nutrConcerns.isEmpty &&
                    allergyConcerns.isEmpty) ...[
                  const SizedBox(height: 6),
                  ...reasons.map((r) => Text('• $r')),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),

          if (widget.appState.isAuthenticated) ...[
            FamilySuitabilityCard(
                appState: widget.appState, productPayload: prod),
            const SizedBox(height: 12),
          ],

          // 3. Action Shortcuts (AI Assistant, Compare, Alternatives)
          Row(
            children: [
              Expanded(
                child: FilledButton.tonalIcon(
                  icon: const Icon(Icons.smart_toy_outlined, size: 18),
                  label:
                      const Text('Assistant', overflow: TextOverflow.ellipsis),
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(
                      builder: (_) => AiAssistantScreen(
                          appState: widget.appState, product: prod),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: FilledButton.tonalIcon(
                  icon: const Icon(Icons.compare_arrows, size: 18),
                  label: const Text('Compare', overflow: TextOverflow.ellipsis),
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(
                      builder: (_) => ProductComparisonScreen(
                        appState: widget.appState,
                        initialProducts: [prod],
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: FilledButton.tonalIcon(
                  icon: const Icon(Icons.eco_outlined, size: 18),
                  label: const Text('Alternatives',
                      overflow: TextOverflow.ellipsis),
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(
                      builder: (_) => AlternativesScreen(
                          appState: widget.appState, targetProduct: prod),
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),

          // 4. Nutrition Facts Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${l10n.t('nutritionFacts')} ($basis)',
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Data Completeness',
                        style: TextStyle(fontSize: 12)),
                    Text('${(completeness * 100).round()}%',
                        style: const TextStyle(
                            fontSize: 12, fontWeight: FontWeight.bold)),
                  ],
                ),
                const SizedBox(height: 4),
                LinearProgressIndicator(value: completeness),
                const SizedBox(height: 10),
                for (final key in const [
                  'energy_kcal',
                  'carbs_g',
                  'total_sugars_g',
                  'added_sugars_g',
                  'total_fat_g',
                  'saturated_fat_g',
                  'trans_fat_g',
                  'protein_g',
                  'fibre_g',
                  'sodium_mg',
                  'salt_g',
                ])
                  if ((nutrients[key] as Map<String, dynamic>?)?['value']
                      is num)
                    Builder(builder: (_) {
                      final entry = nutrients[key] as Map<String, dynamic>;
                      final value = (entry['value'] as num).toDouble();
                      final unit = (entry['unit'] as String?) ?? '';
                      final scale = key == 'energy_kcal'
                          ? 1000.0
                          : key == 'sodium_mg'
                              ? 2000.0
                              : 100.0;
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 7),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${key.replaceAll('_', ' ')}: ${value.toStringAsFixed(value % 1 == 0 ? 0 : 1)} $unit',
                              style: const TextStyle(fontSize: 12),
                            ),
                            const SizedBox(height: 3),
                            LinearProgressIndicator(
                              value: (value / scale).clamp(0.0, 1.0),
                              color: key.contains('sugar') ||
                                      key.contains('fat') ||
                                      key == 'sodium_mg'
                                  ? const Color(0xFFD97706)
                                  : const Color(0xFF047857),
                              backgroundColor: const Color(0xFFE2E8F0),
                              semanticsLabel:
                                  '${key.replaceAll('_', ' ')} recorded value',
                            ),
                          ],
                        ),
                      );
                    }),
                NutrientBars(nutrients: nutrients),
                if (nutrients.values
                    .any((value) => value is Map && value['value'] is num))
                  const SizedBox(height: 10),
                ...nutrients.entries.map((e) {
                  final m = e.value as Map<String, dynamic>;
                  final val = m['value'];
                  final display = val == null
                      ? l10n.t('unavailable')
                      : '$val ${m['unit']} (${m['status']})';
                  return Padding(
                    padding: const EdgeInsets.symmetric(vertical: 3),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(e.key.replaceAll('_', ' ')),
                        Text(display,
                            style:
                                const TextStyle(fontWeight: FontWeight.w600)),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // 5. Ingredients, Additives & Allergens (Expandable)
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.t('ingredientsAndAdditives'),
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Text(
                    'Original Ingredients: ${prod['ingredients_text'] ?? l10n.t('unavailable')}'),
                const SizedBox(height: 8),
                Text(
                    'Explicit Allergens: ${explicitAll.isEmpty ? 'None declared on available label' : explicitAll.map((a) => a['name']).join(', ')}'),
                Text(
                    'May Contain (Precautionary): ${precAll.isEmpty ? 'None declared' : precAll.map((a) => a['name']).join(', ')}'),
                if (matchedIngredients.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  ...matchedIngredients.map((ing) => ExpansionTile(
                        tilePadding: EdgeInsets.zero,
                        title: Text(
                            (ing['canonical_name'] as String?) ?? 'Ingredient',
                            style: const TextStyle(
                                fontSize: 14, fontWeight: FontWeight.w600)),
                        subtitle: Text(
                            (ing['category'] as String?) ?? 'Ingredient',
                            style: const TextStyle(fontSize: 12)),
                        children: [
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Text((ing['description'] as String?) ??
                                'No description available.'),
                          ),
                        ],
                      )),
                ],
                if (additives.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  const Text('Food Additives (INS / E-Numbers)',
                      style: TextStyle(fontWeight: FontWeight.w600)),
                  ...additives.map((a) => ExpansionTile(
                        tilePadding: EdgeInsets.zero,
                        title: Text('${a['code']} — ${a['name']}',
                            style: const TextStyle(
                                fontSize: 14, fontWeight: FontWeight.w600)),
                        subtitle: Text((a['functional_class'] as String?) ?? '',
                            style: const TextStyle(fontSize: 12)),
                        children: [
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Text(
                                (a['purpose_explanation'] as String?) ?? ''),
                          ),
                        ],
                      )),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),

          // 6. AI/ML Estimates & Data Reliability
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.t('mlEstimates'),
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Text(
                    'NOVA Processing Estimate: ${nova['nova_class'] ?? l10n.t('unavailable')} ${nova['confidence'] != null ? '(model confidence ${(nova['confidence'] as num).toStringAsFixed(2)})' : ''}'),
                if (nova['nova_class'] is num) ...[
                  const SizedBox(height: 6),
                  _NOVAIndicator(value: (nova['nova_class'] as num).toInt()),
                ],
                Text(
                    'Nutritional Quality Estimate: ${grade['grade'] ?? l10n.t('unavailable')} (prototype Random Forest — not an official Nutri-Score certification)'),
                if (grade['grade'] is String) ...[
                  const SizedBox(height: 6),
                  _GradeIndicator(value: grade['grade'] as String),
                ],
                const Divider(height: 20),
                Text(l10n.t('dataReliability'),
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 15)),
                const SizedBox(height: 6),
                Text('Sources: ${sources.join(', ')}'),
                if (conflicts.isNotEmpty)
                  ...conflicts.map((c) => Text(
                      'Conflict (${c['nutrient_key']}): ${c['source_a']}=${c['value_a']} vs ${c['source_b']}=${c['value_b']}',
                      style: const TextStyle(
                          color: Color(0xFFDC2626), fontSize: 12))),
                ...missing.map((m) => Text('Missing: $m',
                    style: const TextStyle(
                        color: Color(0xFFD97706), fontSize: 12))),
                ...verifySteps.map((v) =>
                    Text('Verify: $v', style: const TextStyle(fontSize: 12))),
                const SizedBox(height: 4),
                ...limitations.map((l) => Text('Limitation: $l',
                    style: const TextStyle(fontSize: 11))),
                if (widget.originalOcrText != null &&
                    widget.originalOcrText!.isNotEmpty) ...[
                  const Divider(),
                  Text('Preserved Raw OCR Text:\n${widget.originalOcrText}',
                      style: const TextStyle(fontSize: 11)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _NOVAIndicator extends StatelessWidget {
  final int value;

  const _NOVAIndicator({required this.value});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      label: 'Estimated NOVA processing group $value of 4',
      child: Row(
        children: [
          for (var group = 1; group <= 4; group++)
            Expanded(
              child: Container(
                height: 8,
                margin: EdgeInsets.only(right: group == 4 ? 0 : 4),
                decoration: BoxDecoration(
                  color: group <= value
                      ? (group >= 4
                          ? theme.colorScheme.error
                          : theme.colorScheme.primary)
                      : theme.colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(4),
                ),
              ),
            ),
          const SizedBox(width: 8),
          Text('NOVA $value'),
        ],
      ),
    );
  }
}

class _GradeIndicator extends StatelessWidget {
  final String value;

  const _GradeIndicator({required this.value});

  @override
  Widget build(BuildContext context) {
    final grade = value.toUpperCase();
    const grades = ['A', 'B', 'C', 'D', 'E'];
    const gradeColors = [
      Color(0xFF16834A),
      Color(0xFF74A943),
      Color(0xFFE0B52A),
      Color(0xFFE88635),
      Color(0xFFCE4545),
    ];
    final selected = grades.indexOf(grade);
    return Semantics(
      label:
          'Estimated nutritional grade $grade, not an official certification',
      child: Row(
        children: [
          for (var index = 0; index < grades.length; index++)
            Expanded(
              child: Container(
                height: 26,
                margin:
                    EdgeInsets.only(right: index == grades.length - 1 ? 0 : 4),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: index == selected
                      ? gradeColors[index]
                      : gradeColors[index].withValues(alpha: 0.18),
                  borderRadius: BorderRadius.circular(5),
                ),
                child: Text(
                  grades[index],
                  style: TextStyle(
                    color:
                        index == selected ? Colors.white : gradeColors[index],
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
