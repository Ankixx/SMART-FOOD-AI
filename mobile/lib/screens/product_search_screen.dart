import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';
import 'product_result_screen.dart';

class ProductSearchScreen extends StatefulWidget {
  final AppState appState;
  const ProductSearchScreen({super.key, required this.appState});

  @override
  State<ProductSearchScreen> createState() => _ProductSearchScreenState();
}

class _ProductSearchScreenState extends State<ProductSearchScreen> {
  final _queryCtrl = TextEditingController();
  bool _loading = false;
  String? _error;
  String? _warning;
  List<Map<String, dynamic>> _results = const [];

  @override
  void dispose() {
    _queryCtrl.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final q = _queryCtrl.text.trim();
    if (q.isEmpty) return;
    setState(() {
      _loading = true;
      _error = null;
      _warning = null;
    });
    try {
      final res = await widget.appState.api.getJson('/products/search', query: {'q': q, 'page_size': '15'});
      setState(() {
        _warning = res['warning'] as String?;
        _results = (res['products'] as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>().toList();
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Search failed. Check your connection.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openProduct(Map<String, dynamic> product) async {
    setState(() => _loading = true);
    try {
      final rec = await widget.appState.api.postJson('/recommendations/evaluate', {
        'product_payload': product,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
      });
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ProductResultScreen(
            appState: widget.appState,
            product: product,
            recommendation: rec,
          ),
        ),
      );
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
    return Scaffold(
      appBar: AppBar(title: const Text('Product Search')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _queryCtrl,
                    onSubmitted: (_) => _search(),
                    decoration: const InputDecoration(
                      labelText: 'Search product name or brand',
                      prefixIcon: Icon(Icons.search),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed: _loading ? null : _search,
                  style: FilledButton.styleFrom(minimumSize: const Size(84, 52)),
                  child: const Text('Search'),
                ),
              ],
            ),
            if (_warning != null) ...[
              const SizedBox(height: 8),
              Text(_warning!, style: const TextStyle(color: Color(0xFFD97706), fontSize: 12)),
            ],
            const SizedBox(height: 12),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _error != null
                      ? ErrorStateView(message: _error!, onRetry: _search)
                      : _results.isEmpty
                          ? const EmptyStateView(
                              icon: Icons.search_rounded,
                              title: 'Search Packaged Foods',
                              subtitle: 'Enter a product name or brand to retrieve cached and Open Food Facts records.',
                            )
                          : ListView.separated(
                              itemCount: _results.length,
                              separatorBuilder: (_, __) => const SizedBox(height: 8),
                              itemBuilder: (ctx, i) {
                                final item = _results[i];
                                return SmartFoodCard(
                                  onTap: () => _openProduct(item),
                                  child: Row(
                                    children: [
                                      const Icon(Icons.inventory_2_outlined),
                                      const SizedBox(width: 12),
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment: CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              (item['name'] as String?) ?? 'Unnamed Product',
                                              style: const TextStyle(fontWeight: FontWeight.bold),
                                            ),
                                            Text(
                                              '${item['brand'] ?? 'Unknown brand'} • ${item['quantity_text'] ?? 'Qty unavailable'}',
                                              style: const TextStyle(fontSize: 12),
                                            ),
                                          ],
                                        ),
                                      ),
                                      const Icon(Icons.chevron_right),
                                    ],
                                  ),
                                );
                              },
                            ),
            ),
          ],
        ),
      ),
    );
  }
}
