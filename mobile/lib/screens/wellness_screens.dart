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
  final _searchController = TextEditingController();
  XFile? _image;
  bool _loading = false;
  bool _scanning = false;
  bool _externalLookupConsent = false;
  String? _error;
  Map<String, dynamic>? _scanResult;
  Map<String, dynamic>? _searchResult;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _pick(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(
          source: source, imageQuality: 88, maxWidth: 1800);
      if (picked != null && mounted) {
        setState(() {
          _image = picked;
          _scanResult = null;
          _searchResult = null;
          _searchController.clear();
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _error = 'Could not open the camera or gallery.');
    }
  }

  Future<void> _scan() async {
    if (_image == null) return;
    setState(() {
      _loading = true;
      _scanning = true;
      _error = null;
      _scanResult = null;
      _searchResult = null;
      _searchController.clear();
    });
    try {
      final result = await CustomerService(widget.appState.api)
          .scanMedicinePackaging(_image!.path);
      if (mounted) {
        setState(() {
          _scanResult = result;
          final extracted = result['extracted'] as Map<String, dynamic>?;
          _searchController.text =
              (extracted?['medicine_name'] as String?) ?? '';
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _scanning = false;
        });
      }
    }
  }

  Future<void> _search() async {
    final query = _searchController.text.trim();
    if (query.length < 2) {
      setState(() => _error =
          'Enter at least two characters from the printed medicine name.');
      return;
    }
    setState(() {
      _loading = true;
      _scanning = false;
      _error = null;
      _searchResult = null;
    });
    try {
      final result = await CustomerService(widget.appState.api).searchMedicine(
        query,
        externalLookupConsent: _externalLookupConsent,
      );
      if (mounted) setState(() => _searchResult = result);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final extracted =
        (_scanResult?['extracted'] as Map?)?.cast<String, dynamic>();
    final matches =
        (_searchResult?['matches'] as List?)?.whereType<Map>().toList() ??
            const [];
    final medicalInfo = (_searchResult?['medical_information'] as Map?)
        ?.cast<String, dynamic>();

    return Scaffold(
      appBar: AppBar(title: const Text('Medicine Information')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const HealthWarningBanner(
            message:
                'Packaging OCR and name matches do not confirm a medicine or its safety. No diagnosis, prescription, dosage advice, or guarantee is provided. Confirm the exact product and strength with a pharmacist or doctor.',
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
                        onPressed:
                            _loading ? null : () => _pick(ImageSource.camera),
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('Camera'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed:
                            _loading ? null : () => _pick(ImageSource.gallery),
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
                    child: Image.file(File(_image!.path),
                        height: 190, fit: BoxFit.cover),
                  ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: _loading ? null : _scan,
                    child: Text(_loading
                        ? 'Extracting...'
                        : _error != null && _scanResult == null
                            ? 'Retry text extraction'
                            : 'Extract printed packaging text'),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Search a medicine name',
                    style: TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                TextField(
                  controller: _searchController,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _search(),
                  decoration: const InputDecoration(
                      labelText: 'Printed brand or generic name'),
                ),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _externalLookupConsent,
                  onChanged: (value) =>
                      setState(() => _externalLookupConsent = value ?? false),
                  title: const Text('Allow sending this name to NLM RxNorm'),
                  subtitle: const Text(
                      'Optional; the name is not sent unless checked. RxNorm is terminology, not an India medicine approval database.'),
                ),
                OutlinedButton.icon(
                  onPressed: _loading ? null : _search,
                  icon: const Icon(Icons.search),
                  label: const Text('Search name'),
                ),
              ],
            ),
          ),
          if (_loading) ...[
            const Padding(
                padding: EdgeInsets.only(top: 12),
                child: LinearProgressIndicator()),
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(_scanning
                  ? 'Uploading image and extracting printed text...'
                  : 'Searching the medicine-name source...'),
            ),
          ],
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
                  const Text('Packaging OCR (provisional)',
                      style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  _kv('Printed name', extracted['medicine_name']),
                  _kv('Ingredients / composition',
                      extracted['active_ingredients']),
                  _kv('Printed strength', extracted['strength']),
                  _kv('Manufacturer', extracted['manufacturer']),
                  _kv('Expiry date', extracted['expiry_date']),
                  _kv('Storage text', extracted['storage_instructions']),
                  if (extracted['is_expired'] == true)
                    const HealthWarningBanner(
                        message:
                            'The extracted expiry date appears to have passed. Verify the printed pack; do not rely on OCR alone.',
                        isDanger: true),
                ],
              ),
            ),
          ],
          if (_searchResult != null) ...[
            const SizedBox(height: 14),
            SmartFoodCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                      'Name lookup: ${_searchResult!['status'] ?? 'unavailable'}',
                      style: const TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 6),
                  if (matches.isEmpty)
                    Text((_searchResult!['message'] ??
                            'No terminology match was found. Ask a pharmacist or doctor to verify.')
                        .toString()),
                  ...matches.map((item) {
                    final match = item.cast<String, dynamic>();
                    return ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(
                          (match['name'] ?? 'Name unavailable').toString()),
                      subtitle: Text(
                          'NLM RxNorm terminology · ${match['term_type'] ?? 'type unavailable'}'),
                    );
                  }),
                  if (_searchResult!['limitations'] != null)
                    Text(_searchResult!['limitations'].toString()),
                  const Divider(),
                  const Text(
                      'Product-specific uses, contraindications, side effects, interactions, pregnancy/age precautions, and India-specific approval status are unavailable unless verified from a suitable authoritative source.'),
                  if (medicalInfo != null &&
                      medicalInfo['status'] == 'unavailable')
                    const Text(
                        'No verified medicine safety information is available for this match.'),
                  if (_searchResult!['source_url'] != null)
                    SelectableText('Source: ${_searchResult!['source_url']}'),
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
          SizedBox(
              width: 140,
              child: Text(label,
                  style: const TextStyle(fontWeight: FontWeight.w600))),
          Expanded(
              child:
                  Text((text == null || text.isEmpty) ? 'Unavailable' : text)),
        ],
      ),
    );
  }
}
