/// Runtime configuration for the SmartFood AI Flutter client.
///
/// Pass `--dart-define=API_BASE_URL=https://api.example.com/api/v1` for builds.
/// Never ship localhost in release APK builds.
class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000/api/v1',
  );
}
