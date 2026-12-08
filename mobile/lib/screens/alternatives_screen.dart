import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';
import 'product_comparison_screen.dart';
import 'product_result_screen.dart';

class AlternativesScreen extends StatefulWidget {
  final AppState appState;
  final Map<String, dynamic>? targetProduct;

  const AlternativesScreen({
    super.key,
    required this.appState,
    this.targetProduct,
  });

  @override
  State<AlternativesScreen> createState() => _AlternativesScreenState();
}

class _AlternativesScreenState extends State<AlternativesScreen> {
  bool _loading = false;
  String? _error;
  String? _note;
  List<Map<String, dynamic>> _alternatives = const [];

  @override
  void initState() {
    super.initState();
    if (widget.targetProduct != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _loadAlternatives());
    }
  }

  Future<void> _loadAlternatives() async {
    if (widget.targetProduct == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final res = await widget.appState.api.postJson('/recommendations/alternatives', {
        'product_payload': widget.targetProduct,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
        'limit': 6,
        'include_live_off': true,
      });
      setState(() {
        _note = res['note'] as String?;
        _alternatives = (res['alternatives'] as List<dynamic>? ?? const [])
            .whereType<Map<String, dynamic>>()
            .toList();
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Could not load category alternatives.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openOrCompare(Map<String, dynamic> alt, {required bool compare}) async {
    final barcode = alt['barcode'] as String?;
    if (barcode == null || barcode.isEmpty) return;
    setState(() => _loading = true);
    try {
      final lookup = await widget.appState.api.getJson('/products/barcode/$barcode');
      final altProd = lookup['product'] as Map<String, dynamic>;
      if (!mounted) return;
      if (compare && widget.targetProduct != null) {
        await Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => ProductComparisonScreen(
              appState: widget.appState,
              initialProducts: [widget.targetProduct!, altProd],
            ),
          ),
        );
      } else {
        final rec = await widget.appState.api.postJson('/recommendations/evaluate', {
          'product_payload': altProd,
          if (widget.appState.activeScreeningProfileMap != null)
            'profile': widget.appState.activeScreeningProfileMap,
        });
        if (!mounted) return;
        await Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => ProductResultScreen(
              appState: widget.appState,
              product: altProd,
              recommendation: rec,
            ),
          ),
        );
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('healthierAlternatives'))),
      body: widget.targetProduct == null
          ? const EmptyStateView(
              icon: Icons.swap_horiz_rounded,
              title: 'Select a Product First',
              subtitle: 'Scan or search a food product to discover comparable alternatives in its category.',
            )
          : _loading
              ? const Center(child: CircularProgressIndicator())
              : _error != null
                  ? ErrorStateView(message: _error!, onRetry: _loadAlternatives)
                  : _alternatives.isEmpty
                      ? EmptyStateView(
                          icon: Icons.inventory_2_outlined,
                          title: 'No Verified Alternatives Found',
                          subtitle: _note ?? 'No comparable alternatives were found in this category.',
                        )
                      : ListView(
                          padding: const EdgeInsets.all(16),
                          children: [
                            if (_note != null)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 10),
                                child: Text(_note!, style: Theme.of(context).textTheme.bodySmall),
                              ),
                            ..._alternatives.map((alt) {
                              final imgUrl = alt['image_url'] as String?;
                              final reasons = List<String>.from(alt['reasons'] ?? const []);
                              return Padding(
                                padding: const EdgeInsets.only(bottom: 10),
                                child: SmartFoodCard(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        children: [
                                          if (imgUrl != null && imgUrl.isNotEmpty)
                                            ClipRRect(
                                              borderRadius: BorderRadius.circular(10),
                                              child: Image.network(
                                                imgUrl,
                                                width: 56,
                                                height: 56,
                                                fit: BoxFit.cover,
                                                errorBuilder: (_, __, ___) => const Icon(Icons.fastfood_outlined, size: 40),
                                              ),
                                            )
                                          else
                                            const Icon(Icons.fastfood_outlined, size: 40),
                                          const SizedBox(width: 12),
                                          Expanded(
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.start,
                                              children: [
                                                Text((alt['name'] as String?) ?? 'Alternative', style: const TextStyle(fontWeight: FontWeight.bold)),
                                                Text('${alt['brand'] ?? 'Unknown'} • Grade: ${alt['nutrition_grade'] ?? 'N/A'} • NOVA: ${alt['nova_class'] ?? 'N/A'}',
                                                    style: const TextStyle(fontSize: 12)),
                                              ],
                                            ),
                                          ),
                                        ],
                                      ),
                                      const SizedBox(height: 8),
                                      if (alt['personalized_verdict'] != null)
                                        VerdictBadge(verdict: alt['personalized_verdict'] as String),
                                      const SizedBox(height: 6),
                                      ...reasons.map((r) => Text('• $r', style: const TextStyle(fontSize: 13))),
                                      if (alt['barcode'] != null) ...[
                                        const SizedBox(height: 8),
                                        Row(
                                          children: [
                                            OutlinedButton(
                                              onPressed: () => _openOrCompare(alt, compare: false),
                                              child: const Text('Analyze'),
                                            ),
                                            const SizedBox(width: 8),
                                            FilledButton.tonal(
                                              onPressed: () => _openOrCompare(alt, compare: true),
                                              child: const Text('Compare'),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ],
                                  ),
                                ),
                              );
                            }),
                          ],
                        ),
    );
  }
}
