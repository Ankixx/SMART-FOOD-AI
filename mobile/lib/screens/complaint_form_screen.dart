import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';

class ComplaintFormScreen extends StatefulWidget {
  final AppState appState;
  final String? productId;
  final String? scanId;
  final String? initialProductName;
  final String? initialBrand;
  final String? initialBarcode;
  final List<String> initialConcerns;

  const ComplaintFormScreen({
    super.key,
    required this.appState,
    this.productId,
    this.scanId,
    this.initialProductName,
    this.initialBrand,
    this.initialBarcode,
    this.initialConcerns = const [],
  });

  @override
  State<ComplaintFormScreen> createState() => _ComplaintFormScreenState();
}

class _ComplaintFormScreenState extends State<ComplaintFormScreen> {
  late final CustomerService _service;
  final _picker = ImagePicker();
  final _productNameCtrl = TextEditingController();
  final _brandCtrl = TextEditingController();
  final _barcodeCtrl = TextEditingController();
  final _descriptionCtrl = TextEditingController();

  String _category = 'mislabeling';
  XFile? _evidenceImage;
  bool _submitting = false;
  String? _error;

  static const _categories = [
    ('mislabeling', 'Misleading / Incorrect Label'),
    ('undeclared_allergen', 'Undeclared Allergen'),
    ('expired_product', 'Expired / Tampered Packaging'),
    ('quality_issue', 'Food Quality / Contamination'),
    ('other', 'Other Issue'),
  ];

  @override
  void initState() {
    super.initState();
    _service = CustomerService(widget.appState.api);
    _productNameCtrl.text = widget.initialProductName ?? '';
    _brandCtrl.text = widget.initialBrand ?? '';
    _barcodeCtrl.text = widget.initialBarcode ?? '';
  }

  @override
  void dispose() {
    _productNameCtrl.dispose();
    _brandCtrl.dispose();
    _barcodeCtrl.dispose();
    _descriptionCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickEvidence(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 85, maxWidth: 1600);
      if (picked != null && mounted) {
        setState(() => _evidenceImage = picked);
      }
    } catch (e) {
      if (mounted) setState(() => _error = 'Could not pick evidence image: $e');
    }
  }

  Future<void> _submit() async {
    final desc = _descriptionCtrl.text.trim();
    if (desc.length < 10) {
      setState(() => _error = 'Please enter at least 10 characters describing the issue.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final created = await _service.createComplaint(
        productId: widget.productId,
        scanId: widget.scanId,
        productName: _productNameCtrl.text.trim(),
        brand: _brandCtrl.text.trim(),
        barcode: _barcodeCtrl.text.trim(),
        category: _category,
        description: desc,
        identifiedConcerns: widget.initialConcerns,
      );

      if (_evidenceImage != null) {
        await _service.uploadComplaintEvidence(
          complaintId: created.id,
          filePath: _evidenceImage!.path,
        );
      }

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Complaint recorded (${created.ticketCode}).')),
      );
      Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Report Food Issue')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Row(
              children: [
                Icon(Icons.info_outline, color: Theme.of(context).colorScheme.primary),
                const SizedBox(width: 10),
                const Expanded(
                  child: Text(
                    'Internal SmartFood AI record only. Complaints are not automatically submitted to government authorities.',
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          if (_error != null) ...[
            SmartFoodCard(
              child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ),
            const SizedBox(height: 12),
          ],
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: _productNameCtrl,
                  decoration: const InputDecoration(labelText: 'Product Name', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _brandCtrl,
                  decoration: const InputDecoration(labelText: 'Brand (optional)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _barcodeCtrl,
                  decoration: const InputDecoration(labelText: 'Barcode (optional)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: _category,
                  decoration: const InputDecoration(labelText: 'Issue Category', border: OutlineInputBorder()),
                  items: _categories
                      .map((c) => DropdownMenuItem(value: c.$1, child: Text(c.$2)))
                      .toList(),
                  onChanged: (v) {
                    if (v != null) setState(() => _category = v);
                  },
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _descriptionCtrl,
                  maxLines: 4,
                  decoration: const InputDecoration(
                    labelText: 'Issue Description *',
                    hintText: 'Describe the concern (minimum 10 characters)...',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _submitting ? null : () => _pickEvidence(ImageSource.camera),
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('Camera Evidence'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _submitting ? null : () => _pickEvidence(ImageSource.gallery),
                        icon: const Icon(Icons.photo_outlined),
                        label: const Text('Gallery Evidence'),
                      ),
                    ),
                  ],
                ),
                if (_evidenceImage != null) ...[
                  const SizedBox(height: 10),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: Image.file(File(_evidenceImage!.path), height: 160, fit: BoxFit.cover),
                  ),
                ],
                const SizedBox(height: 14),
                FilledButton.icon(
                  onPressed: _submitting ? null : _submit,
                  icon: const Icon(Icons.send_outlined),
                  label: Text(_submitting ? 'Submitting...' : 'Submit Internal Complaint'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
