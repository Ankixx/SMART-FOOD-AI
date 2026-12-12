import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';
import 'product_comparison_screen.dart';

class CompareProductsScreen extends StatelessWidget {
  final AppState appState;
  final List<String> initialBarcodes;

  const CompareProductsScreen({
    super.key,
    required this.appState,
    this.initialBarcodes = const [],
  });

  @override
  Widget build(BuildContext context) {
    return ProductComparisonScreen(
      appState: appState,
      initialBarcodes: initialBarcodes,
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
