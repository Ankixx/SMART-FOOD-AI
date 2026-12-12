import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/copilot_controller.dart';
import '../models/food_models.dart';
import '../services/customer_service.dart';
import '../services/food_service.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_overlay.dart';
import '../widgets/family_suitability_card.dart';
import '../widgets/nutrient_bars.dart';
import 'compare_alternatives_screens.dart';
import 'complaint_form_screen.dart';
import 'product_comparison_screen.dart';

class AnalysisResultScreen extends StatelessWidget {
  final FoodAnalysisViewData data;
  final AppState? appState;
  final CopilotController? copilot;

  const AnalysisResultScreen(
      {super.key, required this.data, this.appState, this.copilot});

  Color _statusColor(String status, ColorScheme scheme) {
    switch (status.toLowerCase()) {
      case 'verified':
      case 'confirmed':
        return Colors.green.shade700;
      case 'provisional_ocr':
      case 'provisional':
      case 'calculated':
        return Colors.orange.shade800;
      default:
        return scheme.outline;
    }
  }

  String _formatStatus(String status) {
    switch (status.toLowerCase()) {
      case 'verified':
      case 'confirmed':
        return 'Confirmed';
      case 'provisional_ocr':
        return 'Provisional (OCR)';
      case 'provisional':
        return 'Provisional';
      case 'calculated':
        return 'Calculated';
      default:
        return 'Unavailable';
    }
  }

  String _formatNutrientName(String key) {
    const labels = {
      'energy_kcal': 'Energy',
      'protein_g': 'Protein',
      'carbs_g': 'Carbohydrates',
      'total_sugars_g': 'Total Sugars',
      'added_sugars_g': 'Added Sugars',
      'total_fat_g': 'Total Fat',
      'saturated_fat_g': 'Saturated Fat',
      'trans_fat_g': 'Trans Fat',
      'fibre_g': 'Dietary Fibre',
      'cholesterol_mg': 'Cholesterol',
      'sodium_mg': 'Sodium',
      'salt_g': 'Salt',
    };
    return labels[key] ?? key.replaceAll('_', ' ');
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final rec = data.recommendation;
    final ml = data.mlPredictions;
    final isExpired = data.labelMetadata?.isExpired == true;
    final isExpiryAmbiguous = data.labelMetadata?.expiryDateAmbiguous == true;
    final isExpiryMissing = !isExpired &&
        !isExpiryAmbiguous &&
        data.labelMetadata?.expiryDate == null;
    final validNutrients =
        data.nutrients.where((n) => n.value != null).toList();

    final scaffold = Scaffold(
      appBar: AppBar(title: const Text('Food Analysis Result')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (isExpired) ...[
            Card(
              color: Colors.red.shade50,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Row(
                  children: [
                    Icon(Icons.warning_amber_rounded,
                        color: Colors.red.shade800, size: 28),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'EXPIRED PRODUCT: Expiry date (${data.labelMetadata?.expiryDate ?? "unknown"}) has passed. Do not purchase or consume.',
                        style: TextStyle(
                            color: Colors.red.shade900,
                            fontWeight: FontWeight.bold),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ] else if (isExpiryAmbiguous || isExpiryMissing) ...[
            Card(
              color: Colors.amber.shade50,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Row(
                  children: [
                    Icon(Icons.help_outline,
                        color: Colors.amber.shade900, size: 24),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        isExpiryAmbiguous
                            ? 'Verify Expiry Date: Printed date ("${data.labelMetadata?.expiryRaw ?? ""}") could not be read unambiguously. Check the package before buying.'
                            : 'Verify Expiry Date: Expiry date could not be detected from this scan. Check the printed expiry date on the package or enter it via Correct OCR Text.',
                        style: TextStyle(
                            color: Colors.amber.shade900,
                            fontWeight: FontWeight.w600),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],

          // Header Card: Product name, brand, data status
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  data.productName,
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(fontWeight: FontWeight.bold),
                ),
                if (data.brand != null && data.brand!.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(data.brand!,
                      style: Theme.of(context).textTheme.bodyMedium),
                ],
                if (data.barcode != null && data.barcode!.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text('Barcode: ${data.barcode}',
                      style: Theme.of(context).textTheme.bodySmall),
                ],
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    Chip(
                      avatar: Icon(Icons.verified_outlined,
                          size: 16,
                          color: _statusColor(data.dataStatusLabel, scheme)),
                      label: Text(
                          'Source: ${_formatStatus(data.dataStatusLabel)}'),
                    ),
                    if (data.ocrEngineUsed != null)
                      Chip(
                        avatar: const Icon(Icons.document_scanner_outlined,
                            size: 16),
                        label: Text(
                          data.ocrConfidence != null
                              ? 'OCR: ${data.ocrEngineUsed} (${(data.ocrConfidence! * 100).toStringAsFixed(0)}% OCR confidence)'
                              : 'OCR: ${data.ocrEngineUsed}',
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Personalized Purchase Recommendation
          if (rec != null) ...[
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.health_and_safety_outlined, size: 20),
                      const SizedBox(width: 8),
                      Text(
                        'Personalized Recommendation',
                        style: Theme.of(context)
                            .textTheme
                            .titleMedium
                            ?.copyWith(fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  VerdictBadge(
                      verdict: isExpired ? 'AVOID BUYING' : rec.verdict),
                  if (rec.explanation.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text(rec.explanation),
                  ],
                  if (rec.personalizedReasons.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    const Text('Reasons for You:',
                        style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    ...rec.personalizedReasons.map((r) => _BulletText(r)),
                  ],
                  if (rec.mainConcerns.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    const Text('Key Concerns:',
                        style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    ...rec.mainConcerns.map((c) => _BulletText(c)),
                  ],
                  if (rec.missingInformation.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    const Text('Missing Information:',
                        style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    ...rec.missingInformation.map((m) => _BulletText(m)),
                  ],
                  if (rec.suggestedNextAction.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text(
                      'Next Action: ${rec.suggestedNextAction}',
                      style: TextStyle(
                          color: scheme.primary, fontWeight: FontWeight.w600),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],
          if (appState?.isAuthenticated == true &&
              data.rawPayload.isNotEmpty) ...[
            FamilySuitabilityCard(
                appState: appState!, productPayload: data.rawPayload),
            const SizedBox(height: 12),
          ],

          // ML Predictions Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.psychology_outlined, size: 20),
                    const SizedBox(width: 8),
                    Text(
                      'ML Predictions',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.bold),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                IntrinsicHeight(
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(
                        child: _MetricTile(
                          label: 'NOVA Group',
                          value: ml.nova.displayValue,
                          subtitle: ml.nova.displaySubtitle,
                          isAvailable: ml.nova.isReliable,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: _MetricTile(
                          label: 'Nutrition Grade',
                          value: ml.nutritionGradePred.displayValue,
                          subtitle: ml.nutritionGradePred.displaySubtitle,
                          isAvailable: ml.nutritionGradePred.isReliable,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Ingredients Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Ingredients',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                if (data.ingredientsText != null &&
                    data.ingredientsText!.trim().isNotEmpty)
                  Text(data.ingredientsText!)
                else if (data.ingredientsExtracted.isNotEmpty)
                  Text(data.ingredientsExtracted.join(', '))
                else
                  Text(
                    'Unavailable — no ingredients list was extracted from the label.',
                    style: TextStyle(color: scheme.outline),
                  ),
                if (data.rawOcrText != null &&
                    data.rawOcrText!.trim().isNotEmpty) ...[
                  const SizedBox(height: 8),
                  ExpansionTile(
                    tilePadding: EdgeInsets.zero,
                    title: Text(
                      'Raw OCR Text (Unparsed Label Text)',
                      style: Theme.of(context)
                          .textTheme
                          .bodySmall
                          ?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    children: [
                      Align(
                        alignment: Alignment.centerLeft,
                        child: Text(data.rawOcrText!,
                            style: Theme.of(context).textTheme.bodySmall),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Allergens Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Detected Allergens',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                if (data.explicitAllergens.isEmpty &&
                    data.precautionaryAllergens.isEmpty)
                  Text(
                    (data.ingredientsExtracted.isEmpty &&
                            (data.ingredientsText == null ||
                                data.ingredientsText!.trim().isEmpty))
                        ? 'Unavailable — ingredients list is missing, so allergen screening could not be completed. Verify the physical package.'
                        : 'No priority allergens detected in the extracted ingredients.',
                    style: (data.ingredientsExtracted.isEmpty &&
                            (data.ingredientsText == null ||
                                data.ingredientsText!.trim().isEmpty))
                        ? TextStyle(color: scheme.outline)
                        : null,
                  )
                else ...[
                  if (data.explicitAllergens.isNotEmpty) ...[
                    const Text('Explicit Allergens:',
                        style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: data.explicitAllergens
                          .map((a) => Chip(
                                backgroundColor:
                                    Colors.red.withValues(alpha: 0.12),
                                label: Text(a.name,
                                    style: const TextStyle(
                                        fontWeight: FontWeight.w600)),
                              ))
                          .toList(),
                    ),
                  ],
                  if (data.precautionaryAllergens.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    const Text('May Contain (Precautionary):',
                        style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: data.precautionaryAllergens
                          .map((a) => Chip(label: Text(a.name)))
                          .toList(),
                    ),
                  ],
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Additives Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Additives & Purpose',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                if (data.additives.isEmpty)
                  Text(
                    (data.ingredientsExtracted.isEmpty &&
                            (data.ingredientsText == null ||
                                data.ingredientsText!.trim().isEmpty))
                        ? 'Unable to assess additives — ingredients list is missing.'
                        : 'No food additives detected in the extracted ingredients.',
                    style: (data.ingredientsExtracted.isEmpty &&
                            (data.ingredientsText == null ||
                                data.ingredientsText!.trim().isEmpty))
                        ? TextStyle(color: scheme.outline)
                        : null,
                  )
                else
                  ...data.additives.map(
                    (add) => Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${add.eCode ?? add.code} • ${add.name} (${add.functionalClass})',
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          if (add.purposeExplanation.isNotEmpty)
                            Text(add.purposeExplanation,
                                style: Theme.of(context).textTheme.bodySmall),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Nutrition Information Card
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('Nutrition Information',
                        style: Theme.of(context)
                            .textTheme
                            .titleMedium
                            ?.copyWith(fontWeight: FontWeight.bold)),
                    Text(
                      data.equivalentBasis != null
                          ? '${data.nutritionBasis} (${data.equivalentBasis})'
                          : data.nutritionBasis,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (validNutrients.isEmpty)
                  Text(
                    'No nutrition values were detected. Please scan the nutrition table again.',
                    style: TextStyle(color: scheme.outline),
                  )
                else ...[
                  NutrientBars(
                    nutrients: {
                      for (final nutrient in validNutrients)
                        nutrient.name: {
                          'value': nutrient.value,
                          'unit': nutrient.unit
                        },
                    },
                  ),
                  const SizedBox(height: 8),
                  ...validNutrients.map(
                    (n) => Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          Expanded(child: Text(_formatNutrientName(n.name))),
                          Text(
                            '${n.value} ${n.unit}'.trim(),
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          const SizedBox(width: 8),
                          Text(
                            _formatStatus(n.status),
                            style: TextStyle(
                                fontSize: 11,
                                color: _statusColor(n.status, scheme)),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Undetected nutrients are not displayed. Missing values remain unavailable internally.',
                    style: Theme.of(context)
                        .textTheme
                        .bodySmall
                        ?.copyWith(color: scheme.outline),
                  ),
                ],
              ],
            ),
          ),

          // Label Metadata Card (FSSAI, Net Qty, Mfg/Expiry Dates)
          if (data.labelMetadata != null && data.labelMetadata!.hasAny) ...[
            const SizedBox(height: 12),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Package & Date Details',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  if (data.labelMetadata!.fssaiLicense != null)
                    _BulletText(
                        'FSSAI Lic. No.: ${data.labelMetadata!.fssaiLicense}'),
                  if (data.labelMetadata!.netQuantity != null)
                    _BulletText(
                        'Net Quantity: ${data.labelMetadata!.netQuantity}'),
                  if (data.labelMetadata!.mfgDate != null)
                    _BulletText('Mfg Date: ${data.labelMetadata!.mfgDate}'),
                  if (data.labelMetadata!.expiryDate != null)
                    _BulletText(
                        'Expiry Date: ${data.labelMetadata!.expiryDate}')
                  else if (data.labelMetadata!.expiryDateAmbiguous &&
                      data.labelMetadata!.expiryRaw != null)
                    _BulletText(
                        'Expiry Date (verify): ${data.labelMetadata!.expiryRaw}'),
                ],
              ),
            ),
          ],

          // Healthier Alternatives
          if (rec != null && rec.alternatives.isNotEmpty) ...[
            const SizedBox(height: 12),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Healthier Alternatives',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  ...rec.alternatives.map(
                    (alt) => ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.eco_outlined),
                      title: Text(alt.name),
                      subtitle: Text([
                        if (alt.brand != null) alt.brand!,
                        if (alt.nutritionGrade != null)
                          'Grade ${alt.nutritionGrade}',
                        if (alt.novaClass != null) 'NOVA ${alt.novaClass}',
                        if (alt.reason != null) alt.reason!,
                      ].join(' • ')),
                    ),
                  ),
                ],
              ),
            ),
          ],

          // Warnings & Disclaimers
          if (data.warnings.isNotEmpty || data.disclaimers.isNotEmpty) ...[
            const SizedBox(height: 12),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Notes & Disclaimers',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 6),
                  ...data.warnings.map((w) => _BulletText(w)),
                  ...data.disclaimers.map((d) => _BulletText(d)),
                ],
              ),
            ),
          ],

          if (appState != null) ...[
            const SizedBox(height: 12),
            _ResultActionsCard(
                data: data, appState: appState!, copilot: copilot),
          ],
          const SizedBox(height: 80),
        ],
      ),
    );

    if (copilot == null) return scaffold;
    return CopilotOverlay(
        controller: copilot!, fabBottomOffset: 20, child: scaffold);
  }
}

class _MetricTile extends StatelessWidget {
  final String label;
  final String value;
  final String subtitle;
  final bool isAvailable;

  const _MetricTile({
    required this.label,
    required this.value,
    required this.subtitle,
    this.isAvailable = true,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.45),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(label, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 4),
          Text(
            value,
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: isAvailable ? null : scheme.outline,
                ),
          ),
          const SizedBox(height: 4),
          Text(
            subtitle,
            style: Theme.of(context).textTheme.bodySmall,
            maxLines: 3,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }
}

class _BulletText extends StatelessWidget {
  final String text;
  const _BulletText(this.text);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('• '),
          Expanded(child: Text(text)),
        ],
      ),
    );
  }
}

class _ResultActionsCard extends StatefulWidget {
  final FoodAnalysisViewData data;
  final AppState appState;
  final CopilotController? copilot;

  const _ResultActionsCard(
      {required this.data, required this.appState, this.copilot});

  @override
  State<_ResultActionsCard> createState() => _ResultActionsCardState();
}

class _ResultActionsCardState extends State<_ResultActionsCard> {
  bool _busy = false;

  Future<void> _saveProduct() async {
    final pid = widget.data.productId;
    if (pid == null) return;
    setState(() => _busy = true);
    try {
      await CustomerService(widget.appState.api).saveProduct(productId: pid);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Product saved.')));
      }
    } on ApiException catch (e) {
      if (mounted) {
        final msg = e.statusCode == 409
            ? 'This product is already in your Saved Products.'
            : e.message;
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(msg)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _downloadPdfReport() async {
    final includeHealth = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Include personalized results?'),
        content: const Text(
          'This may include health and family profile verdicts and allergy warnings. '
          'The report service includes them only when your health-profile consent is active.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Product data only'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Include personal results'),
          ),
        ],
      ),
    );
    if (includeHealth == null) return;

    setState(() => _busy = true);
    try {
      final service = CustomerService(widget.appState.api);
      Map<String, dynamic>? familyAnalysis;
      if (includeHealth && widget.data.rawPayload.isNotEmpty) {
        familyAnalysis = await widget.appState.api.postJson(
          '/recommendations/evaluate-family?lang=${widget.appState.languageCode}',
          {'product_payload': widget.data.rawPayload},
        );
      }
      final report = await service.createReport(
        scanId: widget.data.recommendation?.scanId,
        productName: widget.data.productName,
        language: widget.appState.languageCode,
        includeHealthProfile: includeHealth,
        analysisPayload: {
          'product_name': widget.data.productName,
          'brand': widget.data.brand,
          'barcode': widget.data.barcode,
          'nutrition_basis': widget.data.nutritionBasis,
          'ingredients_text': widget.data.ingredientsText,
          'nutrients': [
            for (final n in widget.data.nutrients)
              {
                'name': n.name,
                'value': n.value,
                'unit': n.unit,
                'status': n.status
              },
          ],
          'explicit_allergens': [
            for (final allergen in widget.data.explicitAllergens) allergen.name,
          ],
          'precautionary_allergens': [
            for (final allergen in widget.data.precautionaryAllergens)
              allergen.name,
          ],
          'allergens': [
            ...widget.data.explicitAllergens.map((a) => a.name),
            ...widget.data.precautionaryAllergens
                .map((a) => '${a.name} (may contain)'),
          ],
          'additives': [
            for (final a in widget.data.additives)
              {
                'code': a.eCode ?? a.code,
                'name': a.name,
                'purpose': a.purposeExplanation
              },
          ],
          'ml_predictions': {
            'nova_class': widget.data.mlPredictions.novaClass,
            'nova_confidence': widget.data.mlPredictions.novaConfidence,
            'nutrition_grade': widget.data.mlPredictions.nutritionGrade,
            'grade_confidence': widget.data.mlPredictions.gradeConfidence,
          },
          if (widget.data.recommendation != null)
            'recommendation': {
              'verdict': widget.data.recommendation!.verdict,
              'explanation': widget.data.recommendation!.explanation,
              'main_concerns': widget.data.recommendation!.mainConcerns,
              'suggested_next_action':
                  widget.data.recommendation!.suggestedNextAction,
            },
          if (familyAnalysis != null) 'family_analysis': familyAnalysis,
          if (widget.data.recommendation?.alternatives.isNotEmpty == true)
            'healthier_alternatives': [
              for (final alternative
                  in widget.data.recommendation!.alternatives)
                {
                  'product_id': alternative.productId,
                  'barcode': alternative.barcode,
                  'name': alternative.name,
                  'brand': alternative.brand,
                  'nutrition_grade': alternative.nutritionGrade,
                  'nova_class': alternative.novaClass,
                  if (alternative.reason != null)
                    'reasons': [alternative.reason],
                },
            ],
          if (widget.data.rawPayload['source_metadata'] != null)
            'information_sources': widget.data.rawPayload['source_metadata'],
          'data_limitations': [
            ...widget.data.warnings,
            ...widget.data.disclaimers,
          ],
        },
      );
      final file = await service.downloadReportPdf(
          reportId: report.id, reportCode: report.reportCode);
      if (!mounted) return;
      await Share.shareXFiles([XFile(file.path)],
          text: 'SmartFood AI Report: ${widget.data.productName}');
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _addToGroceryList() async {
    setState(() => _busy = true);
    try {
      final service = CustomerService(widget.appState.api);
      var lists = await service.getGroceryLists();
      if (!mounted) return;

      String? targetListId;
      if (lists.isEmpty) {
        final created = await service.createGroceryList('My Grocery List');
        targetListId = created.id;
      } else {
        targetListId = await showDialog<String>(
          context: context,
          builder: (ctx) => SimpleDialog(
            title: const Text('Select Grocery List'),
            children: lists
                .map(
                  (gl) => SimpleDialogOption(
                    onPressed: () => Navigator.pop(ctx, gl.id),
                    child: Text('${gl.name} (${gl.totalItems} items)'),
                  ),
                )
                .toList(),
          ),
        );
      }

      if (targetListId == null) return;
      await service.addGroceryItem(
        listId: targetListId,
        productId: widget.data.productId,
        customName: widget.data.productName,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content:
                  Text('Added "${widget.data.productName}" to grocery list.')),
        );
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _reportIssue() async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => ComplaintFormScreen(
          appState: widget.appState,
          productId: widget.data.productId,
          scanId: widget.data.recommendation?.scanId,
          initialProductName: widget.data.productName,
          initialBrand: widget.data.brand,
          initialBarcode: widget.data.barcode,
          initialConcerns: widget.data.recommendation?.mainConcerns ?? const [],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final canSave = widget.data.productId != null;
    final canReportPdf = widget.data.recommendation?.scanId != null ||
        widget.data.rawPayload.isNotEmpty;
    final canGrocery = widget.data.productName.trim().isNotEmpty;

    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Actions',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton.tonalIcon(
                onPressed: (_busy || !canSave) ? null : _saveProduct,
                icon: const Icon(Icons.bookmark_add_outlined),
                label: Text(canSave ? 'Save Product' : 'Save (Catalog Only)'),
              ),
              FilledButton.tonalIcon(
                onPressed: (_busy || !canReportPdf) ? null : _downloadPdfReport,
                icon: const Icon(Icons.picture_as_pdf_outlined),
                label: const Text('Download PDF Report'),
              ),
              FilledButton.tonalIcon(
                onPressed: (_busy || !canGrocery) ? null : _addToGroceryList,
                icon: const Icon(Icons.add_shopping_cart),
                label: const Text('Add to Grocery List'),
              ),
              OutlinedButton.icon(
                onPressed: (_busy || !canGrocery) ? null : _reportIssue,
                icon: const Icon(Icons.report_problem_outlined),
                label: const Text('Report Issue'),
              ),
              OutlinedButton.icon(
                onPressed: _busy ? null : _correctExtractedText,
                icon: const Icon(Icons.edit_note),
                label: const Text('Correct OCR Text'),
              ),
              if (widget.copilot != null)
                FilledButton.icon(
                  onPressed: _busy
                      ? null
                      : () => widget.copilot!.open(
                            withContext: CopilotContext(
                              productName: widget.data.productName,
                              productId: widget.data.productId,
                              barcode: widget.data.barcode,
                              scanId: widget.data.recommendation?.scanId,
                              productPayload: widget.data.rawPayload,
                            ),
                          ),
                  icon: const Icon(Icons.auto_awesome_rounded),
                  label: const Text('Ask AI About Product'),
                ),
              OutlinedButton.icon(
                onPressed: _busy
                    ? null
                    : () => Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => ProductComparisonScreen(
                              appState: widget.appState,
                              initialProducts: widget.data.rawPayload.isNotEmpty
                                  ? [widget.data.rawPayload]
                                  : const [],
                              initialProductIds: [
                                if (widget.data.rawPayload.isEmpty &&
                                    widget.data.productId != null)
                                  widget.data.productId!,
                              ],
                              initialBarcodes: [
                                if (widget.data.rawPayload.isEmpty &&
                                    widget.data.productId == null &&
                                    widget.data.barcode != null &&
                                    widget.data.barcode!.isNotEmpty)
                                  widget.data.barcode!,
                              ],
                            ),
                          ),
                        ),
                icon: const Icon(Icons.compare_arrows_rounded),
                label: const Text('Compare'),
              ),
              OutlinedButton.icon(
                onPressed: _busy
                    ? null
                    : () => Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => AlternativesScreen(
                              appState: widget.appState,
                              productId: widget.data.productId,
                              barcode: widget.data.barcode,
                              productPayload: widget.data.rawPayload,
                            ),
                          ),
                        ),
                icon: const Icon(Icons.eco_outlined),
                label: const Text('Alternatives'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Future<void> _correctExtractedText() async {
    String? findNutrient(String key) {
      for (final n in widget.data.nutrients) {
        if (n.name == key && n.value != null) return n.value.toString();
      }
      return null;
    }

    final nameCtrl = TextEditingController(
      text: widget.data.productName == 'Unknown Product'
          ? ''
          : widget.data.productName,
    );
    final expCtrl = TextEditingController(
        text: widget.data.labelMetadata?.expiryDate ?? '');
    final ingCtrl =
        TextEditingController(text: widget.data.ingredientsText ?? '');
    final energyCtrl =
        TextEditingController(text: findNutrient('energy_kcal') ?? '');
    final fatCtrl =
        TextEditingController(text: findNutrient('total_fat_g') ?? '');
    final carbsCtrl =
        TextEditingController(text: findNutrient('carbs_g') ?? '');
    final sugarCtrl =
        TextEditingController(text: findNutrient('added_sugars_g') ?? '');
    final proteinCtrl =
        TextEditingController(text: findNutrient('protein_g') ?? '');

    final submit = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Correct Extracted Label Data'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Product Name')),
              const SizedBox(height: 8),
              TextField(
                controller: expCtrl,
                decoration: const InputDecoration(
                  labelText: 'Expiry Date (e.g. 11SEP2022 or 2022-09-11)',
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: ingCtrl,
                maxLines: 3,
                decoration:
                    const InputDecoration(labelText: 'Ingredients Text'),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: energyCtrl,
                      keyboardType: TextInputType.number,
                      decoration:
                          const InputDecoration(labelText: 'Energy (kcal)'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: fatCtrl,
                      keyboardType: TextInputType.number,
                      decoration:
                          const InputDecoration(labelText: 'Total Fat (g)'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: carbsCtrl,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(labelText: 'Carbs (g)'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: sugarCtrl,
                      keyboardType: TextInputType.number,
                      decoration:
                          const InputDecoration(labelText: 'Added Sugar (g)'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              TextField(
                controller: proteinCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Protein (g)'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Re-analyze')),
        ],
      ),
    );

    if (submit != true || !mounted) return;
    final nutLines = <String>[
      if (widget.data.equivalentBasis != null)
        widget.data.equivalentBasis!
      else
        widget.data.nutritionBasis.replaceAll('_', ' '),
      if (expCtrl.text.trim().isNotEmpty) 'EXP: ${expCtrl.text.trim()}',
      if (energyCtrl.text.trim().isNotEmpty)
        'Energy ${energyCtrl.text.trim()} kcal',
      if (fatCtrl.text.trim().isNotEmpty) 'Total Fat ${fatCtrl.text.trim()} g',
      if (carbsCtrl.text.trim().isNotEmpty)
        'Carbohydrates ${carbsCtrl.text.trim()} g',
      if (sugarCtrl.text.trim().isNotEmpty)
        'Added Sugars ${sugarCtrl.text.trim()} g',
      if (proteinCtrl.text.trim().isNotEmpty)
        'Protein ${proteinCtrl.text.trim()} g',
    ];

    setState(() => _busy = true);
    try {
      final updated = await FoodService(
        widget.appState.api,
        familyProfileId: widget.appState.selectedFamilyProfileId,
      ).analyzeLabelText(
        productName: nameCtrl.text.trim().isEmpty ? null : nameCtrl.text.trim(),
        ingredientsText: ingCtrl.text.trim(),
        nutritionText: nutLines.join('\n'),
      );
      if (!mounted) return;
      await Navigator.of(context).pushReplacement(
        MaterialPageRoute(
          builder: (_) => AnalysisResultScreen(
              data: updated,
              appState: widget.appState,
              copilot: widget.copilot),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }
}
