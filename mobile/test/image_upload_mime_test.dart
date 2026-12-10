import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartfood_ai/core/api_client.dart';

Uint8List _minimalBmp1x1() {
  // Valid 1x1 24-bit uncompressed BMP (58 bytes)
  return Uint8List.fromList([
    0x42, 0x4D, // BM
    0x3A, 0x00, 0x00, 0x00, // file size = 58
    0x00, 0x00, 0x00, 0x00, // reserved
    0x36, 0x00, 0x00, 0x00, // pixel data offset = 54
    0x28, 0x00, 0x00, 0x00, // DIB header size = 40
    0x01, 0x00, 0x00, 0x00, // width = 1
    0x01, 0x00, 0x00, 0x00, // height = 1
    0x01, 0x00, // planes = 1
    0x18, 0x00, // bpp = 24
    0x00, 0x00, 0x00, 0x00, // compression = BI_RGB
    0x04, 0x00, 0x00, 0x00, // image size = 4
    0x13, 0x0B, 0x00, 0x00, // x ppm
    0x13, 0x0B, 0x00, 0x00, // y ppm
    0x00, 0x00, 0x00, 0x00, // colors used
    0x00, 0x00, 0x00, 0x00, // important colors
    0xFF, 0xFF, 0xFF, 0x00, // 1 white pixel + row padding
  ]);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('detectImageFormatFromBytes relies on signature bytes, not extensions', () {
    final jpeg = Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0]);
    final png = Uint8List.fromList([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
    final webp = Uint8List.fromList([0x52, 0x49, 0x46, 0x46, 0x24, 0x00, 0x00, 0x00, 0x57, 0x45, 0x42, 0x50]);
    final heicLike = Uint8List.fromList([0x00, 0x00, 0x00, 0x18, 0x66, 0x74, 0x79, 0x70, 0x68, 0x65, 0x69, 0x63]);

    expect(ApiClient.detectImageFormatFromBytes(jpeg)?.mediaType.mimeType, 'image/jpeg');
    expect(ApiClient.detectImageFormatFromBytes(png)?.mediaType.mimeType, 'image/png');
    expect(ApiClient.detectImageFormatFromBytes(webp)?.mediaType.mimeType, 'image/webp');
    expect(ApiClient.detectImageFormatFromBytes(heicLike), isNull);
  });

  test('prepareUploadPayload uses signature MIME even when extension is mismatched', () async {
    final dir = await Directory.systemTemp.createTemp('smartfood_upload_test_');
    try {
      final misnamedPng = File('${dir.path}/camera_photo.jpg');
      await misnamedPng.writeAsBytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00]);

      final client = ApiClient();
      final payload = await client.prepareUploadPayload(misnamedPng.path);
      expect(payload.mediaType.mimeType, 'image/png');
      expect(payload.filename, 'camera_photo.png');
    } finally {
      await dir.delete(recursive: true);
    }
  });

  test('prepareUploadPayload transcodes decodable non-JPEG/PNG/WEBP image to PNG', () async {
    final dir = await Directory.systemTemp.createTemp('smartfood_bmp_test_');
    try {
      final bmpFile = File('${dir.path}/gallery_item.bmp');
      await bmpFile.writeAsBytes(_minimalBmp1x1());

      final client = ApiClient();
      final payload = await client.prepareUploadPayload(bmpFile.path);
      expect(payload.mediaType.mimeType, 'image/png');
      expect(payload.filename, 'gallery_item.png');
      expect(ApiClient.detectImageFormatFromBytes(payload.bytes)?.mediaType.mimeType, 'image/png');
    } finally {
      await dir.delete(recursive: true);
    }
  });

  test('prepareUploadPayload rejects corrupted non-decodable files', () async {
    final dir = await Directory.systemTemp.createTemp('smartfood_corrupt_test_');
    try {
      final badFile = File('${dir.path}/fake.jpg');
      await badFile.writeAsBytes([0x00, 0x01, 0x02, 0x03, 0x04, 0x05]);

      final client = ApiClient();
      await expectLater(
        () => client.prepareUploadPayload(badFile.path),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'statusCode', 400)),
      );
    } finally {
      await dir.delete(recursive: true);
    }
  });
}
