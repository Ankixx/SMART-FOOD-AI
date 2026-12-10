import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';

class CompareProductsScreen extends StatefulWidget {
  final AppState appState;
  final List<String> initialBarcodes;

  const CompareProductsScreen({
    super.key,
    required this.appState,
    this.initialBarcodes = const [],
  });

  @override
  State<CompareProductsScreen> createState() => _CompareProductsScreenState();
}

class _CompareProductsScreenState extends State<CompareProductsScreen> {
  final _b1Ctrl = TextEditingController();
  final _b2Ctrl = TextEditingController();
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void initState() {
    super.initState();
    if (widget.initialBarcodes.isNotEmpty) _b1Ctrl.text = widget.initialBarcodes[0];
    if (widget.initialBarcodes.length > 1) _b2Ctrl.text = widget.initialBarcodes[1];
  }

  @override
  void dispose() {
    _b1Ctrl.dispose();
    _b2Ctrl.dispose();
    super.dispose();
  }

  Future<void> _compare() async {
    final b1 = _b1Ctrl.text.trim();
    final b2 = _b2Ctrl.text.trim();
    if (b1.isEmpty || b2.isEmpty) {
      setState(() => _error = 'Enter two barcodes to compare side by side.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await CustomerService(widget.appState.api).compareProducts(barcodes: [b1, b2]);
      if (mounted) setState(() => _result = res);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final products = (_result?['products'] as List?)?.whereType<Map>().toList() ?? const [];
    final notes = (_result?['comparison_notes'] as List?)?.map((e) => e.toString()).toList() ?? const [];

    return Scaffold(
      appBar: AppBar(title: const Text('Compare Products')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Side-by-Side Comparison', style: TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 10),
                TextField(
                  controller: _b1Ctrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'First Product Barcode'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _b2Ctrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Second Product Barcode'),
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _loading ? null : _compare,
                  icon: const Icon(Icons.compare_arrows_rounded),
                  label: Text(_loading ? 'Comparing...' : 'Compare Products'),
                ),
              ],
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            HealthWarningBanner(message: _error!, isDanger: true),
          ],
          if (products.isNotEmpty) ...[
            const SizedBox(height: 14),
            ...products.map((p) {
              final verdict = p['verdict']?.toString();
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text((p['name'] ?? 'Product').toString(), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                      if (verdict != null) ...[
                        const SizedBox(height: 6),
                        VerdictBadge(verdict: verdict),
                      ],
                      const SizedBox(height: 8),
                      Text('NOVA: ${p['nova_class'] ?? "Unavailable"} • Grade: ${p['nutrition_grade'] ?? "Unavailable"}'),
                      Text('Basis: ${p['nutrition_basis'] ?? "Unavailable"}'),
                    ],
                  ),
                ),
              );
            }),
            if (notes.isNotEmpty)
              SmartFoodCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Comparison Notes', style: TextStyle(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 6),
                    ...notes.map((n) => Padding(padding: const EdgeInsets.only(bottom: 4), child: Text('• $n'))),
                  ],
                ),
              ),
          ],
        ],
      ),
    );
  }
}

class AlternativesScreen extends StatefulWidget {
  final AppState appState;
  final String? productId;
  final String? barcode;
  final Map<String, dynamic>? productPayload;

  const AlternativesScreen({
    super.key,
    required this.appState,
    this.productId,
    this.barcode,
    this.productPayload,
  });

  @override
  State<AlternativesScreen> createState() => _AlternativesScreenState();
}

class _AlternativesScreenState extends State<AlternativesScreen> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _alts = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (widget.productId == null && (widget.barcode == null || widget.barcode!.isEmpty) && widget.productPayload == null) {
      setState(() {
        _loading = false;
        _error = 'Scan or select a product first to find healthier alternatives.';
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await CustomerService(widget.appState.api).getPersonalizedAlternatives(
        productId: widget.productId,
        barcode: widget.barcode,
        productPayload: widget.productPayload,
      );
      final raw = res['alternatives'] as List? ?? const [];
      if (mounted) {
        setState(() => _alts = raw.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList());
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Healthier Alternatives')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? ErrorStateView(message: _error!, onRetry: _load)
              : _alts.isEmpty
                  ? const EmptyStateView(
                      icon: Icons.eco_outlined,
                      title: 'No Verified Alternatives Found',
                      subtitle: 'No comparable healthier products were found in this category.',
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.all(16),
                      itemCount: _alts.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 10),
                      itemBuilder: (_, i) {
                        final a = _alts[i];
                        return SmartFoodCard(
                          child: ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.eco_rounded),
                            title: Text((a['name'] ?? a['product_name'] ?? 'Alternative').toString(),
                                style: const TextStyle(fontWeight: FontWeight.bold)),
                            subtitle: Text([
                              if (a['brand'] != null) a['brand'].toString(),
                              if (a['nutrition_grade'] != null) 'Grade ${a['nutrition_grade']}',
                              if (a['nova_class'] != null) 'NOVA ${a['nova_class']}',
                              if (a['reason'] != null) a['reason'].toString(),
                            ].join(' • ')),
                          ),
                        );
                      },
                    ),
    );
  }
}
