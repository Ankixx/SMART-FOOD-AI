import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/copilot_controller.dart';
import '../models/food_models.dart';
import '../services/food_service.dart';
import '../widgets/common_widgets.dart';
import 'analysis_result_screen.dart';
import 'wellness_screens.dart';

enum ScanMode { image, barcode, manual, search }

class ScanHubScreen extends StatefulWidget {
  final AppState appState;
  final CopilotController? copilot;
  final ScanMode initialMode;
  final ImageSource? autoPickSource;

  const ScanHubScreen({
    super.key,
    required this.appState,
    this.copilot,
    this.initialMode = ScanMode.image,
    this.autoPickSource,
  });

  @override
  State<ScanHubScreen> createState() => _ScanHubScreenState();
}

class _ScanHubScreenState extends State<ScanHubScreen> {
  late ScanMode _mode;
  final _picker = ImagePicker();

  bool _loading = false;
  String? _error;

  // Image capture / gallery state
  XFile? _selectedImage;
  final _imageProductNameCtrl = TextEditingController();
  final _imageBarcodeCtrl = TextEditingController();

  // Barcode state
  final _barcodeCtrl = TextEditingController();
  bool _scannerActive = false;

  // Manual entry state
  final _manualNameCtrl = TextEditingController();
  final _manualBrandCtrl = TextEditingController();
  final _manualBarcodeCtrl = TextEditingController();
  final _manualIngredientsCtrl = TextEditingController();
  final _manualNutritionCtrl = TextEditingController();

  // Search state
  final _searchCtrl = TextEditingController();
  List<ProductSearchItem> _searchResults = const [];
  bool _searched = false;

  @override
  void initState() {
    super.initState();
    _mode = widget.initialMode;
    if (widget.autoPickSource != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _pickImage(widget.autoPickSource!);
      });
    }
  }

  FoodService get _foodService => FoodService(
        widget.appState.api,
        familyProfileId: widget.appState.selectedFamilyProfileId,
      );

  @override
  void dispose() {
    _imageProductNameCtrl.dispose();
    _imageBarcodeCtrl.dispose();
    _barcodeCtrl.dispose();
    _manualNameCtrl.dispose();
    _manualBrandCtrl.dispose();
    _manualBarcodeCtrl.dispose();
    _manualIngredientsCtrl.dispose();
    _manualNutritionCtrl.dispose();
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickImage(ImageSource source) async {
    setState(() => _error = null);
    try {
      final picked = await _picker.pickImage(
          source: source, imageQuality: 85, maxWidth: 1800);
      if (picked != null && mounted) {
        setState(() => _selectedImage = picked);
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error =
            'Could not access ${source == ImageSource.camera ? "camera" : "gallery"}: $e');
      }
    }
  }

  Future<void> _submitImage() async {
    if (_selectedImage == null) {
      setState(
          () => _error = 'Please capture or select a food label image first.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await _foodService.analyzeLabelImage(
        filePath: _selectedImage!.path,
        productName: _imageProductNameCtrl.text,
        barcode: _imageBarcodeCtrl.text,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => AnalysisResultScreen(
              data: result, appState: widget.appState, copilot: widget.copilot),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _lookupBarcode(String code) async {
    final trimmed = code.trim();
    if (trimmed.isEmpty) {
      setState(() => _error = 'Enter or scan a barcode.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
      _scannerActive = false;
    });
    try {
      final result = await _foodService.lookupBarcode(trimmed);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => AnalysisResultScreen(
              data: result, appState: widget.appState, copilot: widget.copilot),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _error = e.statusCode == 404
              ? '${e.message} Switch to Label Image or Manual Entry below.'
              : e.message;
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submitManual() async {
    final name = _manualNameCtrl.text.trim();
    final ingredients = _manualIngredientsCtrl.text.trim();
    final nutrition = _manualNutritionCtrl.text.trim();
    if (ingredients.isEmpty && nutrition.isEmpty) {
      setState(() =>
          _error = 'Enter ingredients text or nutrition text to analyze.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final FoodAnalysisViewData result;
      if (name.isNotEmpty) {
        result = await _foodService.saveManualProduct(
          name: name,
          brand: _manualBrandCtrl.text,
          barcode: _manualBarcodeCtrl.text,
          ingredientsText: ingredients,
          nutritionText: nutrition,
        );
      } else {
        result = await _foodService.analyzeLabelText(
          ingredientsText: ingredients,
          nutritionText: nutrition,
        );
      }
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => AnalysisResultScreen(
              data: result, appState: widget.appState, copilot: widget.copilot),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _runSearch() async {
    final q = _searchCtrl.text.trim();
    if (q.isEmpty) {
      setState(
          () => _error = 'Enter a product name, brand, or category to search.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
      _searched = true;
    });
    try {
      final results = await _foodService.searchProducts(q);
      if (mounted) setState(() => _searchResults = results);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openSearchItem(ProductSearchItem item) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await _foodService.evaluateCatalogItem(item);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => AnalysisResultScreen(
              data: result, appState: widget.appState, copilot: widget.copilot),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: SegmentedButton<ScanMode>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(
                  value: ScanMode.image,
                  icon: Icon(Icons.camera_alt_outlined),
                  label: Text('Label', maxLines: 1, softWrap: false)),
              ButtonSegment(
                  value: ScanMode.barcode,
                  icon: Icon(Icons.qr_code_scanner),
                  label: Text('Barcode', maxLines: 1, softWrap: false)),
              ButtonSegment(
                  value: ScanMode.manual,
                  icon: Icon(Icons.edit_note),
                  label: Text('Manual', maxLines: 1, softWrap: false)),
              ButtonSegment(
                  value: ScanMode.search,
                  icon: Icon(Icons.search),
                  label: Text('Search', maxLines: 1, softWrap: false)),
            ],
            selected: {_mode},
            onSelectionChanged: (s) => setState(() {
              _mode = s.first;
              _error = null;
              _scannerActive = false;
            }),
          ),
        ),
        const SizedBox(height: 14),
        if (_error != null) ...[
          SmartFoodCard(
            child: Row(
              children: [
                Icon(Icons.error_outline,
                    color: Theme.of(context).colorScheme.error),
                const SizedBox(width: 10),
                Expanded(
                    child: Text(_error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error))),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        if (_loading) ...[
          const LinearProgressIndicator(),
          const SizedBox(height: 12),
          Text(_mode == ScanMode.image
              ? 'Uploading image and reading the label...'
              : 'Please wait...'),
          const SizedBox(height: 8),
        ],
        if (_mode == ScanMode.image) _buildImageSection(),
        if (_mode == ScanMode.barcode) _buildBarcodeSection(),
        if (_mode == ScanMode.manual) _buildManualSection(),
        if (_mode == ScanMode.search) _buildSearchSection(),
        const SizedBox(height: 14),
        SmartFoodCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Medicine Information',
                  style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  OutlinedButton.icon(
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute(
                          builder: (_) =>
                              MedicineScannerScreen(appState: widget.appState)),
                    ),
                    icon: const Icon(Icons.medication_outlined, size: 18),
                    label: const Text('Medicine Scanner'),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 80),
      ],
    );
  }

  Widget _buildImageSection() {
    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Food Label Image Analysis',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          const Text(
            'Tip: For curved tubs or small print, take a close-up of the Ingredients list or Nutrition Table, or capture Mfg/Expiry dates separately if needed.',
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed:
                      _loading ? null : () => _pickImage(ImageSource.camera),
                  icon: const Icon(Icons.camera_alt),
                  label: const Text('Camera'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed:
                      _loading ? null : () => _pickImage(ImageSource.gallery),
                  icon: const Icon(Icons.photo_library_outlined),
                  label: const Text('Gallery'),
                ),
              ),
            ],
          ),
          if (_selectedImage != null) ...[
            const SizedBox(height: 14),
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Image.file(
                File(_selectedImage!.path),
                height: 220,
                fit: BoxFit.cover,
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _imageProductNameCtrl,
              decoration: const InputDecoration(
                labelText: 'Product name (optional)',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _imageBarcodeCtrl,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Barcode (optional — fuses with product database)',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: _loading ? null : _submitImage,
              icon: const Icon(Icons.analytics_outlined),
              label: Text(
                _loading
                    ? 'Analyzing...'
                    : _error != null
                        ? 'Retry Label Analysis'
                        : 'Analyze Label Image',
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildBarcodeSection() {
    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Barcode Lookup',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          FilledButton.icon(
            onPressed: _loading
                ? null
                : () => setState(() => _scannerActive = !_scannerActive),
            icon: Icon(_scannerActive ? Icons.close : Icons.qr_code_scanner),
            label: Text(_scannerActive
                ? 'Close Camera Scanner'
                : 'Open Camera Barcode Scanner'),
          ),
          if (_scannerActive) ...[
            const SizedBox(height: 12),
            SizedBox(
              height: 240,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: MobileScanner(
                  onDetect: (capture) {
                    final code = capture.barcodes.firstOrNull?.rawValue;
                    if (code != null && code.isNotEmpty && !_loading) {
                      _barcodeCtrl.text = code;
                      _lookupBarcode(code);
                    }
                  },
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          TextField(
            controller: _barcodeCtrl,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
              labelText: 'Or enter barcode manually (EAN-13 / UPC)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed:
                _loading ? null : () => _lookupBarcode(_barcodeCtrl.text),
            icon: const Icon(Icons.search),
            label: const Text('Look Up Barcode'),
          ),
        ],
      ),
    );
  }

  Widget _buildManualSection() {
    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Manual Food Label Entry',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 10),
          TextField(
            controller: _manualNameCtrl,
            decoration: const InputDecoration(
              labelText: 'Product name (optional for quick text analysis)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _manualBrandCtrl,
            decoration: const InputDecoration(
              labelText: 'Brand (optional)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _manualBarcodeCtrl,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
              labelText: 'Barcode (optional)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _manualIngredientsCtrl,
            maxLines: 3,
            decoration: const InputDecoration(
              labelText: 'Ingredients text',
              hintText: 'e.g., Whole wheat flour, sugar, palm oil, INS 322...',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _manualNutritionCtrl,
            maxLines: 3,
            decoration: const InputDecoration(
              labelText: 'Nutrition facts text (per 100g)',
              hintText:
                  'e.g., Energy 420 kcal, Sugar 18g, Sodium 320mg, Protein 7g',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: _loading ? null : _submitManual,
            icon: const Icon(Icons.check_circle_outline),
            label: Text(_loading ? 'Analyzing...' : 'Analyze Food Label'),
          ),
        ],
      ),
    );
  }

  Widget _buildSearchSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SmartFoodCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Search Food Products',
                  style: Theme.of(context)
                      .textTheme
                      .titleMedium
                      ?.copyWith(fontWeight: FontWeight.bold)),
              const SizedBox(height: 10),
              TextField(
                controller: _searchCtrl,
                textInputAction: TextInputAction.search,
                onSubmitted: (_) => _runSearch(),
                decoration: const InputDecoration(
                  labelText: 'Product name, brand, or category',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.search),
                ),
              ),
              const SizedBox(height: 10),
              FilledButton(
                onPressed: _loading ? null : _runSearch,
                child: const Text('Search'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (_searched && !_loading && _searchResults.isEmpty)
          const EmptyStateView(
            icon: Icons.search_off,
            title: 'No Matching Products',
            subtitle: 'Try another keyword, or scan the food label directly.',
          )
        else
          ..._searchResults.map(
            (item) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: SmartFoodCard(
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.fastfood_outlined),
                  title: Text(item.name,
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                  subtitle: Text([
                    if (item.brand != null && item.brand!.isNotEmpty)
                      item.brand!,
                    if (item.quantityText != null &&
                        item.quantityText!.isNotEmpty)
                      item.quantityText!,
                    item.source,
                  ].join(' • ')),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: _loading ? null : () => _openSearchItem(item),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class ScanFlowPage extends StatelessWidget {
  final AppState appState;
  final ScanMode initialMode;
  final ImageSource? autoPickSource;
  final String title;

  const ScanFlowPage({
    super.key,
    required this.appState,
    required this.initialMode,
    required this.title,
    this.autoPickSource,
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: ScanHubScreen(
        appState: appState,
        initialMode: initialMode,
        autoPickSource: autoPickSource,
      ),
    );
  }
}
