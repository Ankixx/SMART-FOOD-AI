class PrivacyConsentModel {
  final String consentType;
  final bool granted;
  final String? grantedAt;
  final String? revokedAt;

  const PrivacyConsentModel({
    required this.consentType,
    required this.granted,
    this.grantedAt,
    this.revokedAt,
  });

  factory PrivacyConsentModel.fromJson(Map<String, dynamic> json) {
    return PrivacyConsentModel(
      consentType: (json['consent_type'] ?? '').toString(),
      granted: json['granted'] == true,
      grantedAt: json['granted_at']?.toString(),
      revokedAt: json['revoked_at']?.toString(),
    );
  }
}

class HealthProfileModel {
  final int? age;
  final double? weightKg;
  final double? heightCm;
  final String? bloodGroup;
  final List<String> conditions;
  final List<String> allergies;
  final List<String> dietaryPreferences;
  final List<String> healthGoals;
  final String? updatedAt;

  const HealthProfileModel({
    this.age,
    this.weightKg,
    this.heightCm,
    this.bloodGroup,
    this.conditions = const [],
    this.allergies = const [],
    this.dietaryPreferences = const [],
    this.healthGoals = const [],
    this.updatedAt,
  });

  factory HealthProfileModel.fromJson(Map<String, dynamic> json) {
    return HealthProfileModel(
      age: json['age'] is num ? (json['age'] as num).toInt() : null,
      weightKg: json['weight_kg'] is num ? (json['weight_kg'] as num).toDouble() : null,
      heightCm: json['height_cm'] is num ? (json['height_cm'] as num).toDouble() : null,
      bloodGroup: json['blood_group']?.toString(),
      conditions: _strList(json['conditions']),
      allergies: _strList(json['allergies']),
      dietaryPreferences: _strList(json['dietary_preferences']),
      healthGoals: _strList(json['health_goals']),
      updatedAt: json['updated_at']?.toString(),
    );
  }

  Map<String, dynamic> toScreeningMap(String label) => {
        'profile_label': label,
        'age': age,
        'weight_kg': weightKg,
        'height_cm': heightCm,
        'blood_group': bloodGroup,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      };
}

class FamilyProfileModel {
  final String id;
  final String memberName;
  final String relationshipLabel;
  final int? age;
  final List<String> conditions;
  final List<String> allergies;
  final List<String> dietaryPreferences;
  final List<String> healthGoals;

  const FamilyProfileModel({
    required this.id,
    required this.memberName,
    required this.relationshipLabel,
    this.age,
    this.conditions = const [],
    this.allergies = const [],
    this.dietaryPreferences = const [],
    this.healthGoals = const [],
  });

  factory FamilyProfileModel.fromJson(Map<String, dynamic> json) {
    return FamilyProfileModel(
      id: (json['id'] ?? '').toString(),
      memberName: (json['member_name'] ?? '').toString(),
      relationshipLabel: (json['relationship_label'] ?? '').toString(),
      age: json['age'] is num ? (json['age'] as num).toInt() : null,
      conditions: _strList(json['conditions']),
      allergies: _strList(json['allergies']),
      dietaryPreferences: _strList(json['dietary_preferences']),
      healthGoals: _strList(json['health_goals']),
    );
  }

  Map<String, dynamic> toScreeningMap() => {
        'profile_label': '$memberName ($relationshipLabel)',
        'age': age,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      };
}

class ScanHistoryItem {
  final String scanId;
  final String? productId;
  final String? familyProfileId;
  final String? productName;
  final String? barcode;
  final String scanType;
  final String sourceType;
  final String? ocrEngineUsed;
  final int? novaClass;
  final String? nutritionGrade;
  final List<String> allergens;
  final List<String> additives;
  final String? verdict;
  final String? explanation;
  final List<String> mainConcerns;
  final String createdAt;

  const ScanHistoryItem({
    required this.scanId,
    this.productId,
    this.familyProfileId,
    this.productName,
    this.barcode,
    this.scanType = 'catalog',
    this.sourceType = 'catalog',
    this.ocrEngineUsed,
    this.novaClass,
    this.nutritionGrade,
    this.allergens = const [],
    this.additives = const [],
    this.verdict,
    this.explanation,
    this.mainConcerns = const [],
    required this.createdAt,
  });

  factory ScanHistoryItem.fromJson(Map<String, dynamic> json) {
    return ScanHistoryItem(
      scanId: (json['scan_id'] ?? '').toString(),
      productId: json['product_id']?.toString(),
      familyProfileId: json['family_profile_id']?.toString(),
      productName: json['product_name']?.toString(),
      barcode: json['barcode']?.toString(),
      scanType: (json['scan_type'] ?? 'catalog').toString(),
      sourceType: (json['source_type'] ?? json['scan_type'] ?? 'catalog').toString(),
      ocrEngineUsed: json['ocr_engine_used']?.toString(),
      novaClass: json['nova_class'] is num ? (json['nova_class'] as num).toInt() : null,
      nutritionGrade: json['nutrition_grade']?.toString(),
      allergens: _strList(json['allergens']),
      additives: _strList(json['additives']),
      verdict: json['verdict']?.toString(),
      explanation: json['explanation']?.toString(),
      mainConcerns: _strList(json['main_concerns']),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class ScanInsightsModel {
  final int totalScans;
  final int suitableCount;
  final int cautionCount;
  final int verifyCount;
  final int avoidCount;
  final int weeklyScans;
  final int monthlyScans;
  final List<Map<String, dynamic>> topFlaggedAdditives;
  final List<Map<String, dynamic>> topAllergens;

  const ScanInsightsModel({
    required this.totalScans,
    required this.suitableCount,
    required this.cautionCount,
    required this.verifyCount,
    required this.avoidCount,
    required this.weeklyScans,
    required this.monthlyScans,
    required this.topFlaggedAdditives,
    required this.topAllergens,
  });

  factory ScanInsightsModel.fromJson(Map<String, dynamic> json) {
    return ScanInsightsModel(
      totalScans: (json['total_scans'] as num?)?.toInt() ?? 0,
      suitableCount: (json['suitable_count'] as num?)?.toInt() ?? 0,
      cautionCount: (json['caution_count'] as num?)?.toInt() ?? 0,
      verifyCount: (json['verify_count'] as num?)?.toInt() ?? 0,
      avoidCount: (json['avoid_count'] as num?)?.toInt() ?? 0,
      weeklyScans: (json['weekly_scans'] as num?)?.toInt() ?? 0,
      monthlyScans: (json['monthly_scans'] as num?)?.toInt() ?? 0,
      topFlaggedAdditives: (json['top_flagged_additives'] as List?)
              ?.whereType<Map>()
              .map((e) => e.cast<String, dynamic>())
              .toList() ??
          const [],
      topAllergens: (json['top_allergens'] as List?)
              ?.whereType<Map>()
              .map((e) => e.cast<String, dynamic>())
              .toList() ??
          const [],
    );
  }
}

class NotificationItemModel {
  final String id;
  final String title;
  final String body;
  final String category;
  final bool isRead;
  final String createdAt;

  const NotificationItemModel({
    required this.id,
    required this.title,
    required this.body,
    required this.category,
    required this.isRead,
    required this.createdAt,
  });

  factory NotificationItemModel.fromJson(Map<String, dynamic> json) {
    return NotificationItemModel(
      id: (json['id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      body: (json['body'] ?? '').toString(),
      category: (json['category'] ?? 'general').toString(),
      isRead: json['is_read'] == true,
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class ScanHistoryDetail {
  final String scanId;
  final String? productId;
  final String? productName;
  final String? verdict;
  final String? explanation;
  final List<String> mainReasons;
  final List<String> missingInformation;
  final String? suggestedNextAction;
  final List<Map<String, dynamic>> alternatives;
  final String createdAt;

  const ScanHistoryDetail({
    required this.scanId,
    this.productId,
    this.productName,
    this.verdict,
    this.explanation,
    required this.mainReasons,
    required this.missingInformation,
    this.suggestedNextAction,
    required this.alternatives,
    required this.createdAt,
  });

  factory ScanHistoryDetail.fromJson(Map<String, dynamic> json) {
    return ScanHistoryDetail(
      scanId: (json['scan_id'] ?? '').toString(),
      productId: json['product_id']?.toString(),
      productName: json['product_name']?.toString(),
      verdict: json['verdict']?.toString(),
      explanation: json['explanation']?.toString(),
      mainReasons: _strList(json['main_reasons']),
      missingInformation: _strList(json['missing_information']),
      suggestedNextAction: json['suggested_next_action']?.toString(),
      alternatives: (json['alternatives'] as List?)
              ?.whereType<Map>()
              .map((e) => e.cast<String, dynamic>())
              .toList() ??
          const [],
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class SavedProductItem {
  final String id;
  final String productId;
  final String? notes;
  final String createdAt;
  final String productName;
  final String? brand;
  final String? barcode;
  final String? category;

  const SavedProductItem({
    required this.id,
    required this.productId,
    this.notes,
    required this.createdAt,
    required this.productName,
    this.brand,
    this.barcode,
    this.category,
  });

  factory SavedProductItem.fromJson(Map<String, dynamic> json) {
    final prod = (json['product'] as Map?)?.cast<String, dynamic>() ?? <String, dynamic>{};
    return SavedProductItem(
      id: (json['id'] ?? '').toString(),
      productId: (json['product_id'] ?? '').toString(),
      notes: json['notes']?.toString(),
      createdAt: (json['created_at'] ?? '').toString(),
      productName: (prod['name'] ?? 'Saved Product').toString(),
      brand: prod['brand']?.toString(),
      barcode: prod['barcode']?.toString(),
      category: prod['category']?.toString(),
    );
  }
}

class GroceryItemModel {
  final String id;
  final String groceryListId;
  final String? productId;
  final String customName;
  final String? quantity;
  final double quantityCount;
  final String? unitPrice;
  final String? lineTotal;
  final String currency;
  final String priceSource;
  final bool isChecked;

  const GroceryItemModel({
    required this.id,
    required this.groceryListId,
    this.productId,
    required this.customName,
    this.quantity,
    required this.quantityCount,
    this.unitPrice,
    this.lineTotal,
    required this.currency,
    required this.priceSource,
    required this.isChecked,
  });

  factory GroceryItemModel.fromJson(Map<String, dynamic> json) {
    return GroceryItemModel(
      id: (json['id'] ?? '').toString(),
      groceryListId: (json['grocery_list_id'] ?? '').toString(),
      productId: json['product_id']?.toString(),
      customName: (json['custom_name'] ?? '').toString(),
      quantity: json['quantity']?.toString(),
      quantityCount: json['quantity_count'] is num ? (json['quantity_count'] as num).toDouble() : 1.0,
      unitPrice: json['unit_price']?.toString(),
      lineTotal: json['line_total']?.toString(),
      currency: (json['currency'] ?? 'INR').toString(),
      priceSource: (json['price_source'] ?? 'unavailable').toString(),
      isChecked: json['is_checked'] == true,
    );
  }
}

class GroceryListModel {
  final String id;
  final String name;
  final int totalItems;
  final int checkedItems;
  final int pricedItemsCount;
  final int unpricedItemsCount;
  final String? currency;
  final String? availablePriceSubtotal;
  final List<GroceryItemModel> items;

  const GroceryListModel({
    required this.id,
    required this.name,
    required this.totalItems,
    required this.checkedItems,
    required this.pricedItemsCount,
    required this.unpricedItemsCount,
    this.currency,
    this.availablePriceSubtotal,
    required this.items,
  });

  factory GroceryListModel.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'] as List? ?? const [];
    return GroceryListModel(
      id: (json['id'] ?? '').toString(),
      name: (json['name'] ?? '').toString(),
      totalItems: (json['total_items'] as num?)?.toInt() ?? 0,
      checkedItems: (json['checked_items'] as num?)?.toInt() ?? 0,
      pricedItemsCount: (json['priced_items_count'] as num?)?.toInt() ?? 0,
      unpricedItemsCount: (json['unpriced_items_count'] as num?)?.toInt() ?? 0,
      currency: json['currency']?.toString(),
      availablePriceSubtotal: json['available_price_subtotal']?.toString(),
      items: rawItems.whereType<Map>().map((e) => GroceryItemModel.fromJson(e.cast<String, dynamic>())).toList(),
    );
  }
}

class SavedReportItem {
  final String id;
  final String reportCode;
  final String? scanId;
  final String productName;
  final String language;
  final bool includedHealthProfile;
  final String createdAt;

  const SavedReportItem({
    required this.id,
    required this.reportCode,
    this.scanId,
    required this.productName,
    required this.language,
    required this.includedHealthProfile,
    required this.createdAt,
  });

  factory SavedReportItem.fromJson(Map<String, dynamic> json) {
    return SavedReportItem(
      id: (json['id'] ?? '').toString(),
      reportCode: (json['report_code'] ?? '').toString(),
      scanId: json['scan_id']?.toString(),
      productName: (json['product_name'] ?? '').toString(),
      language: (json['language'] ?? 'en').toString(),
      includedHealthProfile: json['included_health_profile'] == true,
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class ComplaintItem {
  final String id;
  final String ticketCode;
  final String? productName;
  final String? brand;
  final String? barcode;
  final String category;
  final String description;
  final List<String> identifiedConcerns;
  final List<String> evidencePaths;
  final String status;
  final String authorityNotice;
  final String createdAt;

  const ComplaintItem({
    required this.id,
    required this.ticketCode,
    this.productName,
    this.brand,
    this.barcode,
    required this.category,
    required this.description,
    required this.identifiedConcerns,
    required this.evidencePaths,
    required this.status,
    required this.authorityNotice,
    required this.createdAt,
  });

  factory ComplaintItem.fromJson(Map<String, dynamic> json) {
    return ComplaintItem(
      id: (json['id'] ?? '').toString(),
      ticketCode: (json['ticket_code'] ?? '').toString(),
      productName: json['product_name']?.toString(),
      brand: json['brand']?.toString(),
      barcode: json['barcode']?.toString(),
      category: (json['category'] ?? '').toString(),
      description: (json['description'] ?? '').toString(),
      identifiedConcerns: _strList(json['identified_concerns']),
      evidencePaths: _strList(json['evidence_paths']),
      status: (json['status'] ?? 'Submitted').toString(),
      authorityNotice: (json['authority_notice'] ??
              'Internal SmartFood AI record only. Complaints are not automatically submitted to government authorities.')
          .toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

List<String> _strList(dynamic raw) {
  if (raw is List) {
    return raw.map((e) => e.toString()).toList();
  }
  return const [];
}
