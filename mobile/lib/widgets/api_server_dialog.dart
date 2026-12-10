import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/config.dart';

Future<void> showApiServerDialog(BuildContext context, AppState appState) async {
  if (appState.isAuthenticated) {
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Sign out before changing the API server.')),
    );
    return;
  }
  final ctrl = TextEditingController(text: appState.currentApiBaseUrl);
  String? statusMsg;
  bool testing = false;

  await showDialog<void>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => AlertDialog(
        title: const Text('API Server Address'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Update this when your laptop hotspot IP changes (no rebuild required).',
              style: TextStyle(fontSize: 12.5),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: ctrl,
              keyboardType: TextInputType.url,
              decoration: const InputDecoration(
                labelText: 'API Base URL',
                hintText: 'http://192.168.137.1:8000/api/v1',
              ),
            ),
            if (statusMsg != null) ...[
              const SizedBox(height: 8),
              Text(statusMsg!, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            ],
          ],
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await appState.setApiBaseUrl(null);
              ctrl.text = AppConfig.apiBaseUrl;
              setState(() => statusMsg = 'Reset to build default.');
            },
            child: const Text('Reset'),
          ),
          TextButton(
            onPressed: testing
                ? null
                : () async {
                    setState(() {
                      testing = true;
                      statusMsg = 'Testing...';
                    });
                    final prev = appState.currentApiBaseUrl;
                    await appState.setApiBaseUrl(ctrl.text.trim());
                    try {
                      final res = await appState.api.getJson('/health/ready');
                      if (ctx.mounted) setState(() => statusMsg = 'Connected (${res['status'] ?? 'ready'}).');
                    } on ApiException catch (e) {
                      await appState.setApiBaseUrl(prev);
                      if (ctx.mounted) setState(() => statusMsg = 'Failed: ${e.message}');
                    } finally {
                      if (ctx.mounted) setState(() => testing = false);
                    }
                  },
            child: const Text('Test'),
          ),
          FilledButton(
            onPressed: () async {
              await appState.setApiBaseUrl(ctrl.text.trim());
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Save'),
          ),
        ],
      ),
    ),
  );
}
