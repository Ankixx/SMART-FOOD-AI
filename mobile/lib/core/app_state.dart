import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/auth_models.dart';
import '../models/customer_models.dart';
import 'api_client.dart';
import 'config.dart';
import 'l10n.dart';

abstract class TokenStore {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
  Future<void> delete(String key);
}

class SecureTokenStore implements TokenStore {
  final FlutterSecureStorage _storage = const FlutterSecureStorage();
  @override
  Future<String?> read(String key) => _storage.read(key: key);
  @override
  Future<void> write(String key, String value) =>
      _storage.write(key: key, value: value);
  @override
  Future<void> delete(String key) => _storage.delete(key: key);
}

class MemoryTokenStore implements TokenStore {
  final Map<String, String> _mem = {};
  @override
  Future<String?> read(String key) async => _mem[key];
  @override
  Future<void> write(String key, String value) async => _mem[key] = value;
  @override
  Future<void> delete(String key) async => _mem.remove(key);
}

class AppState extends ChangeNotifier {
  static const _kAccessKey = 'sf_access_token';
  static const _kRefreshKey = 'sf_refresh_token';
  static const _kDarkModeKey = 'sf_dark_mode';
  static const _kThemeModeKey = 'sf_theme_mode';
  static const _kLangKey = 'sf_language';
  static const _kOnboardedKey = 'sf_onboarded';
  static const _kApiBaseUrlKey = 'sf_api_base_url';

  final TokenStore _tokenStore;
  late final ApiClient api;

  String? _accessToken;
  String? _refreshToken;
  CustomerUser? _user;
  bool _initialized = false;
  bool _hasSeenOnboarding = false;
  ThemeMode _themeMode = ThemeMode.light;
  String _languageCode = 'en';
  HealthProfileModel? _healthProfile;
  List<FamilyProfileModel> _familyProfiles = const [];
  bool _healthProfileConsentGranted = false;
  bool _familyProfilesConsentGranted = false;
  String? _activeFamilyProfileId; // null means personal profile
  String? _selectedProfileLabel;
  List<Map<String, dynamic>> _recentScans = const [];

  AppState({TokenStore? tokenStore, http.Client? httpClient})
      : _tokenStore = tokenStore ?? SecureTokenStore() {
    api = ApiClient(
      httpClient: httpClient,
      getAccessToken: () async => _accessToken,
      onRefreshSession: _refreshAccessToken,
    );
  }

  bool get initialized => _initialized;
  bool get isAuthenticated => _accessToken != null && _user != null;
  bool get hasSeenOnboarding => _hasSeenOnboarding;
  CustomerUser? get user => _user;
  ThemeMode get themeMode => _themeMode;
  String get languageCode => _languageCode;
  AppL10n get l10n => AppL10n(_languageCode);
  String? get selectedFamilyProfileId => _activeFamilyProfileId;
  String get selectedProfileLabel =>
      _selectedProfileLabel ?? activeProfileLabel;
  String get currentApiBaseUrl => AppConfig.effectiveApiBaseUrl;

  Future<void> setApiBaseUrl(String? url) async {
    final cleaned = url?.trim();
    final target =
        cleaned == null || cleaned.isEmpty ? AppConfig.apiBaseUrl : cleaned;
    if (target != currentApiBaseUrl &&
        (_accessToken != null || _refreshToken != null)) {
      throw const ApiException(400, 'Sign out before changing the API server.');
    }
    AppConfig.setOverrideBaseUrl(cleaned);
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    if (cleaned == null || cleaned.isEmpty) {
      await prefs.remove(_kApiBaseUrlKey);
    } else {
      await prefs.setString(_kApiBaseUrlKey, cleaned);
    }
  }

  void setSelectedProfile({String? familyProfileId, String? label}) {
    _activeFamilyProfileId = familyProfileId;
    _selectedProfileLabel = label;
    notifyListeners();
  }

  HealthProfileModel? get healthProfile => _healthProfile;
  List<FamilyProfileModel> get familyProfiles => _familyProfiles;
  bool get healthProfileConsentGranted => _healthProfileConsentGranted;
  bool get familyProfilesConsentGranted => _familyProfilesConsentGranted;
  String? get activeFamilyProfileId => _activeFamilyProfileId;
  List<Map<String, dynamic>> get recentScans => _recentScans;

  FamilyProfileModel? get activeFamilyProfile {
    if (_activeFamilyProfileId == null) return null;
    for (final fp in _familyProfiles) {
      if (fp.id == _activeFamilyProfileId) return fp;
    }
    return null;
  }

  String get activeProfileLabel {
    final fam = activeFamilyProfile;
    if (fam != null) return '${fam.memberName} (${fam.relationshipLabel})';
    if (_healthProfile != null) return _user?.name ?? 'Personal Health Profile';
    return 'My Health Profile';
  }

  Map<String, dynamic>? get activeScreeningProfileMap {
    final fam = activeFamilyProfile;
    if (fam != null) {
      return _familyProfilesConsentGranted ? fam.toScreeningMap() : null;
    }
    if (_healthProfile != null && _healthProfileConsentGranted) {
      return _healthProfile!.toScreeningMap(_user?.name ?? 'Personal');
    }
    return null;
  }

  Future<void> initialize() async {
    final prefs = await SharedPreferences.getInstance();
    _hasSeenOnboarding = prefs.getBool(_kOnboardedKey) ?? false;
    AppConfig.setOverrideBaseUrl(prefs.getString(_kApiBaseUrlKey));
    final savedTheme = prefs.getString(_kThemeModeKey);
    if (savedTheme == 'dark') {
      _themeMode = ThemeMode.dark;
    } else if (savedTheme == 'light') {
      _themeMode = ThemeMode.light;
    } else if (savedTheme == 'system') {
      _themeMode = ThemeMode.system;
    } else {
      final dark = prefs.getBool(_kDarkModeKey) ?? false;
      _themeMode = dark ? ThemeMode.dark : ThemeMode.system;
    }
    _languageCode = prefs.getString(_kLangKey) ?? 'en';

    try {
      _accessToken = await _tokenStore.read(_kAccessKey);
      _refreshToken = await _tokenStore.read(_kRefreshKey);
      if (_accessToken != null) {
        final me = await api.getJson('/auth/me', authenticated: true);
        _user = CustomerUser.fromJson(me);
        await loadCustomerContext();
      }
    } catch (_) {
      await _clearSessionTokens();
    } finally {
      _initialized = true;
      notifyListeners();
    }
  }

  Future<void> markOnboardingComplete() async {
    _hasSeenOnboarding = true;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_kOnboardedKey, true);
    notifyListeners();
  }

  Future<void> toggleDarkMode(bool enabled) async {
    _themeMode = enabled ? ThemeMode.dark : ThemeMode.light;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_kDarkModeKey, enabled);
    notifyListeners();
  }

  Future<void> setLanguage(String code) async {
    _languageCode = code;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kLangKey, code);
    if (isAuthenticated) {
      try {
        final updated =
            await api.patchJson('/auth/me', {'preferred_language': code});
        _user = CustomerUser.fromJson(updated);
      } catch (_) {}
    }
    notifyListeners();
  }

  Future<void> register({
    required String name,
    required String phone,
    required String email,
    required String password,
    required String confirmPassword,
  }) async {
    final json = await api.postJson('/auth/register', {
      'name': name,
      'phone': phone,
      'email': email,
      'password': password,
      'confirm_password': confirmPassword,
      'preferred_language': _languageCode,
    });
    await _saveAuthSession(AuthSession.fromJson(json));
  }

  Future<void> login({
    required String email,
    required String password,
    bool rememberMe = true,
  }) async {
    final json = await api.postJson('/auth/login', {
      'email': email,
      'password': password,
      'remember_me': rememberMe,
      'device_info': 'flutter_android',
    });
    await _saveAuthSession(AuthSession.fromJson(json));
  }

  Future<String?> _refreshAccessToken() async {
    if (_refreshToken == null || _refreshToken!.isEmpty) return null;
    try {
      final json =
          await api.postJson('/auth/refresh', {'refresh_token': _refreshToken});
      final session = AuthSession.fromJson(json);
      await _saveAuthSession(session);
      return session.accessToken;
    } catch (_) {
      await _clearSessionTokens();
      notifyListeners();
      return null;
    }
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    _themeMode = mode;
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    final name = mode == ThemeMode.dark
        ? 'dark'
        : (mode == ThemeMode.light ? 'light' : 'system');
    await prefs.setString(_kThemeModeKey, name);
  }

  Future<void> deleteAccount(String password) async {
    await api.deleteJson('/auth/account',
        body: {'password': password}, authenticated: true);
    await _clearSessionTokens();
    notifyListeners();
  }

  Future<void> logout() async {
    try {
      if (_accessToken != null) {
        await api.postJson(
          '/auth/logout',
          {'refresh_token': _refreshToken ?? ''},
          authenticated: true,
        );
      }
    } catch (_) {
      // Always clear local tokens even if server is unreachable
    }
    await _clearSessionTokens();
    notifyListeners();
  }

  Future<void> _saveAuthSession(AuthSession session) async {
    _accessToken = session.accessToken;
    _refreshToken = session.refreshToken;
    _user = session.user;
    await _tokenStore.write(_kAccessKey, _accessToken!);
    await _tokenStore.write(_kRefreshKey, _refreshToken!);
    await loadCustomerContext();
    notifyListeners();
  }

  Future<void> loadCustomerContext() async {
    if (!isAuthenticated) return;
    try {
      final hpJson =
          await api.getJson('/customer/health-profile', authenticated: true);
      if (hpJson.containsKey('conditions')) {
        _healthProfile = HealthProfileModel.fromJson(hpJson);
      } else {
        _healthProfile = null;
      }
    } catch (_) {}

    try {
      final famList =
          await api.getList('/customer/family-profiles', authenticated: true);
      _familyProfiles = famList
          .whereType<Map<String, dynamic>>()
          .map(FamilyProfileModel.fromJson)
          .toList();
    } catch (_) {}

    try {
      final consents =
          await api.getList('/customer/consents', authenticated: true);
      _healthProfileConsentGranted = consents.any(
        (item) =>
            item is Map<String, dynamic> &&
            item['consent_type'] == 'health_profile' &&
            item['granted'] == true,
      );
      _familyProfilesConsentGranted = consents.any(
        (item) =>
            item is Map<String, dynamic> &&
            item['consent_type'] == 'family_profiles' &&
            item['granted'] == true,
      );
    } catch (_) {
      _healthProfileConsentGranted = false;
      _familyProfilesConsentGranted = false;
    }

    try {
      final hist =
          await api.getList('/recommendations/history', authenticated: true);
      _recentScans = hist.whereType<Map<String, dynamic>>().toList();
    } catch (_) {}

    notifyListeners();
  }

  void selectActiveFamilyProfile(String? familyProfileId) {
    _activeFamilyProfileId = familyProfileId;
    notifyListeners();
  }

  Future<void> saveHealthProfile(Map<String, dynamic> payload) async {
    final res = await api.putJson('/customer/health-profile', payload);
    _healthProfile = HealthProfileModel.fromJson(res);
    _healthProfileConsentGranted = true;
    notifyListeners();
  }

  Future<void> setHealthProfileConsent(bool granted) async {
    final result = await api.putJson(
      '/customer/consents',
      {'consent_type': 'health_profile', 'granted': granted},
      authenticated: true,
    );
    _healthProfileConsentGranted = result['granted'] == true;
    notifyListeners();
  }

  Future<void> deleteHealthProfile() async {
    await api.deleteJson('/customer/health-profile');
    _healthProfile = null;
    notifyListeners();
  }

  Future<void> createFamilyProfile(Map<String, dynamic> payload) async {
    final res = await api.postJson('/customer/family-profiles', payload,
        authenticated: true);
    _familyProfiles = [..._familyProfiles, FamilyProfileModel.fromJson(res)];
    notifyListeners();
  }

  Future<void> setFamilyProfilesConsent(bool granted) async {
    final result = await api.putJson(
      '/customer/consents',
      {'consent_type': 'family_profiles', 'granted': granted},
      authenticated: true,
    );
    _familyProfilesConsentGranted = result['granted'] == true;
    notifyListeners();
  }

  Future<void> updateFamilyProfile(
      String id, Map<String, dynamic> payload) async {
    final res = await api.patchJson('/customer/family-profiles/$id', payload);
    final updated = FamilyProfileModel.fromJson(res);
    _familyProfiles =
        _familyProfiles.map((e) => e.id == id ? updated : e).toList();
    notifyListeners();
  }

  Future<void> deleteFamilyProfile(String id) async {
    await api.deleteJson('/customer/family-profiles/$id');
    _familyProfiles = _familyProfiles.where((e) => e.id != id).toList();
    if (_activeFamilyProfileId == id) _activeFamilyProfileId = null;
    notifyListeners();
  }

  Future<void> _clearSessionTokens() async {
    _accessToken = null;
    _refreshToken = null;
    _user = null;
    _healthProfile = null;
    _familyProfiles = const [];
    _familyProfilesConsentGranted = false;
    _healthProfileConsentGranted = false;
    _activeFamilyProfileId = null;
    _recentScans = const [];
    await _tokenStore.delete(_kAccessKey);
    await _tokenStore.delete(_kRefreshKey);
  }
}
