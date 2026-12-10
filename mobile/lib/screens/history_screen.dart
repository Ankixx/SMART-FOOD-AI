import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/copilot_controller.dart';
import '../core/theme.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';

class HistoryScreen extends StatefulWidget {
  final AppState appState;
  final CopilotController? copilot;

  const HistoryScreen({super.key, required this.appState, this.copilot});

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late final CustomerService _service;
  final _searchCtrl = TextEditingController();
  bool _loading = true;
  String? _error;
  String _verdictFilter = 'ALL';
  List<ScanHistoryItem> _items = const [];
  ScanInsightsModel? _insights;

  @override
  void initState() {
    super.initState();
    _service = CustomerService(widget.appState.api);
    _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        _service.getHistory(),
        _service.getInsights(),
      ]);
      if (!mounted) return;
      setState(() {
        _items = results[0] as List<ScanHistoryItem>;
        _insights = results[1] as ScanInsightsModel;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _deleteScan(ScanHistoryItem item) async {
    try {
      await _service.deleteScanHistory(item.scanId);
      await _load();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _openDetail(ScanHistoryItem item) async {
    try {
      final detail = await _service.getHistoryDetail(item.scanId);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => _HistoryDetailPage(
            detail: detail,
            copilot: widget.copilot,
          ),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  List<ScanHistoryItem> get _filteredItems {
    final q = _searchCtrl.text.trim().toLowerCase();
    return _items.where((item) {
      if (_verdictFilter != 'ALL' && item.verdict != _verdictFilter) {
        return false;
      }
      if (q.isNotEmpty) {
        final name = (item.productName ?? '').toLowerCase();
        final barcode = (item.barcode ?? '').toLowerCase();
        if (!name.contains(q) && !barcode.contains(q)) return false;
      }
      return true;
    }).toList();
  }

  String _formatDate(String iso) {
    final dt = DateTime.tryParse(iso)?.toLocal();
    if (dt == null) return iso;
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')} '
        '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return ErrorStateView(message: _error!, onRetry: _load);

    final filtered = _filteredItems;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
        children: [
          if (_insights != null) ...[
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Scan Insights', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: [
                      StatusPill(label: '7d: ${_insights!.weeklyScans}', color: SmartFoodTheme.primaryEmerald),
                      StatusPill(label: '30d: ${_insights!.monthlyScans}', color: SmartFoodTheme.secondaryTeal),
                      StatusPill(label: 'Suitable: ${_insights!.suitableCount}', color: SmartFoodTheme.successGreen),
                      StatusPill(label: 'Caution: ${_insights!.cautionCount}', color: SmartFoodTheme.warningAmber),
                      StatusPill(label: 'Verify: ${_insights!.verifyCount}', color: SmartFoodTheme.infoBlue),
                      StatusPill(label: 'Avoid: ${_insights!.avoidCount}', color: SmartFoodTheme.dangerRed),
                    ],
                  ),
                  if (_insights!.topFlaggedAdditives.isNotEmpty || _insights!.topAllergens.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(
                      [
                        if (_insights!.topFlaggedAdditives.isNotEmpty)
                          'Top additives: ${_insights!.topFlaggedAdditives.map((e) => '${e['name']} (${e['count']})').join(', ')}',
                        if (_insights!.topAllergens.isNotEmpty)
                          'Top allergens: ${_insights!.topAllergens.map((e) => '${e['name']} (${e['count']})').join(', ')}',
                      ].join(' • '),
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(color: SmartFoodTheme.secondaryText),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],

          TextField(
            controller: _searchCtrl,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(
              hintText: 'Search scanned products or barcodes...',
              prefixIcon: Icon(Icons.search),
              isDense: true,
            ),
          ),
          const SizedBox(height: 10),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final entry in const [
                  ('ALL', 'All'),
                  ('BUY — CONDITIONAL CHOICE', 'Suitable'),
                  ('BUY WITH CAUTION', 'Caution'),
                  ('VERIFY BEFORE BUYING', 'Verify'),
                  ('AVOID BUYING', 'Avoid'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(entry.$2),
                      selected: _verdictFilter == entry.$1,
                      onSelected: (_) => setState(() => _verdictFilter = entry.$1),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          if (filtered.isEmpty)
            const EmptyStateView(
              icon: Icons.history,
              title: 'No Matching Scan Records',
              subtitle: 'Scan a food label or adjust your search/filters.',
            )
          else
            ...filtered.map(
              (item) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SmartFoodCard(
                  onTap: () => _openDetail(item),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              item.productName ?? 'Analyzed Product',
                              style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                            ),
                          ),
                          if (widget.copilot != null)
                            IconButton(
                              tooltip: 'Ask Copilot',
                              icon: const Icon(Icons.auto_awesome_rounded, size: 19),
                              onPressed: () => widget.copilot!.open(
                                withContext: CopilotContext(
                                  productName: item.productName,
                                  productId: item.productId,
                                  barcode: item.barcode,
                                  scanId: item.scanId,
                                ),
                              ),
                            ),
                          IconButton(
                            tooltip: 'Delete scan',
                            icon: const Icon(Icons.delete_outline, size: 20),
                            onPressed: () => _deleteScan(item),
                          ),
                        ],
                      ),
                      Text(
                        '${_formatDate(item.createdAt)} • Source: ${item.sourceType}',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(color: SmartFoodTheme.secondaryText),
                      ),
                      if (item.verdict != null) ...[
                        const SizedBox(height: 8),
                        VerdictBadge(verdict: item.verdict!),
                      ],
                      if (item.explanation != null && item.explanation!.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(item.explanation!, maxLines: 2, overflow: TextOverflow.ellipsis),
                      ],
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _HistoryDetailPage extends StatelessWidget {
  final ScanHistoryDetail detail;
  final CopilotController? copilot;

  const _HistoryDetailPage({required this.detail, this.copilot});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(detail.productName ?? 'Scan Detail'),
        actions: [
          if (copilot != null)
            IconButton(
              tooltip: 'Ask SmartFood Copilot',
              icon: const Icon(Icons.auto_awesome_rounded),
              onPressed: () => copilot!.open(
                withContext: CopilotContext(
                  productName: detail.productName,
                  productId: detail.productId,
                  scanId: detail.scanId,
                ),
              ),
            ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  detail.productName ?? 'Analyzed Product',
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 8),
                if (detail.verdict != null) VerdictBadge(verdict: detail.verdict!),
                if (detail.explanation != null && detail.explanation!.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Text(detail.explanation!),
                ],
                if (detail.mainReasons.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  const Text('Key Concerns:', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  ...detail.mainReasons.map((r) => Text('• $r')),
                ],
                if (detail.missingInformation.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  const Text('Missing Information:', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  ...detail.missingInformation.map((m) => Text('• $m')),
                ],
                if (detail.suggestedNextAction != null && detail.suggestedNextAction!.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text('Next Action: ${detail.suggestedNextAction!}', style: const TextStyle(fontWeight: FontWeight.w600)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
