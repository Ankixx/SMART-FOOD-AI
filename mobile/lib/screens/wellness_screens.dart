import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';

class MedicineScannerScreen extends StatefulWidget {
  final AppState appState;
  const MedicineScannerScreen({super.key, required this.appState});

  @override
  State<MedicineScannerScreen> createState() => _MedicineScannerScreenState();
}

class _MedicineScannerScreenState extends State<MedicineScannerScreen> {
  final _picker = ImagePicker();
  XFile? _image;
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _result;

  Future<void> _pick(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 88, maxWidth: 1800);
      if (picked != null && mounted) setState(() => _image = picked);
    } catch (e) {
      if (mounted) setState(() => _error = 'Failed to pick image: $e');
    }
  }

  Future<void> _scan() async {
    if (_image == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await CustomerService(widget.appState.api).scanMedicinePackaging(_image!.path);
      if (mounted) setState(() => _result = res);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final extracted = (_result?['extracted'] as Map?)?.cast<String, dynamic>();
    return Scaffold(
      appBar: AppBar(title: const Text('Medicine Packaging Info')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const HealthWarningBanner(
            message:
                'Educational packaging extraction only. SmartFood AI does not diagnose, prescribe, or advise dosage. Always verify with a licensed pharmacist or doctor.',
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: _loading ? null : () => _pick(ImageSource.camera),
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('Camera'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _loading ? null : () => _pick(ImageSource.gallery),
                        icon: const Icon(Icons.photo_library_outlined),
                        label: const Text('Gallery'),
                      ),
                    ),
                  ],
                ),
                if (_image != null) ...[
                  const SizedBox(height: 12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: Image.file(File(_image!.path), height: 190, fit: BoxFit.cover),
                  ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: _loading ? null : _scan,
                    child: Text(_loading ? 'Extracting...' : 'Extract Packaging Info'),
                  ),
                ],
              ],
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            HealthWarningBanner(message: _error!, isDanger: true),
          ],
          if (extracted != null) ...[
            const SizedBox(height: 14),
            if (extracted['is_expired'] == true) ...[
              HealthWarningBanner(
                isDanger: true,
                message: 'EXPIRED PACKAGING: Expiry date (${extracted['expiry_date']}) has passed. Do not use.',
              ),
              const SizedBox(height: 12),
            ],
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Extracted Packaging Details', style: TextStyle(fontWeight: FontWeight.bold)),
                      StatusPill(
                        label: 'OCR Provisional',
                        color: Theme.of(context).colorScheme.primary,
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  _kv('Medicine Name', extracted['medicine_name']),
                  _kv('Active Ingredients', extracted['active_ingredients']),
                  _kv('Strength', extracted['strength']),
                  _kv('Mfg Date', extracted['mfg_date']),
                  _kv('Expiry Date', extracted['expiry_date']),
                  _kv('Batch Number', extracted['batch_number']),
                  _kv('Manufacturer', extracted['manufacturer']),
                  _kv('Storage', extracted['storage_instructions']),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _kv(String label, dynamic value) {
    final text = value?.toString().trim();
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 128, child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600))),
          Expanded(child: Text((text == null || text.isEmpty) ? 'Unavailable' : text)),
        ],
      ),
    );
  }
}

class LabReportScreen extends StatefulWidget {
  final AppState appState;
  const LabReportScreen({super.key, required this.appState});

  @override
  State<LabReportScreen> createState() => _LabReportScreenState();
}

class _LabReportScreenState extends State<LabReportScreen> {
  final _picker = ImagePicker();
  bool _consent = false;
  XFile? _image;
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _result;

  Future<void> _pick(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 88, maxWidth: 1800);
      if (picked != null && mounted) setState(() => _image = picked);
    } catch (e) {
      if (mounted) setState(() => _error = 'Could not select image: $e');
    }
  }

  Future<void> _analyze() async {
    if (!_consent) {
      setState(() => _error = 'Please grant explicit consent before processing lab report data.');
      return;
    }
    if (_image == null) {
      setState(() => _error = 'Please capture or select a lab report image.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await CustomerService(widget.appState.api).analyzeLabReport(
        consentGranted: _consent,
        filePath: _image!.path,
      );
      if (mounted) setState(() => _result = res);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final extracted = (_result?['extracted'] as Map?)?.cast<String, dynamic>();
    final markers = (extracted?['markers'] as List?)?.whereType<Map>().toList() ?? const [];

    return Scaffold(
      appBar: AppBar(title: const Text('Lab Report Analysis')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const HealthWarningBanner(
            message:
                'Informational extraction only. Values are compared strictly against reference ranges printed on your report. Not a medical diagnosis.',
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Lab Report Processing Consent'),
                  subtitle: const Text('I consent to extracting text from my uploaded lab report.'),
                  value: _consent,
                  onChanged: (v) => setState(() => _consent = v),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: _loading ? null : () => _pick(ImageSource.camera),
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('Camera'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _loading ? null : () => _pick(ImageSource.gallery),
                        icon: const Icon(Icons.photo_library_outlined),
                        label: const Text('Gallery'),
                      ),
                    ),
                  ],
                ),
                if (_image != null) ...[
                  const SizedBox(height: 12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: Image.file(File(_image!.path), height: 180, fit: BoxFit.cover),
                  ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: _loading ? null : _analyze,
                    child: Text(_loading ? 'Extracting...' : 'Extract Lab Values'),
                  ),
                ],
              ],
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            HealthWarningBanner(message: _error!, isDanger: true),
          ],
          if (extracted != null) ...[
            const SizedBox(height: 14),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Extracted Lab Summary', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 6),
                  Text('Laboratory: ${extracted['laboratory_name'] ?? "Unavailable"}'),
                  Text('Report Date: ${extracted['report_date'] ?? "Unavailable"}'),
                  const SizedBox(height: 10),
                  if (markers.isEmpty)
                    const Text('No common lab markers were reliably extracted. Verify the printed report.')
                  else
                    ...markers.map((m) {
                      final status = m['status']?.toString() ?? 'reference_unavailable';
                      final isOut = status == 'above_printed_range' || status == 'below_printed_range';
                      return ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text('${m['test_name']}: ${m['value']} ${m['unit'] ?? '(unit unavailable)'}'),
                        subtitle: Text(
                          m['reference_range'] != null
                              ? 'Printed range: ${m['reference_range']}'
                              : 'Printed reference range unavailable',
                        ),
                        trailing: StatusPill(
                          label: isOut ? 'Outside Range' : (status == 'within_printed_range' ? 'In Range' : 'No Ref'),
                          color: isOut ? Colors.orange.shade800 : Colors.teal.shade700,
                        ),
                      );
                    }),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class MedicalDocumentScreen extends StatefulWidget {
  final AppState appState;
  const MedicalDocumentScreen({super.key, required this.appState});

  @override
  State<MedicalDocumentScreen> createState() => _MedicalDocumentScreenState();
}

class _MedicalDocumentScreenState extends State<MedicalDocumentScreen> {
  final _picker = ImagePicker();
  bool _consent = false;
  XFile? _image;
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _result;

  Future<void> _pick() async {
    final picked = await _picker.pickImage(source: ImageSource.gallery, imageQuality: 88, maxWidth: 1800);
    if (picked != null && mounted) setState(() => _image = picked);
  }

  Future<void> _extract() async {
    if (!_consent) {
      setState(() => _error = 'Explicit consent is required.');
      return;
    }
    if (_image == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await CustomerService(widget.appState.api).extractMedicalDocument(
        consentGranted: _consent,
        filePath: _image!.path,
      );
      if (mounted) setState(() => _result = res);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Medical Document Info')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const HealthWarningBanner(
            message:
                'Diagnostic medical-image analysis (X-ray, MRI, CT) is unavailable without a separately validated clinical model. This module only extracts written report text.',
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Document Processing Consent'),
                  value: _consent,
                  onChanged: (v) => setState(() => _consent = v),
                ),
                OutlinedButton.icon(
                  onPressed: _loading ? null : _pick,
                  icon: const Icon(Icons.upload_file),
                  label: const Text('Select Written Medical Report Image'),
                ),
                if (_image != null) ...[
                  const SizedBox(height: 10),
                  FilledButton(
                    onPressed: _loading ? null : _extract,
                    child: Text(_loading ? 'Extracting...' : 'Extract Written Text'),
                  ),
                ],
              ],
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            HealthWarningBanner(message: _error!, isDanger: true),
          ],
          if (_result != null) ...[
            const SizedBox(height: 12),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Extracted Report Text', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Text((_result!['extracted_text'] ?? '').toString().isEmpty
                      ? 'No readable text extracted.'
                      : _result!['extracted_text'].toString()),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
