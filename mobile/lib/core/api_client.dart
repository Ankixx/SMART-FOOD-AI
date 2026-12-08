import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'config.dart';

class ApiException implements Exception {
  final int statusCode;
  final String message;

  const ApiException(this.statusCode, this.message);

  @override
  String toString() => message;
}

class ApiClient {
  final http.Client _http;
  final Future<String?> Function()? getAccessToken;
  final Future<String?> Function()? onRefreshSession;

  ApiClient({
    http.Client? httpClient,
    this.getAccessToken,
    this.onRefreshSession,
  }) : _http = httpClient ?? http.Client();

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = AppConfig.apiBaseUrl.replaceAll(RegExp(r'/$'), '');
    final normalized = path.startsWith('/') ? path : '/$path';
    return Uri.parse('$base$normalized').replace(queryParameters: query);
  }

  Future<Map<String, dynamic>> postJson(
    String path,
    Map<String, dynamic> body, {
    bool authenticated = false,
  }) async {
    return _sendWithRetry(() async {
      final headers = await _headers(authenticated: authenticated);
      return _http
          .post(_uri(path), headers: headers, body: jsonEncode(body))
          .timeout(const Duration(seconds: 15));
    }, authenticated: authenticated);
  }

  Future<Map<String, dynamic>> getJson(
    String path, {
    Map<String, String>? query,
    bool authenticated = false,
  }) async {
    return _sendWithRetry(() async {
      final headers = await _headers(authenticated: authenticated);
      return _http
          .get(_uri(path, query), headers: headers)
          .timeout(const Duration(seconds: 15));
    }, authenticated: authenticated);
  }

  Future<Map<String, dynamic>> patchJson(
    String path,
    Map<String, dynamic> body, {
    bool authenticated = true,
  }) async {
    return _sendWithRetry(() async {
      final headers = await _headers(authenticated: authenticated);
      return _http
          .patch(_uri(path), headers: headers, body: jsonEncode(body))
          .timeout(const Duration(seconds: 15));
    }, authenticated: authenticated);
  }

  Future<Map<String, dynamic>> putJson(
    String path,
    Map<String, dynamic> body, {
    bool authenticated = true,
  }) async {
    return _sendWithRetry(() async {
      final headers = await _headers(authenticated: authenticated);
      return _http
          .put(_uri(path), headers: headers, body: jsonEncode(body))
          .timeout(const Duration(seconds: 15));
    }, authenticated: authenticated);
  }

  Future<Map<String, dynamic>> postMultipart(
    String path, {
    required String filePath,
    String fieldName = 'file',
    Map<String, String>? fields,
    bool authenticated = false,
  }) async {
    try {
      final req = http.MultipartRequest('POST', _uri(path));
      if (authenticated && getAccessToken != null) {
        final token = await getAccessToken!();
        if (token != null && token.isNotEmpty) {
          req.headers['Authorization'] = 'Bearer $token';
        }
      }
      if (fields != null) {
        req.fields.addAll(fields);
      }
      req.files.add(await http.MultipartFile.fromPath(fieldName, filePath));
      final streamed = await _http.send(req).timeout(const Duration(seconds: 30));
      final response = await http.Response.fromStream(streamed);
      return _decodeResponse(response);
    } on TimeoutException {
      throw const ApiException(408, 'Upload timed out. Please try a clearer or smaller image.');
    } on SocketException {
      throw const ApiException(503, 'Cannot reach SmartFood AI server. Check API URL and network.');
    }
  }

  Future<List<dynamic>> getList(
    String path, {
    Map<String, String>? query,
    bool authenticated = true,
  }) async {
    final res = await getJson(path, query: query, authenticated: authenticated);
    final data = res['data'];
    if (data is List<dynamic>) return data;
    return const [];
  }

  Future<Map<String, dynamic>> deleteJson(
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
  }) async {
    return _sendWithRetry(() async {
      final headers = await _headers(authenticated: authenticated);
      return _http
          .delete(
            _uri(path),
            headers: headers,
            body: body != null ? jsonEncode(body) : null,
          )
          .timeout(const Duration(seconds: 15));
    }, authenticated: authenticated);
  }

  Future<Map<String, String>> _headers({required bool authenticated}) async {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    if (authenticated && getAccessToken != null) {
      final token = await getAccessToken!();
      if (token != null && token.isNotEmpty) {
        headers['Authorization'] = 'Bearer $token';
      }
    }
    return headers;
  }

  Future<Map<String, dynamic>> _sendWithRetry(
    Future<http.Response> Function() execute, {
    required bool authenticated,
  }) async {
    try {
      var response = await execute();
      if (response.statusCode == 401 && authenticated && onRefreshSession != null) {
        final refreshed = await onRefreshSession!();
        if (refreshed != null && refreshed.isNotEmpty) {
          response = await execute();
        }
      }
      return _decodeResponse(response);
    } on TimeoutException {
      throw const ApiException(408, 'Request timed out. Check backend connection.');
    } on SocketException {
      throw const ApiException(503, 'Cannot reach SmartFood AI server. Check API URL and network.');
    }
  }

  Map<String, dynamic> _decodeResponse(http.Response response) {
    final decoded = response.body.isNotEmpty ? jsonDecode(response.body) : <String, dynamic>{};
    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (decoded is Map<String, dynamic>) {
        return decoded;
      }
      return {'data': decoded};
    }

    String msg = 'Request failed (HTTP ${response.statusCode}).';
    if (decoded is Map<String, dynamic>) {
      final detail = decoded['detail'];
      if (detail is String) {
        msg = detail;
      } else if (detail is Map<String, dynamic> && detail['message'] is String) {
        msg = detail['message'] as String;
      } else if (detail is List && detail.isNotEmpty) {
        msg = detail.first.toString();
      }
    }
    throw ApiException(response.statusCode, msg);
  }
}
