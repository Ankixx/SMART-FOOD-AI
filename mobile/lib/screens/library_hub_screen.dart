import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';
import 'complaint_form_screen.dart';
import 'product_comparison_screen.dart';

enum LibrarySection { saved, grocery, reports, complaints }

class LibraryHubScreen extends StatefulWidget {
  final AppState appState;
  final LibrarySection initialSection;

  const LibraryHubScreen({
    super.key,
    required this.appState,
    this.initialSection = LibrarySection.saved,
  });

  @override
  State<LibraryHubScreen> createState() => _LibraryHubScreenState();
}

class _LibraryHubScreenState extends State<LibraryHubScreen> {
  late final CustomerService _service;
  late LibrarySection _section;
  bool _loading = true;
  String? _error;

  List<SavedProductItem> _saved = const [];
  List<GroceryListModel> _groceryLists = const [];
  List<SavedReportItem> _reports = const [];
  List<ComplaintItem> _complaints = const [];

  @override
  void initState() {
    super.initState();
    _service = CustomerService(widget.appState.api);
    _section = widget.initialSection;
    _loadCurrentSection();
  }

  Future<void> _loadCurrentSection() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      switch (_section) {
        case LibrarySection.saved:
          _saved = await _service.getSavedProducts();
          break;
        case LibrarySection.grocery:
          _groceryLists = await _service.getGroceryLists();
          break;
        case LibrarySection.reports:
          _reports = await _service.getReports();
          break;
        case LibrarySection.complaints:
          _complaints = await _service.getComplaints();
          break;
      }
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  // --- Saved Products actions ---
  Future<void> _editSavedNotes(SavedProductItem item) async {
    final ctrl = TextEditingController(text: item.notes ?? '');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Notes — ${item.productName}'),
        content: TextField(
          controller: ctrl,
          maxLines: 3,
          maxLength: 2000,
          decoration: const InputDecoration(labelText: 'Personal notes', border: OutlineInputBorder()),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true) {
      try {
        await _service.updateSavedProductNotes(
          savedId: item.id,
          notes: ctrl.text.trim().isEmpty ? null : ctrl.text.trim(),
        );
        await _loadCurrentSection();
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  Future<void> _removeSaved(SavedProductItem item) async {
    try {
      await _service.deleteSavedProduct(item.id);
      await _loadCurrentSection();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  // --- Grocery Lists actions ---
  Future<void> _createGroceryList() async {
    final ctrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Grocery List'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(labelText: 'List name (e.g. Weekly Groceries)', border: OutlineInputBorder()),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create')),
        ],
      ),
    );
    if (ok == true && ctrl.text.trim().isNotEmpty) {
      try {
        await _service.createGroceryList(ctrl.text.trim());
        await _loadCurrentSection();
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  Future<void> _deleteGroceryList(GroceryListModel list) async {
    try {
      await _service.deleteGroceryList(list.id);
      await _loadCurrentSection();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _openGroceryList(GroceryListModel list) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => GroceryListDetailPage(service: _service, listId: list.id),
      ),
    );
    await _loadCurrentSection();
  }

  // --- Reports actions ---
  Future<void> _downloadAndShareReport(SavedReportItem report) async {
    try {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Downloading ${report.reportCode}.pdf...')),
      );
      final file = await _service.downloadReportPdf(reportId: report.id, reportCode: report.reportCode);
      if (!mounted) return;
      await Share.shareXFiles([XFile(file.path)], text: 'SmartFood AI Report: ${report.productName}');
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _deleteReport(SavedReportItem report) async {
    try {
      await _service.deleteReport(report.id);
      await _loadCurrentSection();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  // --- Complaints actions ---
  Future<void> _openComplaintForm() async {
    final created = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => ComplaintFormScreen(appState: widget.appState)),
    );
    if (created == true) {
      await _loadCurrentSection();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 6),
          child: SegmentedButton<LibrarySection>(
            segments: const [
              ButtonSegment(value: LibrarySection.saved, label: Text('Saved')),
              ButtonSegment(value: LibrarySection.grocery, label: Text('Grocery')),
              ButtonSegment(value: LibrarySection.reports, label: Text('Reports')),
              ButtonSegment(value: LibrarySection.complaints, label: Text('Issues')),
            ],
            selected: {_section},
            onSelectionChanged: (s) {
              setState(() => _section = s.first);
              _loadCurrentSection();
            },
          ),
        ),
        Expanded(child: _buildBody()),
      ],
    );
  }

  Widget _buildBody() {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(_error!, textAlign: TextAlign.center),
              const SizedBox(height: 10),
              FilledButton(onPressed: _loadCurrentSection, child: const Text('Retry')),
            ],
          ),
        ),
      );
    }

    switch (_section) {
      case LibrarySection.saved:
        return _buildSavedList();
      case LibrarySection.grocery:
        return _buildGroceryLists();
      case LibrarySection.reports:
        return _buildReportsList();
      case LibrarySection.complaints:
        return _buildComplaintsList();
    }
  }

  Widget _buildSavedList() {
    if (_saved.isEmpty) {
      return const EmptyStateView(
        icon: Icons.bookmark_border,
        title: 'No Saved Products',
        subtitle: 'Save any analyzed product to track it and add personal notes.',
      );
    }
    return RefreshIndicator(
      onRefresh: _loadCurrentSection,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _saved.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (_, i) {
          final item = _saved[i];
          return SmartFoodCard(
            child: ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(item.productName, style: const TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text([
                if (item.brand != null && item.brand!.isNotEmpty) item.brand!,
                if (item.notes != null && item.notes!.isNotEmpty) 'Note: ${item.notes}',
              ].join('\n')),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  IconButton(
                    tooltip: 'Compare this product',
                    icon: const Icon(Icons.compare_arrows_rounded),
                    onPressed: item.productId.trim().isEmpty
                        ? null
                        : () => Navigator.of(context).push(
                              MaterialPageRoute(
                                builder: (_) => ProductComparisonScreen(
                                  appState: widget.appState,
                                  initialProductIds: [item.productId],
                                ),
                              ),
                            ),
                  ),
                  IconButton(icon: const Icon(Icons.edit_note), onPressed: () => _editSavedNotes(item)),
                  IconButton(icon: const Icon(Icons.delete_outline), onPressed: () => _removeSaved(item)),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildGroceryLists() {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              FilledButton.icon(
                onPressed: _createGroceryList,
                icon: const Icon(Icons.add),
                label: const Text('New List'),
              ),
            ],
          ),
        ),
        Expanded(
          child: _groceryLists.isEmpty
              ? const EmptyStateView(
                  icon: Icons.shopping_cart_outlined,
                  title: 'No Grocery Lists',
                  subtitle: 'Create a grocery list to track items and manual INR prices.',
                )
              : RefreshIndicator(
                  onRefresh: _loadCurrentSection,
                  child: ListView.separated(
                    padding: const EdgeInsets.all(16),
                    itemCount: _groceryLists.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (_, i) {
                      final gl = _groceryLists[i];
                      final subtotalText = gl.availablePriceSubtotal != null
                          ? 'Subtotal: ${gl.currency ?? "INR"} ${gl.availablePriceSubtotal}'
                          : 'Subtotal: Unavailable (no priced items)';
                      return SmartFoodCard(
                        child: ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text(gl.name, style: const TextStyle(fontWeight: FontWeight.bold)),
                          subtitle: Text('${gl.checkedItems}/${gl.totalItems} checked • $subtotalText'),
                          trailing: IconButton(
                            icon: const Icon(Icons.delete_outline),
                            onPressed: () => _deleteGroceryList(gl),
                          ),
                          onTap: () => _openGroceryList(gl),
                        ),
                      );
                    },
                  ),
                ),
        ),
      ],
    );
  }

  Widget _buildReportsList() {
    if (_reports.isEmpty) {
      return const EmptyStateView(
        icon: Icons.picture_as_pdf_outlined,
        title: 'No PDF Reports Yet',
        subtitle: 'Generate a PDF report from any Food Analysis Result screen.',
      );
    }
    return RefreshIndicator(
      onRefresh: _loadCurrentSection,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _reports.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (_, i) {
          final r = _reports[i];
          return SmartFoodCard(
            child: ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.picture_as_pdf),
              title: Text(r.productName, style: const TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text('${r.reportCode} • ${r.language.toUpperCase()}'),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  IconButton(
                    icon: const Icon(Icons.download_outlined),
                    tooltip: 'Download & Share PDF',
                    onPressed: () => _downloadAndShareReport(r),
                  ),
                  IconButton(
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => _deleteReport(r),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildComplaintsList() {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Expanded(
                child: Text(
                  'Internal SmartFood AI records only (not sent to government authorities).',
                  style: TextStyle(fontSize: 12),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton.icon(
                onPressed: _openComplaintForm,
                icon: const Icon(Icons.report_problem_outlined),
                label: const Text('Report'),
              ),
            ],
          ),
        ),
        Expanded(
          child: _complaints.isEmpty
              ? const EmptyStateView(
                  icon: Icons.assignment_outlined,
                  title: 'No Complaints Recorded',
                  subtitle: 'Report mislabeling or food quality issues to keep an internal ticket record.',
                )
              : RefreshIndicator(
                  onRefresh: _loadCurrentSection,
                  child: ListView.separated(
                    padding: const EdgeInsets.all(16),
                    itemCount: _complaints.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (_, i) {
                      final c = _complaints[i];
                      return SmartFoodCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(c.ticketCode, style: const TextStyle(fontWeight: FontWeight.bold)),
                                Chip(label: Text(c.status)),
                              ],
                            ),
                            if (c.productName != null && c.productName!.isNotEmpty)
                              Text(c.productName!, style: const TextStyle(fontWeight: FontWeight.w600)),
                            const SizedBox(height: 4),
                            Text(c.description, maxLines: 2, overflow: TextOverflow.ellipsis),
                            const SizedBox(height: 4),
                            Text(
                              'Evidence files: ${c.evidencePaths.length}',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
        ),
      ],
    );
  }
}

class GroceryListDetailPage extends StatefulWidget {
  final CustomerService service;
  final String listId;

  const GroceryListDetailPage({super.key, required this.service, required this.listId});

  @override
  State<GroceryListDetailPage> createState() => _GroceryListDetailPageState();
}

class _GroceryListDetailPageState extends State<GroceryListDetailPage> {
  bool _loading = true;
  String? _error;
  GroceryListModel? _list;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      _list = await widget.service.getGroceryListDetail(widget.listId);
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _addItemDialog() async {
    final nameCtrl = TextEditingController();
    final qtyCtrl = TextEditingController();
    final countCtrl = TextEditingController(text: '1');
    final priceCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Add Grocery Item'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Item Name *')),
              TextField(controller: qtyCtrl, decoration: const InputDecoration(labelText: 'Pack / Weight (e.g. 500 g)')),
              TextField(controller: countCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Count')),
              TextField(controller: priceCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Manual Unit Price (INR, optional)')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Add')),
        ],
      ),
    );
    if (ok == true && nameCtrl.text.trim().isNotEmpty) {
      try {
        await widget.service.addGroceryItem(
          listId: widget.listId,
          customName: nameCtrl.text.trim(),
          quantity: qtyCtrl.text.trim(),
          quantityCount: double.tryParse(countCtrl.text.trim()) ?? 1.0,
          unitPrice: priceCtrl.text.trim(),
        );
        await _load();
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  Future<void> _editItemDialog(GroceryItemModel item) async {
    final qtyCtrl = TextEditingController(text: item.quantity ?? '');
    final countCtrl = TextEditingController(text: item.quantityCount.toString());
    final priceCtrl = TextEditingController(text: item.unitPrice ?? '');

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Edit ${item.customName}'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: qtyCtrl, decoration: const InputDecoration(labelText: 'Pack / Weight')),
            TextField(controller: countCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Count')),
            TextField(controller: priceCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Manual Unit Price (INR, blank = unavailable)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true) {
      try {
        final rawPrice = priceCtrl.text.trim();
        await widget.service.updateGroceryItem(
          listId: widget.listId,
          itemId: item.id,
          quantity: qtyCtrl.text.trim(),
          quantityCount: double.tryParse(countCtrl.text.trim()),
          unitPrice: rawPrice.isEmpty ? null : rawPrice,
          clearPrice: rawPrice.isEmpty,
        );
        await _load();
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final list = _list;
    return Scaffold(
      appBar: AppBar(title: Text(list?.name ?? 'Grocery List')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _addItemDialog,
        icon: const Icon(Icons.add),
        label: const Text('Add Item'),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : list == null
                  ? const SizedBox.shrink()
                  : Column(
                      children: [
                        Padding(
                          padding: const EdgeInsets.all(16),
                          child: SmartFoodCard(
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text('${list.checkedItems}/${list.totalItems} checked'),
                                Text(
                                  list.availablePriceSubtotal != null
                                      ? 'Subtotal: ${list.currency ?? "INR"} ${list.availablePriceSubtotal}'
                                      : 'Subtotal: Unavailable',
                                  style: const TextStyle(fontWeight: FontWeight.bold),
                                ),
                              ],
                            ),
                          ),
                        ),
                        Expanded(
                          child: list.items.isEmpty
                              ? const EmptyStateView(
                                  icon: Icons.shopping_bag_outlined,
                                  title: 'List is Empty',
                                  subtitle: 'Tap Add Item to add products or custom groceries.',
                                )
                              : ListView.builder(
                                  padding: const EdgeInsets.symmetric(horizontal: 16),
                                  itemCount: list.items.length,
                                  itemBuilder: (_, i) {
                                    final item = list.items[i];
                                    final priceLabel = item.unitPrice != null
                                        ? '${item.currency} ${item.unitPrice} (manual) • Total: ${item.lineTotal ?? item.unitPrice}'
                                        : 'Price unavailable';
                                    return CheckboxListTile(
                                      value: item.isChecked,
                                      onChanged: (v) async {
                                        if (v == null) return;
                                        await widget.service.updateGroceryItem(
                                          listId: widget.listId,
                                          itemId: item.id,
                                          isChecked: v,
                                        );
                                        await _load();
                                      },
                                      title: Text(
                                        item.customName,
                                        style: TextStyle(
                                          decoration: item.isChecked ? TextDecoration.lineThrough : null,
                                        ),
                                      ),
                                      subtitle: Text(
                                        'Qty: ${item.quantity ?? item.quantityCount} • $priceLabel',
                                      ),
                                      secondary: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          IconButton(
                                            icon: const Icon(Icons.edit_outlined),
                                            onPressed: () => _editItemDialog(item),
                                          ),
                                          IconButton(
                                            icon: const Icon(Icons.delete_outline),
                                            onPressed: () async {
                                              await widget.service.deleteGroceryItem(
                                                listId: widget.listId,
                                                itemId: item.id,
                                              );
                                              await _load();
                                            },
                                          ),
                                        ],
                                      ),
                                    );
                                  },
                                ),
                        ),
                      ],
                    ),
    );
  }
}
