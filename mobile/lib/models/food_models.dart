class NutrientEntry {
  final String name;
  final double? value;
  final String unit;
  final String basis;
  final String status; // unavailable | verified | provisional_ocr | calculated
  final String source;
  final double? confidence;
  final String? warning;

  const NutrientEntry({
    required this.name,
    required this.value,
    required this.unit,
    required this.basis,
    required this.status,
    required this.source,
    this.confidence,
    this.warning,
  });

  factory NutrientEntry.fromJson(String key, Map<String, dynamic> json) {
    final rawVal = json['value'];
    final rawConf = json['confidence'];
    return NutrientEntry(
      name: key,
      value: rawVal is num ? rawVal.toDouble() : null,
      unit: (json['unit'] ?? '').toString(),
      basis: (json['basis'] ?? 'per_100g').toString(),
      status: (json['status'] ?? (rawVal == null ? 'unavailable' : 'provisional_ocr')).toString(),
      source: (json['source'] ?? 'unknown').toString(),
      confidence: rawConf is num ? rawConf.toDouble() : null,
      warning: json['warning']?.toString(),
    );
  }
}

class AdditiveInfo {
  final String code;
  final String? eCode;
  final String name;
  final String functionalClass;
  final String purposeExplanation;

  const AdditiveInfo({
    required this.code,
    this.eCode,
    required this.name,
    required this.functionalClass,
    required this.purposeExplanation,
  });

  factory AdditiveInfo.fromJson(Map<String, dynamic> json) {
    return AdditiveInfo(
      code: (json['code'] ?? '').toString(),
      eCode: json['e_code']?.toString(),
      name: (json['name'] ?? 'Additive').toString(),
      functionalClass: (json['functional_class'] ?? 'Food additive').toString(),
      purposeExplanation: (json['purpose_explanation'] ?? '').toString(),
    );
  }
}

class AllergenInfo {
  final String code;
  final String name;
  final String declarationType;
  final List<String> matchedTerms;
  final String? severityNotes;

  const AllergenInfo({
    required this.code,
    required this.name,
    required this.declarationType,
    required this.matchedTerms,
    this.severityNotes,
  });

  factory AllergenInfo.fromJson(Map<String, dynamic> json) {
    return AllergenInfo(
      code: (json['code'] ?? '').toString(),
      name: (json['name'] ?? '').toString(),
      declarationType: (json['declaration_type'] ?? 'explicit').toString(),
      matchedTerms: (json['matched_terms'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      severityNotes: json['severity_notes']?.toString(),
    );
  }
}

class NovaPrediction {
  final String status;
  final int? novaClass;
  final double? confidence;
  final double? minConfidence;
  final String? modelVersion;
  final bool isOfficialCertification;
  final String? note;

  const NovaPrediction({
    required this.status,
    this.novaClass,
    this.confidence,
    this.minConfidence,
    this.modelVersion,
    this.isOfficialCertification = false,
    this.note,
  });

  bool get isReliable => status == 'predicted' && novaClass != null;

  String get displayValue => isReliable ? 'NOVA $novaClass' : 'Unavailable';

  String get displaySubtitle {
    if (isReliable) {
      return confidence != null
          ? 'ML confidence: ${(confidence! * 100).toStringAsFixed(0)}%'
          : 'Predicted';
    }
    if (status == 'low_confidence') {
      final confPct = confidence != null ? '${(confidence! * 100).toStringAsFixed(0)}%' : 'low';
      return 'Abstained (ML confidence $confPct below threshold)';
    }
    if (status == 'model_unavailable') {
      return 'ML model unavailable';
    }
    return note ?? 'Insufficient ingredients data';
  }

  factory NovaPrediction.fromJson(Map<String, dynamic>? json, {int? flatClass, double? flatConfidence}) {
    if (json == null) {
      if (flatClass != null) {
        return NovaPrediction(
          status: 'predicted',
          novaClass: flatClass,
          confidence: flatConfidence,
        );
      }
      return const NovaPrediction(status: 'unavailable');
    }
    final rawClass = json['nova_class'] ?? json['predicted_class'] ?? flatClass;
    final parsedClass = rawClass is num ? rawClass.toInt() : int.tryParse(rawClass?.toString() ?? '');
    final rawConf = json['confidence'] ?? flatConfidence;
    final parsedConf = rawConf is num ? rawConf.toDouble() : null;
    final rawMinConf = json['min_confidence'];
    final parsedMinConf = rawMinConf is num ? rawMinConf.toDouble() : null;
    final status = (json['status'] ?? (parsedClass != null ? 'predicted' : 'unavailable')).toString();

    return NovaPrediction(
      status: status,
      novaClass: status == 'predicted' ? parsedClass : null,
      confidence: parsedConf,
      minConfidence: parsedMinConf,
      modelVersion: json['model_version']?.toString(),
      isOfficialCertification: json['is_official_certification'] == true,
      note: json['note']?.toString(),
    );
  }
}

class NutritionGradePrediction {
  final String status;
  final String? grade;
  final double? confidence;
  final String? modelVersion;
  final bool isOfficialCertification;
  final String? note;

  const NutritionGradePrediction({
    required this.status,
    this.grade,
    this.confidence,
    this.modelVersion,
    this.isOfficialCertification = false,
    this.note,
  });

  bool get isReliable => status == 'predicted' && grade != null && grade!.isNotEmpty;

  String get displayValue => isReliable ? 'Grade $grade' : 'Unavailable';

  String get displaySubtitle {
    if (isReliable) {
      return confidence != null
          ? 'ML confidence: ${(confidence! * 100).toStringAsFixed(0)}%'
          : 'Predicted';
    }
    if (status == 'model_unavailable') {
      return 'ML model unavailable';
    }
    if (status == 'unavailable_for_basis') {
      return note ?? 'Requires per-100g or per-100ml values';
    }
    if (status == 'low_confidence') {
      final confPct = confidence != null ? '${(confidence! * 100).toStringAsFixed(0)}%' : 'low';
      return 'Abstained (ML confidence $confPct below threshold)';
    }
    return note ?? 'Insufficient nutrition data';
  }

  factory NutritionGradePrediction.fromJson(
    Map<String, dynamic>? json, {
    String? flatGrade,
    double? flatConfidence,
  }) {
    if (json == null) {
      if (flatGrade != null && flatGrade.isNotEmpty) {
        return NutritionGradePrediction(
          status: 'predicted',
          grade: flatGrade,
          confidence: flatConfidence,
        );
      }
      return const NutritionGradePrediction(status: 'unavailable');
    }

    final dynamic rawGrade = json['grade'] ?? json['predicted_grade'] ?? flatGrade;
    final String? parsedGrade = rawGrade is String && rawGrade.trim().isNotEmpty ? rawGrade.trim() : null;
    final rawConf = json['confidence'] ?? flatConfidence;
    final parsedConf = rawConf is num ? rawConf.toDouble() : null;
    final status = (json['status'] ?? (parsedGrade != null ? 'predicted' : 'unavailable')).toString();

    return NutritionGradePrediction(
      status: status,
      grade: status == 'predicted' ? parsedGrade : null,
      confidence: parsedConf,
      modelVersion: json['model_version']?.toString(),
      isOfficialCertification: json['is_official_certification'] == true,
      note: json['note']?.toString(),
    );
  }
}

class MlPredictionSummary {
  final NovaPrediction nova;
  final NutritionGradePrediction nutritionGradePred;

  const MlPredictionSummary({
    required this.nova,
    required this.nutritionGradePred,
  });

  int? get novaClass => nova.novaClass;
  double? get novaConfidence => nova.confidence;
  String? get nutritionGrade => nutritionGradePred.grade;
  double? get gradeConfidence => nutritionGradePred.confidence;

  factory MlPredictionSummary.fromJson(Map<String, dynamic>? json) {
    if (json == null) {
      return const MlPredictionSummary(
        nova: NovaPrediction(status: 'unavailable'),
        nutritionGradePred: NutritionGradePrediction(status: 'unavailable'),
      );
    }

    final novaMap = json['nova'] is Map ? (json['nova'] as Map).cast<String, dynamic>() : null;
    final gradeMap = json['nutrition_grade'] is Map ? (json['nutrition_grade'] as Map).cast<String, dynamic>() : null;

    final flatNova = json['nova_class'] is num ? (json['nova_class'] as num).toInt() : null;
    final flatNovaConf = json['nova_confidence'] is num ? (json['nova_confidence'] as num).toDouble() : null;
    final flatGrade = json['nutrition_grade'] is String ? json['nutrition_grade'] as String : null;
    final flatGradeConf = json['grade_confidence'] is num ? (json['grade_confidence'] as num).toDouble() : null;

    return MlPredictionSummary(
      nova: NovaPrediction.fromJson(novaMap, flatClass: flatNova, flatConfidence: flatNovaConf),
      nutritionGradePred: NutritionGradePrediction.fromJson(
        gradeMap,
        flatGrade: flatGrade,
        flatConfidence: flatGradeConf,
      ),
    );
  }
}

class AlternativeProduct {
  final String? productId;
  final String? barcode;
  final String name;
  final String? brand;
  final String? nutritionGrade;
  final int? novaClass;
  final String? reason;

  const AlternativeProduct({
    this.productId,
    this.barcode,
    required this.name,
    this.brand,
    this.nutritionGrade,
    this.novaClass,
    this.reason,
  });

  factory AlternativeProduct.fromJson(Map<String, dynamic> json) {
    final rawNova = json['nova_class'];
    return AlternativeProduct(
      productId: json['product_id']?.toString() ?? json['id']?.toString(),
      barcode: json['barcode']?.toString(),
      name: (json['name'] ?? json['product_name'] ?? 'Alternative Product').toString(),
      brand: json['brand']?.toString(),
      nutritionGrade: json['nutrition_grade']?.toString(),
      novaClass: rawNova is num ? rawNova.toInt() : int.tryParse(rawNova?.toString() ?? ''),
      reason: json['reason']?.toString() ?? json['comparison_summary']?.toString(),
    );
  }
}

class RecommendationResult {
  final String? scanId;
  final String verdict;
  final String explanation;
  final List<String> mainConcerns;
  final List<String> personalizedReasons;
  final List<String> missingInformation;
  final String suggestedNextAction;
  final List<AlternativeProduct> alternatives;
  final MlPredictionSummary? mlPredictions;

  const RecommendationResult({
    this.scanId,
    required this.verdict,
    required this.explanation,
    required this.mainConcerns,
    required this.personalizedReasons,
    required this.missingInformation,
    required this.suggestedNextAction,
    required this.alternatives,
    this.mlPredictions,
  });

  factory RecommendationResult.fromJson(Map<String, dynamic> json) {
    final rawAlts = json['alternatives'] as List? ?? const [];
    return RecommendationResult(
      scanId: json['scan_id']?.toString(),
      verdict: (json['verdict'] ?? 'VERIFY BEFORE BUYING').toString(),
      explanation: (json['explanation'] ?? '').toString(),
      mainConcerns: (json['main_concerns'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      personalizedReasons: (json['personalized_reasons'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      missingInformation: (json['missing_information'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      suggestedNextAction: (json['suggested_next_action'] ?? '').toString(),
      alternatives: rawAlts
          .whereType<Map>()
          .map((e) => AlternativeProduct.fromJson(e.cast<String, dynamic>()))
          .toList(),
      mlPredictions: json['ml_predictions'] is Map
          ? MlPredictionSummary.fromJson((json['ml_predictions'] as Map).cast<String, dynamic>())
          : null,
    );
  }
}

class ProductSearchItem {
  final String? id;
  final String? barcode;
  final String name;
  final String? brand;
  final String? category;
  final String? quantityText;
  final String source;
  final Map<String, dynamic> raw;

  const ProductSearchItem({
    this.id,
    this.barcode,
    required this.name,
    this.brand,
    this.category,
    this.quantityText,
    required this.source,
    required this.raw,
  });

  factory ProductSearchItem.fromJson(Map<String, dynamic> json) {
    return ProductSearchItem(
      id: json['id']?.toString() ?? json['product_id']?.toString(),
      barcode: json['barcode']?.toString(),
      name: (json['name'] ?? json['product_name'] ?? 'Unnamed Product').toString(),
      brand: json['brand']?.toString(),
      category: json['category']?.toString(),
      quantityText: json['quantity_text']?.toString(),
      source: (json['source_primary'] ?? json['source'] ?? 'catalog').toString(),
      raw: json,
    );
  }
}

class LabelMetadata {
  final String? fssaiLicense;
  final String? barcodeDetected;
  final String? netQuantity;
  final String? mfgDate;
  final String? expiryDate;
  final String? expiryRaw;
  final bool expiryDateAmbiguous;
  final bool? isExpired;

  const LabelMetadata({
    this.fssaiLicense,
    this.barcodeDetected,
    this.netQuantity,
    this.mfgDate,
    this.expiryDate,
    this.expiryRaw,
    this.expiryDateAmbiguous = false,
    this.isExpired,
  });

  bool get hasAny =>
      fssaiLicense != null ||
      barcodeDetected != null ||
      netQuantity != null ||
      mfgDate != null ||
      expiryDate != null ||
      expiryDateAmbiguous;

  factory LabelMetadata.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const LabelMetadata();
    return LabelMetadata(
      fssaiLicense: json['fssai_license']?.toString(),
      barcodeDetected: json['barcode_detected']?.toString(),
      netQuantity: json['net_quantity']?.toString(),
      mfgDate: json['mfg_date']?.toString(),
      expiryDate: json['expiry_date']?.toString(),
      expiryRaw: json['expiry_raw']?.toString(),
      expiryDateAmbiguous: json['expiry_date_ambiguous'] == true,
      isExpired: json['is_expired'] is bool ? json['is_expired'] as bool : null,
    );
  }
}

class FoodAnalysisViewData {
  final String? productId;
  final String? barcode;
  final String productName;
  final String? brand;
  final String dataStatusLabel; // confirmed | provisional_ocr | unavailable
  final String? ocrEngineUsed;
  final double? ocrConfidence;
  final String? rawOcrText;
  final LabelMetadata? labelMetadata;
  final String? equivalentBasis;
  final String? ingredientsText;
  final List<String> ingredientsExtracted;
  final List<AdditiveInfo> additives;
  final List<AllergenInfo> explicitAllergens;
  final List<AllergenInfo> precautionaryAllergens;
  final String nutritionBasis;
  final double? servingSizeG;
  final double? completenessRatio;
  final List<NutrientEntry> nutrients;
  final MlPredictionSummary mlPredictions;
  final RecommendationResult? recommendation;
  final List<String> warnings;
  final List<String> disclaimers;
  final Map<String, dynamic> rawPayload;

  const FoodAnalysisViewData({
    this.productId,
    this.barcode,
    required this.productName,
    this.brand,
    required this.dataStatusLabel,
    this.ocrEngineUsed,
    this.ocrConfidence,
    this.rawOcrText,
    this.labelMetadata,
    this.equivalentBasis,
    this.ingredientsText,
    required this.ingredientsExtracted,
    required this.additives,
    required this.explicitAllergens,
    required this.precautionaryAllergens,
    required this.nutritionBasis,
    this.servingSizeG,
    this.completenessRatio,
    required this.nutrients,
    required this.mlPredictions,
    this.recommendation,
    required this.warnings,
    required this.disclaimers,
    required this.rawPayload,
  });

  factory FoodAnalysisViewData.fromLabelAnalysis(
    Map<String, dynamic> json, {
    RecommendationResult? recommendation,
    String? fallbackName,
  }) {
    final ocr = (json['ocr_summary'] as Map?)?.cast<String, dynamic>();
    final nutrition = (json['nutrition'] as Map?)?.cast<String, dynamic>() ?? <String, dynamic>{};
    final rawNutrients = (nutrition['nutrients'] as Map?)?.cast<String, dynamic>() ?? <String, dynamic>{};
    final nutrients = rawNutrients.entries
        .where((e) => e.value is Map)
        .map((e) => NutrientEntry.fromJson(e.key, (e.value as Map).cast<String, dynamic>()))
        .toList();

    final mlRaw = json['ml_predictions'];
    final ml = MlPredictionSummary.fromJson(mlRaw is Map ? mlRaw.cast<String, dynamic>() : null);
    final effectiveMl = (mlRaw is Map) ? ml : (recommendation?.mlPredictions ?? ml);

    final ingredients = (json['ingredients_extracted'] as List?)?.map((e) => e.toString()).toList() ?? const [];

    final metaRaw = json['label_metadata'];
    final labelMeta = metaRaw is Map ? LabelMetadata.fromJson(metaRaw.cast<String, dynamic>()) : null;

    final rawName = json['product_name']?.toString().trim();
    final safeName = (rawName != null && rawName.isNotEmpty)
        ? rawName
        : ((fallbackName != null && fallbackName.trim().isNotEmpty) ? fallbackName.trim() : 'Unknown Product');

    return FoodAnalysisViewData(
      productName: safeName,
      dataStatusLabel: ocr != null ? 'provisional_ocr' : 'provisional',
      ocrEngineUsed: ocr?['selected_engine']?.toString(),
      ocrConfidence: ocr?['mean_confidence'] is num ? (ocr!['mean_confidence'] as num).toDouble() : null,
      rawOcrText: ocr?['raw_text']?.toString(),
      labelMetadata: labelMeta,
      equivalentBasis: nutrition['equivalent_basis']?.toString(),
      ingredientsText: ingredients.isNotEmpty ? ingredients.join(', ') : null,
      ingredientsExtracted: ingredients,
      additives: (json['additives_detected'] as List?)
              ?.whereType<Map>()
              .map((e) => AdditiveInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      explicitAllergens: (json['explicit_allergens'] as List?)
              ?.whereType<Map>()
              .map((e) => AllergenInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      precautionaryAllergens: (json['precautionary_allergens'] as List?)
              ?.whereType<Map>()
              .map((e) => AllergenInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      nutritionBasis: (nutrition['basis_detected'] ?? 'per_100g').toString(),
      servingSizeG: nutrition['serving_size_g'] is num ? (nutrition['serving_size_g'] as num).toDouble() : null,
      completenessRatio:
          nutrition['completeness_ratio'] is num ? (nutrition['completeness_ratio'] as num).toDouble() : null,
      nutrients: nutrients,
      mlPredictions: effectiveMl,
      recommendation: recommendation,
      warnings: (json['warnings'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      disclaimers: (json['disclaimers'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      rawPayload: json,
    );
  }

  factory FoodAnalysisViewData.fromProductEnvelope(
    Map<String, dynamic> envelope, {
    RecommendationResult? recommendation,
  }) {
    final product = (envelope['product'] as Map?)?.cast<String, dynamic>() ?? envelope;
    final analysis = (envelope['analysis'] as Map?)?.cast<String, dynamic>() ??
        (product['analysis'] as Map?)?.cast<String, dynamic>();

    final nutritionMap = (product['nutrition'] as Map?)?.cast<String, dynamic>() ??
        (analysis?['nutrition'] as Map?)?.cast<String, dynamic>() ??
        <String, dynamic>{};
    final rawNutrients = (nutritionMap['nutrients'] as Map?)?.cast<String, dynamic>() ??
        (product['nutrients'] as Map?)?.cast<String, dynamic>() ??
        <String, dynamic>{};
    final nutrients = rawNutrients.entries
        .where((e) => e.value is Map)
        .map((e) => NutrientEntry.fromJson(e.key, (e.value as Map).cast<String, dynamic>()))
        .toList();

    final mlSource = (analysis?['ml_predictions'] as Map?)?.cast<String, dynamic>() ??
        (product['ml_predictions'] as Map?)?.cast<String, dynamic>();
    final ml = MlPredictionSummary.fromJson(mlSource);
    final effectiveMl = (ml.novaClass != null || ml.nutritionGrade != null)
        ? ml
        : (recommendation?.mlPredictions ?? ml);

    final ingredientsRaw = (product['ingredients_raw'] ?? product['ingredients_text'])?.toString();
    final extracted = (analysis?['ingredients_extracted'] as List?)?.map((e) => e.toString()).toList() ??
        (ingredientsRaw != null && ingredientsRaw.trim().isNotEmpty
            ? ingredientsRaw.split(',').map((s) => s.trim()).where((s) => s.isNotEmpty).toList()
            : const <String>[]);

    final metaRaw = envelope['label_metadata'] ?? product['label_metadata'] ?? analysis?['label_metadata'];
    final labelMeta = metaRaw is Map ? LabelMetadata.fromJson(metaRaw.cast<String, dynamic>()) : null;
    final ocr = (envelope['ocr_summary'] as Map?)?.cast<String, dynamic>();

    final rawProdName = (product['name'] ?? product['product_name'])?.toString().trim();
    final safeProdName = (rawProdName != null && rawProdName.isNotEmpty) ? rawProdName : 'Unknown Product';

    return FoodAnalysisViewData(
      productId: product['id']?.toString() ?? product['product_id']?.toString(),
      barcode: product['barcode']?.toString(),
      productName: safeProdName,
      brand: product['brand']?.toString(),
      dataStatusLabel: (product['verification_status'] ?? 'provisional').toString(),
      ocrEngineUsed: ocr?['selected_engine']?.toString(),
      ocrConfidence: ocr?['mean_confidence'] is num ? (ocr!['mean_confidence'] as num).toDouble() : null,
      rawOcrText: ocr?['raw_text']?.toString(),
      labelMetadata: labelMeta,
      equivalentBasis: nutritionMap['equivalent_basis']?.toString(),
      ingredientsText: ingredientsRaw,
      ingredientsExtracted: extracted,
      additives: (analysis?['additives_detected'] as List?)
              ?.whereType<Map>()
              .map((e) => AdditiveInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      explicitAllergens: (analysis?['explicit_allergens'] as List?)
              ?.whereType<Map>()
              .map((e) => AllergenInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      precautionaryAllergens: (analysis?['precautionary_allergens'] as List?)
              ?.whereType<Map>()
              .map((e) => AllergenInfo.fromJson(e.cast<String, dynamic>()))
              .toList() ??
          const [],
      nutritionBasis: (product['nutrition_basis'] ?? nutritionMap['basis_detected'] ?? 'per_100g').toString(),
      servingSizeG: product['serving_size_g'] is num ? (product['serving_size_g'] as num).toDouble() : null,
      completenessRatio:
          nutritionMap['completeness_ratio'] is num ? (nutritionMap['completeness_ratio'] as num).toDouble() : null,
      nutrients: nutrients,
      mlPredictions: effectiveMl,
      recommendation: recommendation,
      warnings: (envelope['warnings'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      disclaimers: (analysis?['disclaimers'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      rawPayload: envelope,
    );
  }
}
