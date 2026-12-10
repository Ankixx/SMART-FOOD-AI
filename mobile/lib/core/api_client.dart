import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

import 'config.dart';

class PreparedUploadPayload {
  final Uint8List bytes;
  final MediaType mediaType;
  final String filename;

  const PreparedUploadPayload({
    required this.bytes,
    required this.mediaType,
    required this.filename,
  });
}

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
    final base = AppConfig.effectiveApiBaseUrl.replaceAll(RegExp(r'/$'), '');
    final server = Uri.tryParse(base);
    if (server == null || server.host.isEmpty || server.userInfo.isNotEmpty ||
        server.hasQuery || server.hasFragment ||
        !(server.scheme == 'https' || (!kReleaseMode && server.scheme == 'http'))) {
      throw const ApiException(400, 'Configure a valid API server address. Release builds require HTTPS.');
    }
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

  Future<Map<String, dynamic>> postMultipart(
    String path, {
    String fileField = 'file',
    required String filePath,
    Map<String, String>? fields,
    bool authenticated = false,
  }) async {
    final payload = await prepareUploadPayload(
      filePath,
      allowPdf: path.contains('/lab-report'),
    );
    return _sendWithRetry(() async {
      final request = http.MultipartRequest('POST', _uri(path));
      final headers = await _headers(authenticated: authenticated);
      headers.remove('Content-Type');
      request.headers.addAll(headers);
      if (fields != null) {
        request.fields.addAll(fields);
      }
      request.files.add(
        http.MultipartFile.fromBytes(
          fileField,
          payload.bytes,
          filename: payload.filename,
          contentType: payload.mediaType,
        ),
      );
      final streamed = await _http.send(request).timeout(const Duration(seconds: 30));
      return http.Response.fromStream(streamed);
    }, authenticated: authenticated);
  }

  static ({MediaType mediaType, String extension})? detectImageFormatFromBytes(Uint8List bytes) {
    if (bytes.length >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF) {
      return (mediaType: MediaType('image', 'jpeg'), extension: '.jpg');
    }
    if (bytes.length >= 8 &&
        bytes[0] == 0x89 &&
        bytes[1] == 0x50 &&
        bytes[2] == 0x4E &&
        bytes[3] == 0x47 &&
        bytes[4] == 0x0D &&
        bytes[5] == 0x0A &&
        bytes[6] == 0x1A &&
        bytes[7] == 0x0A) {
      return (mediaType: MediaType('image', 'png'), extension: '.png');
    }
    if (bytes.length >= 12 &&
        bytes[0] == 0x52 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x46 &&
        bytes[8] == 0x57 &&
        bytes[9] == 0x45 &&
        bytes[10] == 0x42 &&
        bytes[11] == 0x50) {
      return (mediaType: MediaType('image', 'webp'), extension: '.webp');
    }
    return null;
  }

  static bool isPdfBytes(Uint8List bytes) {
    return bytes.length >= 5 &&
        bytes[0] == 0x25 && // %
        bytes[1] == 0x50 && // P
        bytes[2] == 0x44 && // D
        bytes[3] == 0x46 && // F
        bytes[4] == 0x2D; // -
  }

  static String _sanitizedFilename(String filePath, String extension) {
    final sepIndex = filePath.lastIndexOf(RegExp(r'[/\\]'));
    final rawName = sepIndex >= 0 ? filePath.substring(sepIndex + 1) : filePath;
    final dotIndex = rawName.lastIndexOf('.');
    final stem = (dotIndex > 0 ? rawName.substring(0, dotIndex) : rawName).replaceAll(RegExp(r'[^a-zA-Z0-9_-]'), '_');
    final safeStem = stem.isEmpty ? 'upload' : stem;
    return '$safeStem$extension';
  }

  Future<PreparedUploadPayload> prepareUploadPayload(
    String filePath, {
    bool allowPdf = false,
  }) async {
    final file = File(filePath);
    if (!await file.exists()) {
      throw const ApiException(400, 'Selected image file could not be found.');
    }
    final rawBytes = await file.readAsBytes();
    if (rawBytes.isEmpty) {
      throw const ApiException(400, 'Selected image file is empty.');
    }

    final detected = detectImageFormatFromBytes(rawBytes);
    if (detected != null) {
      return PreparedUploadPayload(
        bytes: rawBytes,
        mediaType: detected.mediaType,
        filename: _sanitizedFilename(filePath, detected.extension),
      );
    }

    if (allowPdf && isPdfBytes(rawBytes)) {
      return PreparedUploadPayload(
        bytes: rawBytes,
        mediaType: MediaType('application', 'pdf'),
        filename: _sanitizedFilename(filePath, '.pdf'),
      );
    }

    final convertedPng = await _transcodeImageToPng(rawBytes);
    return PreparedUploadPayload(
      bytes: convertedPng,
      mediaType: MediaType('image', 'png'),
      filename: _sanitizedFilename(filePath, '.png'),
    );
  }

  Future<Uint8List> _transcodeImageToPng(Uint8List rawBytes) async {
    ui.Codec? codec;
    ui.Image? image;
    try {
      codec = await ui.instantiateImageCodec(rawBytes);
      final frame = await codec.getNextFrame();
      image = frame.image;
      final byteData = await image.toByteData(format: ui.ImageByteFormat.png);
      if (byteData == null) {
        throw const ApiException(400, 'Could not convert selected image to PNG.');
      }
      return byteData.buffer.asUint8List();
    } on ApiException {
      rethrow;
    } catch (_) {
      throw const ApiException(
        400,
        'Unsupported or corrupted image file. Please choose a valid JPEG, PNG, WEBP, or HEIC photo.',
      );
    } finally {
      image?.dispose();
      codec?.dispose();
    }
  }

  Future<Uint8List> getBytes(
    String path, {
    Map<String, String>? query,
    bool authenticated = true,
  }) async {
    try {
      Future<http.Response> execute() async {
        final headers = await _headers(authenticated: authenticated);
        headers['Accept'] = '*/*';
        return _http.get(_uri(path, query), headers: headers).timeout(const Duration(seconds: 20));
      }

      var response = await execute();
      if (response.statusCode == 401 && authenticated && onRefreshSession != null) {
        final refreshed = await onRefreshSession!();
        if (refreshed != null && refreshed.isNotEmpty) {
          response = await execute();
        }
      }
      if (response.statusCode >= 200 && response.statusCode < 300) {
        return response.bodyBytes;
      }
      _decodeResponse(response);
      throw ApiException(response.statusCode, 'Failed to download file.');
    } on TimeoutException {
      throw const ApiException(408, 'Download timed out. Check backend connection.');
    } on SocketException {
      throw const ApiException(503, 'Cannot reach SmartFood AI server. Check API URL and network.');
    }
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
