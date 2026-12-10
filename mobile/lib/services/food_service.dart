import '../core/api_client.dart';
import '../models/food_models.dart';

class FoodService {
  final ApiClient api;
  final String? familyProfileId;

  const FoodService(this.api, {this.familyProfileId});

  Future<FoodAnalysisViewData> analyzeLabelImage({
    required String filePath,
    String? productName,
    String? barcode,
  }) async {
    if (barcode != null && barcode.trim().isNotEmpty) {
      final fused = await api.postMultipart(
        '/products/fuse-image',
        fileField: 'file',
        filePath: filePath,
        fields: {'barcode': barcode.trim()},
        authenticated: false,
      );
      final rec = await _tryEvaluateSavedProfile(productPayload: fused);
      return FoodAnalysisViewData.fromProductEnvelope(fused, recommendation: rec);
    }

    final fields = <String, String>{};
    if (productName != null && productName.trim().isNotEmpty) {
      fields['product_name'] = productName.trim();
    }
    final analysis = await api.postMultipart(
      '/analysis/label-image',
      fileField: 'file',
      filePath: filePath,
      fields: fields.isEmpty ? null : fields,
      authenticated: false,
    );
    final rec = await _tryEvaluateSavedProfile(
      productName: analysis['product_name']?.toString() ?? productName,
      ingredientsText: (analysis['ingredients_extracted'] as List?)?.join(', '),
      productPayload: analysis,
    );
    return FoodAnalysisViewData.fromLabelAnalysis(
      analysis,
      recommendation: rec,
      fallbackName: productName,
    );
  }

  Future<FoodAnalysisViewData> analyzeLabelText({
    String? productName,
    required String ingredientsText,
    required String nutritionText,
  }) async {
    final analysis = await api.postJson(
      '/analysis/label-text',
      {
        if (productName != null && productName.trim().isNotEmpty) 'product_name': productName.trim(),
        'ingredients_text': ingredientsText.trim(),
        'nutrition_text': nutritionText.trim(),
        'source': 'manual_entry',
        'default_status': 'provisional_ocr',
      },
      authenticated: false,
    );
    final rec = await _tryEvaluateSavedProfile(
      productName: productName,
      ingredientsText: ingredientsText,
      nutritionText: nutritionText,
      productPayload: analysis,
    );
    return FoodAnalysisViewData.fromLabelAnalysis(
      analysis,
      recommendation: rec,
      fallbackName: productName,
    );
  }

  Future<FoodAnalysisViewData> saveManualProduct({
    required String name,
    String? brand,
    String? barcode,
    String? ingredientsText,
    String? nutritionText,
  }) async {
    // Save product record if name is provided, then run full label-text analysis + recommendation.
    final manualResp = await api.postJson(
      '/products/manual',
      {
        'name': name.trim(),
        if (brand != null && brand.trim().isNotEmpty) 'brand': brand.trim(),
        if (barcode != null && barcode.trim().isNotEmpty) 'barcode': barcode.trim(),
        if (ingredientsText != null && ingredientsText.trim().isNotEmpty) 'ingredients_text': ingredientsText.trim(),
      },
      authenticated: false,
    );

    final analysis = await api.postJson(
      '/analysis/label-text',
      {
        'product_name': name.trim(),
        'ingredients_text': (ingredientsText ?? '').trim(),
        'nutrition_text': (nutritionText ?? '').trim(),
        'source': 'manual_entry',
        'default_status': 'provisional_ocr',
      },
      authenticated: false,
    );

    final product = (manualResp['product'] as Map?)?.cast<String, dynamic>() ?? manualResp;
    final rec = await _tryEvaluateSavedProfile(
      productId: product['id']?.toString(),
      productName: name.trim(),
      ingredientsText: ingredientsText,
      nutritionText: nutritionText,
      productPayload: analysis,
    );

    return FoodAnalysisViewData.fromLabelAnalysis(
      analysis,
      recommendation: rec,
      fallbackName: name.trim(),
    );
  }

  Future<FoodAnalysisViewData> lookupBarcode(String barcode) async {
    final envelope = await api.getJson('/products/barcode/${Uri.encodeComponent(barcode.trim())}');
    final product = (envelope['product'] as Map?)?.cast<String, dynamic>() ?? <String, dynamic>{};
    final rec = await _tryEvaluateSavedProfile(
      productId: product['id']?.toString(),
      barcode: barcode.trim(),
      productPayload: envelope,
    );
    return FoodAnalysisViewData.fromProductEnvelope(envelope, recommendation: rec);
  }

  Future<List<ProductSearchItem>> searchProducts(String query) async {
    final resp = await api.getJson(
      '/products/search',
      query: {'q': query.trim(), 'page': '1', 'page_size': '15'},
    );
    final rawList = (resp['results'] as List?) ?? (resp['items'] as List?) ?? const [];
    return rawList
        .whereType<Map>()
        .map((e) => ProductSearchItem.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  Future<FoodAnalysisViewData> evaluateCatalogItem(ProductSearchItem item) async {
    if (item.barcode != null && item.barcode!.isNotEmpty) {
      return lookupBarcode(item.barcode!);
    }
    final rec = await _tryEvaluateSavedProfile(
      productId: item.id,
      productName: item.name,
      productPayload: item.raw,
    );
    return FoodAnalysisViewData.fromProductEnvelope(item.raw, recommendation: rec);
  }

  Future<RecommendationResult?> _tryEvaluateSavedProfile({
    String? productId,
    String? barcode,
    String? productName,
    String? ingredientsText,
    String? nutritionText,
    Map<String, dynamic>? productPayload,
  }) async {
    try {
      final resp = await api.postJson(
        '/recommendations/evaluate-saved-profile',
        {
          if (productId != null) 'product_id': productId,
          if (barcode != null && barcode.isNotEmpty) 'barcode': barcode,
          if (productName != null && productName.isNotEmpty) 'product_name': productName,
          if (ingredientsText != null && ingredientsText.isNotEmpty) 'ingredients_text': ingredientsText,
          if (nutritionText != null && nutritionText.isNotEmpty) 'nutrition_text': nutritionText,
          if (productPayload != null) 'product_payload': productPayload,
          if (familyProfileId != null && familyProfileId!.isNotEmpty) 'family_profile_id': familyProfileId,
          'include_alternatives': true,
        },
        authenticated: true,
      );
      return RecommendationResult.fromJson(resp);
    } on ApiException {
      return null;
    }
  }
}
