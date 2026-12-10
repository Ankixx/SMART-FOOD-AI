import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';

import '../core/api_client.dart';
import '../models/customer_models.dart';

class CustomerService {
  final ApiClient api;

  const CustomerService(this.api);

  // --- Consents, Health & Family Profiles ---

  Future<List<PrivacyConsentModel>> getConsents() async {
    final resp = await api.getJson('/customer/consents', authenticated: true);
    final list = resp['data'] as List? ?? const [];
    return list.whereType<Map>().map((e) => PrivacyConsentModel.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<PrivacyConsentModel> updateConsent({required String consentType, required bool granted}) async {
    final resp = await api.putJson(
      '/customer/consents',
      {'consent_type': consentType, 'granted': granted},
      authenticated: true,
    );
    return PrivacyConsentModel.fromJson(resp);
  }

  Future<HealthProfileModel?> getHealthProfile() async {
    final resp = await api.getJson('/customer/health-profile', authenticated: true);
    if (resp.containsKey('data') && resp['data'] == null) {
      return null;
    }
    return HealthProfileModel.fromJson(resp);
  }

  Future<HealthProfileModel> upsertHealthProfile({
    required bool consentGranted,
    int? age,
    double? weightKg,
    double? heightCm,
    required List<String> conditions,
    required List<String> allergies,
    required List<String> dietaryPreferences,
    required List<String> healthGoals,
  }) async {
    final resp = await api.putJson(
      '/customer/health-profile',
      {
        'consent_granted': consentGranted,
        if (age != null) 'age': age,
        if (weightKg != null) 'weight_kg': weightKg,
        if (heightCm != null) 'height_cm': heightCm,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      },
      authenticated: true,
    );
    return HealthProfileModel.fromJson(resp);
  }

  Future<void> deleteHealthProfile() async {
    await api.deleteJson('/customer/health-profile', authenticated: true);
  }

  Future<List<FamilyProfileModel>> getFamilyProfiles() async {
    final resp = await api.getJson('/customer/family-profiles', authenticated: true);
    final list = resp['data'] as List? ?? const [];
    return list.whereType<Map>().map((e) => FamilyProfileModel.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<FamilyProfileModel> createFamilyProfile({
    required String memberName,
    required String relationshipLabel,
    int? age,
    required List<String> conditions,
    required List<String> allergies,
    required List<String> dietaryPreferences,
    required List<String> healthGoals,
  }) async {
    final resp = await api.postJson(
      '/customer/family-profiles',
      {
        'member_name': memberName,
        'relationship_label': relationshipLabel,
        if (age != null) 'age': age,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      },
      authenticated: true,
    );
    return FamilyProfileModel.fromJson(resp);
  }

  Future<FamilyProfileModel> updateFamilyProfile({
    required String id,
    required String memberName,
    required String relationshipLabel,
    int? age,
    required List<String> conditions,
    required List<String> allergies,
    required List<String> dietaryPreferences,
    required List<String> healthGoals,
  }) async {
    final resp = await api.patchJson(
      '/customer/family-profiles/$id',
      {
        'member_name': memberName,
        'relationship_label': relationshipLabel,
        'age': age,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      },
      authenticated: true,
    );
    return FamilyProfileModel.fromJson(resp);
  }

  Future<void> deleteFamilyProfile(String id) async {
    await api.deleteJson('/customer/family-profiles/$id', authenticated: true);
  }

  // --- Scan History ---

  Future<List<ScanHistoryItem>> getHistory() async {
    final resp = await api.getJson('/recommendations/history', authenticated: true);
    final list = resp['data'] as List? ?? const [];
    return list.whereType<Map>().map((e) => ScanHistoryItem.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<ScanHistoryDetail> getHistoryDetail(String scanId) async {
    final resp = await api.getJson('/recommendations/history/$scanId', authenticated: true);
    return ScanHistoryDetail.fromJson(resp);
  }

  Future<void> deleteScanHistory(String scanId) async {
    await api.deleteJson('/recommendations/history/$scanId', authenticated: true);
  }

  Future<ScanInsightsModel> getInsights() async {
    final resp = await api.getJson('/recommendations/insights', authenticated: true);
    return ScanInsightsModel.fromJson(resp);
  }

  // --- Notifications ---

  Future<({List<NotificationItemModel> items, int unreadCount})> getNotifications() async {
    final resp = await api.getJson('/notifications', authenticated: true);
    final raw = resp['items'] as List? ?? const [];
    return (
      items: raw.whereType<Map>().map((e) => NotificationItemModel.fromJson(e.cast<String, dynamic>())).toList(),
      unreadCount: (resp['unread_count'] as num?)?.toInt() ?? 0,
    );
  }

  Future<void> markNotificationRead(String id) async {
    await api.patchJson('/notifications/$id/read', {}, authenticated: true);
  }

  // --- Compare & Alternatives ---

  Future<Map<String, dynamic>> compareProducts({
    List<String> productIds = const [],
    List<String> barcodes = const [],
    List<Map<String, dynamic>> inlineProducts = const [],
  }) async {
    return api.postJson(
      '/recommendations/compare',
      {
        if (productIds.isNotEmpty) 'product_ids': productIds,
        if (barcodes.isNotEmpty) 'barcodes': barcodes,
        if (inlineProducts.isNotEmpty) 'inline_products': inlineProducts,
      },
      authenticated: true,
    );
  }

  Future<Map<String, dynamic>> getPersonalizedAlternatives({
    String? productId,
    String? barcode,
    Map<String, dynamic>? productPayload,
  }) async {
    return api.postJson(
      '/recommendations/alternatives',
      {
        if (productId != null) 'product_id': productId,
        if (barcode != null && barcode.isNotEmpty) 'barcode': barcode,
        if (productPayload != null) 'product_payload': productPayload,
        'limit': 6,
        'include_live_off': true,
      },
      authenticated: true,
    );
  }

  // --- Wellness (Medicine, Lab Report, Medical Document) ---

  Future<Map<String, dynamic>> scanMedicinePackaging(String filePath) async {
    return api.postMultipart(
      '/wellness/medicine-scan',
      fileField: 'file',
      filePath: filePath,
      authenticated: true,
    );
  }

  Future<Map<String, dynamic>> analyzeLabReport({
    required bool consentGranted,
    String? filePath,
    String? manualText,
  }) async {
    if (filePath != null) {
      return api.postMultipart(
        '/wellness/lab-report',
        fileField: 'file',
        filePath: filePath,
        fields: {
          'consent_granted': consentGranted.toString(),
          if (manualText != null && manualText.trim().isNotEmpty) 'manual_text': manualText.trim(),
        },
        authenticated: true,
      );
    }
    throw const ApiException(400, 'Please select a lab report image to analyze.');
  }

  Future<Map<String, dynamic>> extractMedicalDocument({
    required bool consentGranted,
    required String filePath,
  }) async {
    return api.postMultipart(
      '/wellness/medical-document',
      fileField: 'file',
      filePath: filePath,
      fields: {'consent_granted': consentGranted.toString()},
      authenticated: true,
    );
  }

  // --- Saved Products ---

  Future<List<SavedProductItem>> getSavedProducts() async {
    final resp = await api.getJson('/saved-products', query: {'limit': '50', 'offset': '0'}, authenticated: true);
    final list = resp['items'] as List? ?? const [];
    return list.whereType<Map>().map((e) => SavedProductItem.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<SavedProductItem> saveProduct({required String productId, String? notes}) async {
    final resp = await api.postJson(
      '/saved-products',
      {'product_id': productId, if (notes != null && notes.isNotEmpty) 'notes': notes},
      authenticated: true,
    );
    return SavedProductItem.fromJson(resp);
  }

  Future<SavedProductItem> updateSavedProductNotes({required String savedId, String? notes}) async {
    final resp = await api.patchJson(
      '/saved-products/$savedId',
      {'notes': notes},
      authenticated: true,
    );
    return SavedProductItem.fromJson(resp);
  }

  Future<void> deleteSavedProduct(String savedId) async {
    await api.deleteJson('/saved-products/$savedId', authenticated: true);
  }

  // --- Grocery Lists ---

  Future<List<GroceryListModel>> getGroceryLists() async {
    final resp = await api.getJson('/grocery/lists', query: {'limit': '50', 'offset': '0'}, authenticated: true);
    final list = resp['items'] as List? ?? const [];
    return list.whereType<Map>().map((e) => GroceryListModel.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<GroceryListModel> createGroceryList(String name) async {
    final resp = await api.postJson('/grocery/lists', {'name': name}, authenticated: true);
    return GroceryListModel.fromJson(resp);
  }

  Future<GroceryListModel> getGroceryListDetail(String listId) async {
    final resp = await api.getJson('/grocery/lists/$listId', authenticated: true);
    return GroceryListModel.fromJson(resp);
  }

  Future<void> deleteGroceryList(String listId) async {
    await api.deleteJson('/grocery/lists/$listId', authenticated: true);
  }

  Future<GroceryItemModel> addGroceryItem({
    required String listId,
    String? productId,
    String? customName,
    String? quantity,
    double quantityCount = 1.0,
    String? unitPrice,
  }) async {
    final resp = await api.postJson(
      '/grocery/lists/$listId/items',
      {
        if (productId != null) 'product_id': productId,
        if (customName != null && customName.trim().isNotEmpty) 'custom_name': customName.trim(),
        if (quantity != null && quantity.trim().isNotEmpty) 'quantity': quantity.trim(),
        'quantity_count': quantityCount,
        if (unitPrice != null && unitPrice.trim().isNotEmpty) 'unit_price': unitPrice.trim(),
        'currency': 'INR',
      },
      authenticated: true,
    );
    return GroceryItemModel.fromJson(resp);
  }

  Future<GroceryItemModel> updateGroceryItem({
    required String listId,
    required String itemId,
    String? quantity,
    double? quantityCount,
    String? unitPrice,
    bool clearPrice = false,
    bool? isChecked,
  }) async {
    final body = <String, dynamic>{};
    if (quantity != null) body['quantity'] = quantity;
    if (quantityCount != null) body['quantity_count'] = quantityCount;
    if (clearPrice) {
      body['unit_price'] = null;
    } else if (unitPrice != null) {
      body['unit_price'] = unitPrice;
    }
    if (isChecked != null) body['is_checked'] = isChecked;

    final resp = await api.patchJson('/grocery/lists/$listId/items/$itemId', body, authenticated: true);
    return GroceryItemModel.fromJson(resp);
  }

  Future<void> deleteGroceryItem({required String listId, required String itemId}) async {
    await api.deleteJson('/grocery/lists/$listId/items/$itemId', authenticated: true);
  }

  // --- PDF Analysis Reports ---

  Future<SavedReportItem> createReport({
    String? scanId,
    String? productName,
    required String language,
    bool includeHealthProfile = false,
    Map<String, dynamic>? analysisPayload,
  }) async {
    final resp = await api.postJson(
      '/reports',
      {
        if (scanId != null) 'scan_id': scanId,
        if (productName != null && productName.isNotEmpty) 'product_name': productName,
        'language': language,
        'include_health_profile': includeHealthProfile,
        if (scanId == null && analysisPayload != null) 'analysis_payload': analysisPayload,
      },
      authenticated: true,
    );
    return SavedReportItem.fromJson(resp);
  }

  Future<List<SavedReportItem>> getReports() async {
    final resp = await api.getJson('/reports', query: {'limit': '50', 'offset': '0'}, authenticated: true);
    final list = resp['items'] as List? ?? const [];
    return list.whereType<Map>().map((e) => SavedReportItem.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<File> downloadReportPdf({required String reportId, required String reportCode}) async {
    final Uint8List bytes = await api.getBytes('/reports/$reportId/pdf', authenticated: true);
    final dir = await getTemporaryDirectory();
    final file = File('${dir.path}/$reportCode.pdf');
    await file.writeAsBytes(bytes, flush: true);
    return file;
  }

  Future<void> deleteReport(String reportId) async {
    await api.deleteJson('/reports/$reportId', authenticated: true);
  }

  // --- Complaints ---

  Future<List<ComplaintItem>> getComplaints() async {
    final resp = await api.getJson('/complaints', query: {'limit': '50', 'offset': '0'}, authenticated: true);
    final list = resp['items'] as List? ?? const [];
    return list.whereType<Map>().map((e) => ComplaintItem.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<ComplaintItem> createComplaint({
    String? productId,
    String? scanId,
    String? productName,
    String? brand,
    String? barcode,
    required String category,
    required String description,
    List<String> identifiedConcerns = const [],
  }) async {
    final resp = await api.postJson(
      '/complaints',
      {
        if (productId != null) 'product_id': productId,
        if (scanId != null) 'scan_id': scanId,
        if (productName != null && productName.isNotEmpty) 'product_name': productName,
        if (brand != null && brand.isNotEmpty) 'brand': brand,
        if (barcode != null && barcode.isNotEmpty) 'barcode': barcode,
        'category': category,
        'description': description,
        'identified_concerns': identifiedConcerns,
      },
      authenticated: true,
    );
    return ComplaintItem.fromJson(resp);
  }

  Future<ComplaintItem> uploadComplaintEvidence({required String complaintId, required String filePath}) async {
    final resp = await api.postMultipart(
      '/complaints/$complaintId/evidence',
      fileField: 'file',
      filePath: filePath,
      authenticated: true,
    );
    return ComplaintItem.fromJson(resp);
  }
}
