import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';

class ProductComparisonScreen extends StatefulWidget {
  final AppState appState;
  final List<Map<String, dynamic>> initialProducts;

  const ProductComparisonScreen({
    super.key,
    required this.appState,
    this.initialProducts = const [],
  });

  @override
  State<ProductComparisonScreen> createState() => _ProductComparisonScreenState();
}

class _ProductComparisonScreenState extends State<ProductComparisonScreen> {
  final List<Map<String, dynamic>> _selected = [];
  final _searchCtrl = TextEditingController();
  final _barcodeCtrl = TextEditingController();
  Map<String, dynamic>? _comparisonResult;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _selected.addAll(widget.initialProducts.take(4));
    if (_selected.length >= 2) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _runComparison());
    }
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
      setState(() {
        _selected.add(prod);
        _barcodeCtrl.clear();
      });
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
      final res = await widget.appState.api.getJson('/products/search', query: {'q': q, 'page_size': '5'});
      final list = (res['products'] as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>().toList();
      if (list.isEmpty) {
        setState(() => _error = 'No matching products found for "$q".');
      } else {
        setState(() {
          _selected.add(list.first);
          _searchCtrl.clear();
        });
        if (_selected.length >= 2) await _runComparison();
      }
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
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
      final res = await widget.appState.api.postJson('/recommendations/compare', {
        'inline_products': _selected,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
      });
      setState(() => _comparisonResult = res);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Failed to compare products.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final comp = _comparisonResult;
    final comparedProducts = List<Map<String, dynamic>>.from(comp?['products'] ?? const []);

    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('compareProducts'))),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Profile: ${widget.appState.activeProfileLabel}', style: const TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: _selected.asMap().entries.map((entry) {
                    final idx = entry.key;
                    final p = entry.value;
                    return InputChip(
                      label: Text((p['name'] as String?) ?? 'Product ${idx + 1}'),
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
                        decoration: const InputDecoration(labelText: 'Add by product name'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(onPressed: _loading ? null : _addBySearch, child: const Text('Add')),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _barcodeCtrl,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(labelText: 'Add by barcode'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton(onPressed: _loading ? null : _addByBarcode, child: const Text('Add')),
                  ],
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _loading || _selected.length < 2 ? null : _runComparison,
                  child: const Text('Compare Selected Products'),
                ),
              ],
            ),
          ),
          if (_loading) const Padding(padding: EdgeInsets.all(12), child: LinearProgressIndicator()),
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
                    comp['ranking_status'] == 'ranked' ? 'Personalized Comparison Summary' : 'Comparison Ranking Refused',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                  ),
                  const SizedBox(height: 6),
                  Text((comp['goal_fit_explanation'] as String?) ?? ''),
                  for (final r in List<String>.from(comp['refusal_reasons'] ?? const []))
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Text('• $r', style: const TextStyle(color: Color(0xFFD97706))),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            ...comparedProducts.map((cp) {
              final metrics = (cp['metrics'] as Map<String, dynamic>?) ?? const {};
              String mVal(String k, String unit) => metrics[k] == null ? 'Unavailable' : '${metrics[k]} $unit';
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text((cp['name'] as String?) ?? 'Product', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                      const SizedBox(height: 6),
                      if (cp['personalized_verdict'] != null) VerdictBadge(verdict: cp['personalized_verdict'] as String),
                      const SizedBox(height: 8),
                      Text('Basis: ${cp['nutrition_basis']} • NOVA: ${cp['nova_class'] ?? 'Unavailable'} • Grade: ${cp['nutrition_grade'] ?? 'Unavailable'}'),
                      Text('Calories: ${mVal('energy_kcal', 'kcal')} • Sugar: ${mVal('total_sugars_g', 'g')} • Protein: ${mVal('protein_g', 'g')}'),
                      Text('Sat Fat: ${mVal('saturated_fat_g', 'g')} • Fibre: ${mVal('fibre_g', 'g')} • Sodium: ${mVal('sodium_mg', 'mg')}'),
                      Text('Additives: ${cp['additives_count'] ?? 0} • Allergens: ${(cp['explicit_allergens'] as List? ?? const []).join(', ')}'),
                    ],
                  ),
                ),
              );
            }),
          ],
        ],
      ),
    );
  }
}
