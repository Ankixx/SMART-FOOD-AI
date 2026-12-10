import 'package:flutter/foundation.dart';

/// Runtime configuration for the SmartFood AI Flutter client.
///
/// Pass `--dart-define=API_BASE_URL=https://api.example.com/api/v1` for builds.
/// Also supports runtime override via Settings / Login Server URL dialog.
class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: kReleaseMode ? '' : 'http://10.0.2.2:8000/api/v1',
  );

  static String? _overrideBaseUrl;

  static String get effectiveApiBaseUrl {
    final over = _overrideBaseUrl?.trim();
    if (over != null && over.isNotEmpty) return over;
    return apiBaseUrl;
  }

  static void setOverrideBaseUrl(String? url) {
    final cleaned = url?.trim();
    _overrideBaseUrl = (cleaned == null || cleaned.isEmpty) ? null : cleaned;
  }
}
