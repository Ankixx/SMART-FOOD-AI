import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import 'product_result_screen.dart';

class LabelScannerScreen extends StatefulWidget {
  final AppState appState;
  final String? initialBarcode;
  final bool startWithGallery;
  final bool startManualMode;
  final void Function(Map<String, dynamic> product)? onComparisonProduct;

  const LabelScannerScreen({
    super.key,
    required this.appState,
    this.initialBarcode,
    this.startWithGallery = false,
    this.startManualMode = false,
    this.onComparisonProduct,
  });

  @override
  State<LabelScannerScreen> createState() => _LabelScannerScreenState();
}

class _LabelScannerScreenState extends State<LabelScannerScreen> {
  final _picker = ImagePicker();
  final _nameCtrl = TextEditingController();
  final _barcodeCtrl = TextEditingController();
  final _ingCtrl = TextEditingController();
  final _nutrCtrl = TextEditingController();

  File? _selectedImage;
  bool _visionConsent = false;
  bool _frontPackaging = false;
  bool _loading = false;
  String? _rawOcrPreserved;
  Map<String, dynamic>? _frontPackagingResult;
  String? _error;

  @override
  void initState() {
    super.initState();
    _barcodeCtrl.text = widget.initialBarcode ?? '';
    if (widget.startWithGallery) {
      WidgetsBinding.instance
          .addPostFrameCallback((_) => _pickImage(ImageSource.gallery));
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _barcodeCtrl.dispose();
    _ingCtrl.dispose();
    _nutrCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickImage(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(
          source: source, imageQuality: 90, maxWidth: 1800);
      if (picked != null && mounted) {
        setState(() {
          _selectedImage = File(picked.path);
          _frontPackagingResult = null;
          _rawOcrPreserved = null;
          _nameCtrl.clear();
          _ingCtrl.clear();
          _nutrCtrl.clear();
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to access camera or gallery.');
      }
    }
  }

  Future<void> _runOcrUpload() async {
    if (_selectedImage == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final fields = <String, String>{
        'vision_consent': _visionConsent ? 'true' : 'false',
        'image_mode': _frontPackaging ? 'front_packaging' : 'back_label',
      };
      if (_barcodeCtrl.text.trim().isNotEmpty) {
        fields['barcode'] = _barcodeCtrl.text.trim();
      }
      final fused = await widget.appState.api.postMultipart(
        '/products/fuse-image',
        filePath: _selectedImage!.path,
        fields: fields,
      );
      final ocrSummary = fused['ocr_summary'] as Map<String, dynamic>?;
      final rawText = (ocrSummary?['raw_text'] as String?) ?? '';
      final front = fused['front_packaging'] as Map<String, dynamic>?;
      setState(() {
        _rawOcrPreserved = rawText;
        _ingCtrl.text = rawText;
        _nutrCtrl.text = rawText;
        _frontPackagingResult = front;
        final metadata = front?['metadata'] as Map<String, dynamic>?;
        if (_frontPackaging && metadata?['product_name'] is String) {
          _nameCtrl.text = metadata!['product_name'] as String;
        }
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Failed to analyze label image.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _useCatalogCandidate(Map<String, dynamic> product) async {
    if (widget.onComparisonProduct != null) {
      widget.onComparisonProduct!(product);
      if (mounted) Navigator.of(context).pop();
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final recommendation = await widget.appState.api.postJson(
        '/recommendations/evaluate',
        {
          'product_payload': product,
          if (widget.appState.activeScreeningProfileMap != null)
            'profile': widget.appState.activeScreeningProfileMap,
        },
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ProductResultScreen(
            appState: widget.appState,
            product: product,
            recommendation: recommendation,
          ),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submitCorrectedOrManual() async {
    if (_ingCtrl.text.trim().isEmpty && _nutrCtrl.text.trim().isEmpty) {
      setState(
          () => _error = 'Enter or scan ingredients or nutrition text first.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      Map<String, dynamic> productPayload;
      final barcode = _barcodeCtrl.text.trim();
      if (barcode.isNotEmpty) {
        final fused = await widget.appState.api.postJson('/products/fuse', {
          'barcode': barcode,
          'ocr_source': {
            'name':
                _nameCtrl.text.trim().isEmpty ? null : _nameCtrl.text.trim(),
            'ingredients_text': _ingCtrl.text.trim(),
            'nutrition_text': _nutrCtrl.text.trim(),
          },
        });
        productPayload = fused['product'] as Map<String, dynamic>;
      } else {
        productPayload =
            await widget.appState.api.postJson('/analysis/label-text', {
          'product_name': _nameCtrl.text.trim().isEmpty
              ? 'Manual / OCR Label'
              : _nameCtrl.text.trim(),
          'ingredients_text': _ingCtrl.text.trim(),
          'nutrition_text': _nutrCtrl.text.trim(),
          'source':
              _rawOcrPreserved != null ? 'ocr_user_corrected' : 'manual_entry',
          'default_status':
              _rawOcrPreserved != null ? 'provisional_ocr' : 'verified',
        });
      }

      if (widget.onComparisonProduct != null) {
        if (!mounted) return;
        widget.onComparisonProduct!(productPayload);
        Navigator.of(context).pop();
        return;
      }

      final rec =
          await widget.appState.api.postJson('/recommendations/evaluate', {
        'product_payload': productPayload,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
      });

      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ProductResultScreen(
            appState: widget.appState,
            product: productPayload,
            recommendation: rec,
            originalOcrText: _rawOcrPreserved,
          ),
        ),
      );
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Could not evaluate label text.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.startManualMode
            ? 'Manual Label Entry'
            : 'Food Label Scanner'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (!widget.startManualMode) ...[
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(
                    value: false,
                    label: Text('Back label'),
                    icon: Icon(Icons.document_scanner_outlined)),
                ButtonSegment(
                    value: true,
                    label: Text('Front packaging'),
                    icon: Icon(Icons.inventory_2_outlined)),
              ],
              selected: {_frontPackaging},
              onSelectionChanged: _loading
                  ? null
                  : (selection) => setState(() {
                        _frontPackaging = selection.first;
                        _frontPackagingResult = null;
                        _rawOcrPreserved = null;
                        _nameCtrl.clear();
                        _ingCtrl.clear();
                        _nutrCtrl.clear();
                      }),
            ),
            const SizedBox(height: 8),
            Text(
              _frontPackaging
                  ? 'Extract provisional name, brand, flavour and quantity text, then choose an exact catalog match. If uncertain, scan the barcode or back label.'
                  : 'Extract ingredients and nutrition text from the back label.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed:
                        _loading ? null : () => _pickImage(ImageSource.camera),
                    icon: const Icon(Icons.camera_alt_outlined),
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
            const SizedBox(height: 12),
            if (_selectedImage != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(14),
                child:
                    Image.file(_selectedImage!, height: 200, fit: BoxFit.cover),
              ),
              const SizedBox(height: 8),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: _visionConsent,
                onChanged: (v) => setState(() => _visionConsent = v ?? false),
                title: const Text(
                    'Allow optional AI Vision fallback (requires explicit consent)'),
                subtitle: const Text(
                    'When unchecked, analysis uses local OpenCV + RapidOCR/Tesseract only. Checking sends this image to the configured external provider.'),
              ),
              FilledButton.icon(
                onPressed: _loading ? null : _runOcrUpload,
                icon: const Icon(Icons.text_snippet_outlined),
                label: Text(_loading
                    ? 'Extracting Label Text...'
                    : 'Run OCR Extraction'),
              ),
              const SizedBox(height: 12),
            ],
          ],
          if (_loading) const LinearProgressIndicator(),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!, style: const TextStyle(color: Color(0xFFDC2626))),
          ],
          if (_rawOcrPreserved != null) ...[
            const SizedBox(height: 12),
            ExpansionTile(
              title: const Text('Original Extracted OCR Text (Preserved)'),
              children: [
                Padding(
                  padding: const EdgeInsets.all(12),
                  child: SelectableText(_rawOcrPreserved!),
                ),
              ],
            ),
            if (_frontPackagingResult != null) ...[
              const SizedBox(height: 12),
              Text(
                (_frontPackagingResult!['next_step'] ??
                        'Choose the exact product if a reliable match is available.')
                    .toString(),
                style: Theme.of(context).textTheme.titleSmall,
              ),
              if (_frontPackagingResult!['metadata'] is Map)
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Extracted front-pack text · provisional',
                            style: TextStyle(fontWeight: FontWeight.bold)),
                        for (final entry
                            in (_frontPackagingResult!['metadata'] as Map)
                                .entries)
                          Text(
                              '${entry.key.replaceAll('_', ' ')}: ${entry.value ?? 'Unavailable'}'),
                      ],
                    ),
                  ),
                ),
              if (_frontPackagingResult!['warning'] != null)
                Text(
                  _frontPackagingResult!['warning'].toString(),
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ...((_frontPackagingResult!['candidates'] as List?) ?? const [])
                  .whereType<Map>()
                  .map((item) {
                final candidate = item.cast<String, dynamic>();
                return Card(
                  child: ListTile(
                    title: Text(
                        (candidate['name'] ?? 'Product name unavailable')
                            .toString()),
                    subtitle: Text(
                      [
                        if (candidate['brand'] != null)
                          candidate['brand'].toString(),
                        if (candidate['quantity_text'] != null)
                          candidate['quantity_text'].toString(),
                        if (candidate['barcode'] != null)
                          'Barcode ${candidate['barcode']}',
                        'Source: ${(candidate['source_metadata'] as Map?)?['source'] ?? 'catalog record'}',
                      ].join(' · '),
                    ),
                    trailing: const Icon(Icons.arrow_forward),
                    onTap:
                        _loading ? null : () => _useCatalogCandidate(candidate),
                  ),
                );
              }),
            ],
          ],
          const SizedBox(height: 12),
          TextField(
            controller: _nameCtrl,
            decoration:
                const InputDecoration(labelText: 'Product Name (optional)'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _barcodeCtrl,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
                labelText: 'Barcode for Data Fusion (optional)'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _ingCtrl,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Ingredients Text (verify or correct OCR)',
              hintText:
                  'e.g. Wheat Flour, Sugar, Palm Oil, Milk Solids, INS 322',
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _nutrCtrl,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Nutrition Table Text (per 100g / 100ml / serving)',
              hintText:
                  'e.g. Per 100g: Energy 460 kcal, Total Sugars 25g, Saturated Fat 9g, Sodium 210mg',
            ),
          ),
          const SizedBox(height: 18),
          FilledButton(
            onPressed: _loading ? null : _submitCorrectedOrManual,
            child: const Text('Analyze & Get Recommendation'),
          ),
        ],
      ),
    );
  }
}
