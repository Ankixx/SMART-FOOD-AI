import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';
import 'barcode_scanner_screen.dart';
import 'label_scanner_screen.dart';

class ProductComparisonScreen extends StatefulWidget {
  final AppState appState;
  final List<Map<String, dynamic>> initialProducts;
  final List<String> initialBarcodes;
  final List<String> initialProductIds;

  const ProductComparisonScreen({
    super.key,
    required this.appState,
    this.initialProducts = const [],
    this.initialBarcodes = const [],
    this.initialProductIds = const [],
  });

  @override
  State<ProductComparisonScreen> createState() =>
      _ProductComparisonScreenState();
}

class _ProductComparisonScreenState extends State<ProductComparisonScreen> {
  final List<Map<String, dynamic>> _selected = [];
  final _searchCtrl = TextEditingController();
  final _barcodeCtrl = TextEditingController();
  Map<String, dynamic>? _comparisonResult;
  List<Map<String, dynamic>> _familyResults = const [];
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _selected.addAll(widget.initialProducts.take(4));
    if (widget.initialBarcodes.isNotEmpty ||
        widget.initialProductIds.isNotEmpty) {
      WidgetsBinding.instance
          .addPostFrameCallback((_) => _resolveInitialSelection());
    } else if (_selected.length >= 2) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _runComparison());
    }
  }

  Future<void> _resolveInitialSelection() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    final errors = <String>[];
    for (final productId in widget.initialProductIds) {
      if (_selected.length >= 4) break;
      try {
        await _loadSelectedProduct(productId: productId);
      } on ApiException catch (error) {
        errors.add(error.message);
      }
    }
    for (final barcode in widget.initialBarcodes) {
      if (_selected.length >= 4) break;
      try {
        await _loadSelectedProduct(barcode: barcode);
      } on ApiException catch (error) {
        errors.add(error.message);
      }
    }
    if (!mounted) return;
    if (errors.isNotEmpty) {
      setState(() => _error = errors.join('\n'));
    }
    if (_selected.length >= 2) await _runComparison();
    if (mounted) setState(() => _loading = false);
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _barcodeCtrl.dispose();
    super.dispose();
  }

  Future<void> _addByBarcode() async {
    final code = _barcodeCtrl.text.trim();
    if (code.isEmpty || _selected.length >= 4) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.appState.api.getJson('/products/barcode/$code');
      final prod = res['product'] as Map<String, dynamic>;
      _addProduct(prod);
      _barcodeCtrl.clear();
      if (_selected.length >= 2) await _runComparison();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _addBySearch() async {
    final q = _searchCtrl.text.trim();
    if (q.isEmpty || _selected.length >= 4) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.appState.api
          .getJson('/products/search', query: {'q': q, 'page_size': '5'});
      final list = (res['products'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .toList();
      if (list.isEmpty) {
        setState(() => _error = 'No matching products found for "$q".');
      } else {
        _addProduct(list.first);
        _searchCtrl.clear();
        if (_selected.length >= 2) await _runComparison();
      }
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _addProduct(Map<String, dynamic> product) {
    if (_selected.length >= 4) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Compare up to 4 products at a time.')));
      return;
    }
    final id = product['product_id']?.toString();
    final barcode = product['barcode']?.toString();
    final duplicate = _selected.any((item) =>
        (id != null && item['product_id']?.toString() == id) ||
        (barcode != null && item['barcode']?.toString() == barcode));
    if (duplicate) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('This product is already selected.')));
      return;
    }
    setState(() {
      _selected.add(product);
      _comparisonResult = null;
      _familyResults = const [];
    });
  }

  Future<void> _scanProduct({required bool label}) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => label
            ? LabelScannerScreen(
                appState: widget.appState, onComparisonProduct: _addProduct)
            : BarcodeScannerScreen(
                appState: widget.appState, onComparisonProduct: _addProduct),
      ),
    );
  }

  Future<void> _addFromHistory() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final history = await CustomerService(widget.appState.api).getHistory();
      final selectable = history
          .where((item) =>
              (item.productId?.trim().isNotEmpty ?? false) ||
              (item.barcode?.trim().isNotEmpty ?? false))
          .toList();
      if (!mounted) return;
      final selectedItem = await showModalBottomSheet<ScanHistoryItem>(
        context: context,
        builder: (context) => SafeArea(
          child: ListView(
            shrinkWrap: true,
            children: [
              const ListTile(title: Text('Previously scanned products')),
              for (final item in selectable)
                ListTile(
                  leading: const Icon(Icons.history),
                  title: Text(item.productName ?? 'Scanned product'),
                  subtitle: Text(item.barcode ?? item.verdict ?? 'Saved scan'),
                  onTap: () => Navigator.pop(context, item),
                ),
            ],
          ),
        ),
      );
      if (selectedItem != null) {
        await _loadSelectedProduct(
            productId: selectedItem.productId, barcode: selectedItem.barcode);
      } else if (selectable.isEmpty) {
        setState(() => _error =
            'No previously scanned products with a resolvable product record.');
      }
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _addFromSaved() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final saved =
          await CustomerService(widget.appState.api).getSavedProducts();
      if (!mounted) return;
      final selectedItem = await showModalBottomSheet<SavedProductItem>(
        context: context,
        builder: (context) => SafeArea(
          child: ListView(
            shrinkWrap: true,
            children: [
              const ListTile(title: Text('Saved products')),
              for (final item in saved)
                ListTile(
                  leading: const Icon(Icons.bookmark_outline),
                  title: Text(item.productName),
                  subtitle: Text(item.brand ??
                      item.barcode ??
                      item.category ??
                      'Saved product'),
                  onTap: () => Navigator.pop(context, item),
                ),
            ],
          ),
        ),
      );
      if (selectedItem != null) {
        await _loadSelectedProduct(
            productId: selectedItem.productId, barcode: selectedItem.barcode);
      } else if (saved.isEmpty) {
        setState(() => _error = 'No saved products are available.');
      }
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadSelectedProduct(
      {String? productId, String? barcode}) async {
    if (_selected.length >= 4) {
      if (mounted) {
        setState(() => _error = 'Compare up to 4 products at a time.');
      }
      return;
    }
    final normalizedId = productId?.trim();
    final normalizedBarcode = barcode?.trim();
    if ((normalizedId == null || normalizedId.isEmpty) &&
        (normalizedBarcode == null || normalizedBarcode.isEmpty)) {
      if (mounted) {
        setState(() => _error = 'This saved product has no resolvable product ID or barcode.');
      }
      return;
    }
    final path = normalizedId != null && normalizedId.isNotEmpty
        ? '/products/${Uri.encodeComponent(normalizedId)}'
        : '/products/barcode/${Uri.encodeComponent(normalizedBarcode!)}';
    final response = await widget.appState.api.getJson(path);
    final rawProduct = response['product'];
    if (rawProduct is! Map) {
      if (mounted) {
        setState(() => _error = 'The selected product record could not be loaded.');
      }
      return;
    }
    final product = rawProduct.cast<String, dynamic>();
    if (mounted) _addProduct(product);
  }

  Future<void> _runComparison() async {
    if (_selected.length < 2) {
      setState(() => _error = 'Select at least 2 products to compare.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res =
          await widget.appState.api.postJson('/recommendations/compare', {
        'inline_products': _selected,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
      });
      setState(() {
        _comparisonResult = res;
        _familyResults = const [];
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Failed to compare products.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _evaluateFamily() async {
    if (_selected.length < 2) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait(_selected.map((product) async {
        final response = await widget.appState.api.postJson(
          '/recommendations/evaluate-family?lang=${widget.appState.languageCode}',
          {'product_payload': product},
        );
        return {
          'product_name':
              product['name'] ?? product['product_name'] ?? 'Product',
          'result': response,
        };
      }));
      if (mounted) setState(() => _familyResults = results);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _createComparisonReport() async {
    final comparison = _comparisonResult;
    if (comparison == null) return;
    final includeHealth = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Include personalized results?'),
        content: const Text(
          'This may add family profile verdicts, allergy warnings and personalized comparison reasons. '
          'They are included only if your health-profile consent is active.',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Product data only')),
          FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Include personal results')),
        ],
      ),
    );
    if (includeHealth == null) return;

    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final familyProfiles = <Map<String, dynamic>>[];
      if (includeHealth) {
        for (final entry in _familyResults) {
          final result = entry['result'] as Map<String, dynamic>;
          for (final profile
              in (result['profiles'] as List? ?? const []).whereType<Map>()) {
            familyProfiles.add({
              ...profile.cast<String, dynamic>(),
              'profile_label':
                  '${entry['product_name']}: ${profile['profile_label'] ?? 'Profile'}',
            });
          }
        }
      }

      final service = CustomerService(widget.appState.api);
      final report = await service.createReport(
        productName: 'Product Comparison',
        language: widget.appState.languageCode,
        includeHealthProfile: includeHealth,
        analysisPayload: {
          'product_name': 'Product Comparison',
          'data_source': 'Recorded product label data',
          'comparison': comparison,
          if (familyProfiles.isNotEmpty)
            'family_analysis': {
              'overall_summary':
                  'See each product and family profile result below. Allergy warnings are shown individually.',
              'profile_count': familyProfiles.length,
              'profiles': familyProfiles,
            },
        },
      );
      final file = await service.downloadReportPdf(
          reportId: report.id, reportCode: report.reportCode);
      if (!mounted) return;
      await Share.shareXFiles([XFile(file.path)],
          text: 'SmartFood AI product comparison report');
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final comp = _comparisonResult;
    final comparedProducts =
        List<Map<String, dynamic>>.from(comp?['products'] ?? const []);

    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('compareProducts'))),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Profile: ${widget.appState.activeProfileLabel}',
                    style: const TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: _selected.asMap().entries.map((entry) {
                    final idx = entry.key;
                    final p = entry.value;
                    return InputChip(
                      label:
                          Text((p['name'] as String?) ?? 'Product ${idx + 1}'),
                      onDeleted: () {
                        setState(() {
                          _selected.removeAt(idx);
                          _comparisonResult = null;
                        });
                      },
                    );
                  }).toList(),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _searchCtrl,
                        decoration: const InputDecoration(
                            labelText: 'Add by product name'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(
                        onPressed: _loading ? null : _addBySearch,
                        child: const Text('Add')),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _barcodeCtrl,
                        keyboardType: TextInputType.number,
                        decoration:
                            const InputDecoration(labelText: 'Add by barcode'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(
                        onPressed: _loading ? null : _addByBarcode,
                        child: const Text('Add')),
                  ],
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: _loading || _selected.length >= 4
                          ? null
                          : () => _scanProduct(label: false),
                      icon: const Icon(Icons.qr_code_scanner),
                      label: const Text('Scan Barcode'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _loading || _selected.length >= 4
                          ? null
                          : () => _scanProduct(label: true),
                      icon: const Icon(Icons.document_scanner_outlined),
                      label: const Text('Scan / Select Label'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _loading ||
                              _selected.length >= 4 ||
                              !widget.appState.isAuthenticated
                          ? null
                          : _addFromHistory,
                      icon: const Icon(Icons.history),
                      label: const Text('History'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _loading ||
                              _selected.length >= 4 ||
                              !widget.appState.isAuthenticated
                          ? null
                          : _addFromSaved,
                      icon: const Icon(Icons.bookmark_outline),
                      label: const Text('Saved'),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton(
                      onPressed: _loading || _selected.length < 2
                          ? null
                          : _runComparison,
                      child: const Text('Compare Selected Products'),
                    ),
                    if (widget.appState.isAuthenticated)
                      OutlinedButton(
                        onPressed: _loading || _selected.length < 2
                            ? null
                            : _evaluateFamily,
                        child: const Text('Evaluate for family'),
                      ),
                  ],
                ),
              ],
            ),
          ),
          if (_loading)
            const Padding(
                padding: EdgeInsets.all(12), child: LinearProgressIndicator()),
          if (_error != null) ...[
            const SizedBox(height: 10),
            Text(_error!, style: const TextStyle(color: Color(0xFFDC2626))),
          ],
          if (comp != null) ...[
            const SizedBox(height: 12),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    comp['ranking_status'] == 'ranked'
                        ? 'Personalized Comparison Summary'
                        : 'Comparison Ranking Refused',
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 15),
                  ),
                  const SizedBox(height: 6),
                  Text((comp['goal_fit_explanation'] as String?) ??
                      (comp['conclusion'] as String?) ??
                      ''),
                  for (final r
                      in List<String>.from(comp['refusal_reasons'] ?? const []))
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text('• $r',
                          style: const TextStyle(color: Color(0xFFD97706))),
                    ),
                  if (comp['ranking_status'] == 'ranked' &&
                      comparedProducts.length >= 2) ...[
                    const Divider(height: 20),
                    Text(
                      'Bars compare recorded amounts for the same nutrient and unit only; they are not daily-value percentages.',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    for (final metric in const [
                      ('total_sugars_g', 'Total sugar', 'g'),
                      ('added_sugars_g', 'Added sugar', 'g'),
                      ('saturated_fat_g', 'Saturated fat', 'g'),
                      ('sodium_mg', 'Sodium', 'mg'),
                      ('fibre_g', 'Fibre', 'g'),
                      ('protein_g', 'Protein', 'g'),
                    ])
                      _MetricComparisonChart(
                        products: comparedProducts,
                        metricKey: metric.$1,
                        label: metric.$2,
                        defaultUnit: metric.$3,
                      ),
                  ],
                  for (final difference
                      in (comp['nutrient_differences'] as List? ?? const [])
                          .whereType<Map>())
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text(
                        '${difference['label'] ?? difference['nutrient']}: Product 1 minus Product 2 = ${difference['first_minus_second']} ${difference['unit'] ?? ''}',
                      ),
                    ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: _loading ? null : _createComparisonReport,
                    icon: const Icon(Icons.picture_as_pdf_outlined),
                    label: const Text('Export Comparison PDF'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            ...comparedProducts.map((cp) {
              final metrics =
                  (cp['metrics'] as Map<String, dynamic>?) ?? const {};
              String mVal(String k, String unit) =>
                  metrics[k] == null ? 'Unavailable' : '${metrics[k]} $unit';
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text((cp['name'] as String?) ?? 'Product',
                          style: const TextStyle(
                              fontWeight: FontWeight.bold, fontSize: 16)),
                      const SizedBox(height: 6),
                      if (cp['personalized_verdict'] != null)
                        VerdictBadge(
                            verdict: cp['personalized_verdict'] as String),
                      const SizedBox(height: 8),
                      if (cp['personalized_explanation'] != null)
                        Text(cp['personalized_explanation'].toString()),
                      Text(
                        'Basis: ${cp['nutrition_basis'] ?? 'Unavailable'} • NOVA estimate: ${cp['nova_class'] ?? 'Unavailable'} • Estimated grade: ${cp['nutrition_grade'] ?? 'Unavailable'}',
                      ),
                      Text(
                        'Data completeness: ${cp['completeness_ratio'] == null ? 'Unavailable' : '${((cp['completeness_ratio'] as num) * 100).round()}%'}',
                      ),
                      const Divider(),
                      for (final nutrient in const [
                        ('energy_kcal', 'Energy', 'kcal'),
                        ('carbs_g', 'Carbohydrates', 'g'),
                        ('total_sugars_g', 'Total sugar', 'g'),
                        ('added_sugars_g', 'Added sugar', 'g'),
                        ('total_fat_g', 'Total fat', 'g'),
                        ('saturated_fat_g', 'Saturated fat', 'g'),
                        ('trans_fat_g', 'Trans fat', 'g'),
                        ('protein_g', 'Protein', 'g'),
                        ('fibre_g', 'Fibre', 'g'),
                        ('sodium_mg', 'Sodium', 'mg'),
                        ('salt_g', 'Salt', 'g'),
                      ])
                        Text(
                            '${nutrient.$2}: ${mVal(nutrient.$1, nutrient.$3)}'),
                      const SizedBox(height: 6),
                      Text(
                        'Declared allergens: ${(cp['explicit_allergens'] as List? ?? const []).isEmpty ? 'None recorded' : (cp['explicit_allergens'] as List).join(', ')}',
                      ),
                      Text(
                        'Precautionary allergens: ${(cp['precautionary_allergens'] as List? ?? const []).isEmpty ? 'None recorded' : (cp['precautionary_allergens'] as List).join(', ')}',
                      ),
                      if (cp['ingredients_text'] != null)
                        ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          title: const Text('Ingredients'),
                          children: [
                            Align(
                                alignment: Alignment.centerLeft,
                                child: Text(cp['ingredients_text'].toString()))
                          ],
                        ),
                      if ((cp['additives'] as List? ?? const []).isNotEmpty)
                        Text(
                          'Additives: ${(cp['additives'] as List).map((add) => add is Map ? (add['name'] ?? add['code'] ?? 'Additive') : add).join(', ')}',
                        ),
                      if ((cp['sources'] as Map?)?.isNotEmpty == true)
                        Text(
                          'Sources: ${(cp['sources'] as Map).entries.map((entry) => '${entry.key}: ${entry.value}').join('; ')}',
                        ),
                    ],
                  ),
                ),
              );
            }),
          ],
          for (final item in _familyResults) ...[
            const SizedBox(height: 12),
            _FamilyComparisonCard(
              productName: item['product_name'].toString(),
              result: item['result'] as Map<String, dynamic>,
            ),
          ],
        ],
      ),
    );
  }
}

class _MetricComparisonChart extends StatelessWidget {
  final List<Map<String, dynamic>> products;
  final String metricKey;
  final String label;
  final String defaultUnit;

  const _MetricComparisonChart({
    required this.products,
    required this.metricKey,
    required this.label,
    required this.defaultUnit,
  });

  @override
  Widget build(BuildContext context) {
    final values = <({String name, double value, String unit})>[];
    for (final product in products) {
      final metrics = (product['metrics'] as Map?)?.cast<String, dynamic>() ??
          const <String, dynamic>{};
      final rawValue = metrics[metricKey];
      final units =
          (product['metric_units'] as Map?)?.cast<String, dynamic>() ??
              const <String, dynamic>{};
      final unit = (units[metricKey] ?? defaultUnit).toString();
      if (rawValue is! num || unit != defaultUnit) {
        return const SizedBox.shrink();
      }
      values.add((
        name: (product['name'] ?? 'Product').toString(),
        value: rawValue.toDouble(),
        unit: unit,
      ));
    }
    if (values.length < 2) return const SizedBox.shrink();
    final maximum =
        values.map((entry) => entry.value).reduce((a, b) => a > b ? a : b);
    final scale = maximum > 0 ? maximum : 1.0;
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$label (${values.first.unit})',
              style: const TextStyle(fontWeight: FontWeight.w600)),
          for (final entry in values)
            Semantics(
              label: '$label for ${entry.name}: ${entry.value} ${entry.unit}',
              child: Padding(
                padding: const EdgeInsets.only(top: 5),
                child: Row(
                  children: [
                    SizedBox(
                        width: 92,
                        child: Text(entry.name,
                            maxLines: 1, overflow: TextOverflow.ellipsis)),
                    Expanded(
                      child: LinearProgressIndicator(
                        value: entry.value / scale,
                        backgroundColor:
                            theme.colorScheme.surfaceContainerHighest,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text('${entry.value} ${entry.unit}'),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _FamilyComparisonCard extends StatelessWidget {
  final String productName;
  final Map<String, dynamic> result;

  const _FamilyComparisonCard(
      {required this.productName, required this.result});

  @override
  Widget build(BuildContext context) {
    final profiles = (result['profiles'] as List? ?? const []).whereType<Map>();
    final theme = Theme.of(context);
    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Family results — $productName',
              style: const TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          VerdictBadge(
              verdict: (result['overall_verdict'] as String?) ??
                  'VERIFY BEFORE BUYING'),
          Text((result['overall_summary'] as String?) ?? ''),
          for (final profile in profiles) ...[
            const Divider(),
            Text(
              '${profile['profile_label'] ?? 'Profile'} — ${profile['verdict'] ?? 'VERIFY BEFORE BUYING'}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            for (final concern
                in (profile['allergy_concerns'] as List? ?? const []))
              if (concern is Map && concern['reason'] != null)
                Text(
                  'Allergy warning: ${concern['reason']}',
                  style: TextStyle(
                      color: theme.colorScheme.error,
                      fontWeight: FontWeight.w600),
                ),
            for (final reason
                in List<String>.from(profile['main_reasons'] ?? const []))
              Text('• $reason'),
          ],
        ],
      ),
    );
  }
}
