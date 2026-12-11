import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import 'label_scanner_screen.dart';
import 'product_result_screen.dart';

class BarcodeScannerScreen extends StatefulWidget {
  final AppState appState;
  final void Function(Map<String, dynamic> product)? onComparisonProduct;

  const BarcodeScannerScreen({
    super.key,
    required this.appState,
    this.onComparisonProduct,
  });

  @override
  State<BarcodeScannerScreen> createState() => _BarcodeScannerScreenState();
}

class _BarcodeScannerScreenState extends State<BarcodeScannerScreen> {
  final MobileScannerController _scannerController = MobileScannerController();
  final TextEditingController _manualCtrl = TextEditingController();
  bool _torchOn = false;
  bool _busy = false;
  String? _lastScanned;
  String? _errorMsg;
  bool _notFoundOfferFallback = false;

  @override
  void dispose() {
    _scannerController.dispose();
    _manualCtrl.dispose();
    super.dispose();
  }

  Future<void> _lookupBarcode(String rawCode) async {
    final code = rawCode.trim();
    if (code.isEmpty || _busy) return;
    if (_lastScanned == code && _notFoundOfferFallback) return;

    setState(() {
      _busy = true;
      _errorMsg = null;
      _notFoundOfferFallback = false;
      _lastScanned = code;
    });

    try {
      final lookup =
          await widget.appState.api.getJson('/products/barcode/$code');
      final product = lookup['product'] as Map<String, dynamic>;
      if (widget.onComparisonProduct != null) {
        if (!mounted) return;
        widget.onComparisonProduct!(product);
        Navigator.of(context).pop();
        return;
      }
      final rec = await widget.appState.api.postJson(
        '/recommendations/evaluate',
        {
          'product_payload': product,
          if (widget.appState.activeScreeningProfileMap != null)
            'profile': widget.appState.activeScreeningProfileMap,
          'include_alternatives': true,
        },
      );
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
      setState(() {
        _errorMsg = e.message;
        _notFoundOfferFallback = e.statusCode == 404 || e.statusCode == 503;
      });
    } catch (_) {
      setState(() {
        _errorMsg =
            'Failed to look up barcode. Try scanning the food label instead.';
        _notFoundOfferFallback = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Barcode Scanner'),
        actions: [
          IconButton(
            tooltip: 'Toggle Flashlight',
            icon: Icon(_torchOn ? Icons.flash_on : Icons.flash_off),
            onPressed: () {
              _scannerController.toggleTorch();
              setState(() => _torchOn = !_torchOn);
            },
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            flex: 3,
            child: Stack(
              fit: StackFit.expand,
              children: [
                MobileScanner(
                  controller: _scannerController,
                  onDetect: (capture) {
                    if (_busy) return;
                    for (final barcode in capture.barcodes) {
                      final val = barcode.rawValue;
                      if (val != null && val.isNotEmpty) {
                        _lookupBarcode(val);
                        break;
                      }
                    }
                  },
                ),
                Center(
                  child: Container(
                    width: 260,
                    height: 150,
                    decoration: BoxDecoration(
                      border:
                          Border.all(color: const Color(0xFF10B981), width: 3),
                      borderRadius: BorderRadius.circular(16),
                    ),
                  ),
                ),
                if (_busy)
                  Container(
                    color: Colors.black45,
                    child: const Center(child: CircularProgressIndicator()),
                  ),
              ],
            ),
          ),
          Expanded(
            flex: 2,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _manualCtrl,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            labelText: 'Enter barcode manually (EAN-8/13, UPC)',
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _busy
                            ? null
                            : () => _lookupBarcode(_manualCtrl.text),
                        style: FilledButton.styleFrom(
                            minimumSize: const Size(84, 52)),
                        child: const Text('Check'),
                      ),
                    ],
                  ),
                  if (_errorMsg != null) ...[
                    const SizedBox(height: 12),
                    Text(_errorMsg!,
                        style: const TextStyle(color: Color(0xFFDC2626))),
                  ],
                  if (_notFoundOfferFallback) ...[
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            icon: const Icon(Icons.document_scanner_outlined),
                            label: const Text('Scan Label'),
                            onPressed: () => Navigator.of(context).push(
                              MaterialPageRoute(
                                builder: (_) => LabelScannerScreen(
                                  appState: widget.appState,
                                  initialBarcode: _lastScanned,
                                ),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: OutlinedButton.icon(
                            icon: const Icon(Icons.edit_note),
                            label: const Text('Manual Entry'),
                            onPressed: () => Navigator.of(context).push(
                              MaterialPageRoute(
                                builder: (_) => LabelScannerScreen(
                                  appState: widget.appState,
                                  initialBarcode: _lastScanned,
                                  startManualMode: true,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
