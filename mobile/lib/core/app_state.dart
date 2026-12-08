import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/auth_models.dart';
import 'api_client.dart';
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
  Future<void> write(String key, String value) => _storage.write(key: key, value: value);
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
  static const _kLangKey = 'sf_language';
  static const _kOnboardedKey = 'sf_onboarded';

  final TokenStore _tokenStore;
  late final ApiClient api;

  String? _accessToken;
  String? _refreshToken;
  CustomerUser? _user;
  bool _initialized = false;
  bool _hasSeenOnboarding = false;
  ThemeMode _themeMode = ThemeMode.light;
  String _languageCode = 'en';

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

  Future<void> initialize() async {
    final prefs = await SharedPreferences.getInstance();
    _hasSeenOnboarding = prefs.getBool(_kOnboardedKey) ?? false;
    final dark = prefs.getBool(_kDarkModeKey) ?? false;
    _themeMode = dark ? ThemeMode.dark : ThemeMode.light;
    _languageCode = prefs.getString(_kLangKey) ?? 'en';

    try {
      _accessToken = await _tokenStore.read(_kAccessKey);
      _refreshToken = await _tokenStore.read(_kRefreshKey);
      if (_accessToken != null) {
        final me = await api.getJson('/auth/me', authenticated: true);
        _user = CustomerUser.fromJson(me);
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
        final updated = await api.patchJson('/auth/me', {'preferred_language': code});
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
      final json = await api.postJson('/auth/refresh', {'refresh_token': _refreshToken});
      final session = AuthSession.fromJson(json);
      await _saveAuthSession(session);
      return session.accessToken;
    } catch (_) {
      await _clearSessionTokens();
      notifyListeners();
      return null;
    }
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
    notifyListeners();
  }

  Future<void> _clearSessionTokens() async {
    _accessToken = null;
    _refreshToken = null;
    _user = null;
    await _tokenStore.delete(_kAccessKey);
    await _tokenStore.delete(_kRefreshKey);
  }
}
