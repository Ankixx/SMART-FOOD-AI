import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'app_state.dart';

class CopilotMessage {
  final String id;
  final bool isUser;
  final String text;
  final String? intent;
  final String? verdict;
  final List<String> citations;
  final DateTime timestamp;
  final bool isError;

  const CopilotMessage({
    required this.id,
    required this.isUser,
    required this.text,
    this.intent,
    this.verdict,
    this.citations = const [],
    required this.timestamp,
    this.isError = false,
  });
}

class CopilotContext {
  final String? productName;
  final String? productId;
  final String? barcode;
  final String? scanId;
  final Map<String, dynamic>? productPayload;

  const CopilotContext({
    this.productName,
    this.productId,
    this.barcode,
    this.scanId,
    this.productPayload,
  });

  String get label {
    if (productName != null && productName!.trim().isNotEmpty) {
      return productName!.trim();
    }
    if (barcode != null && barcode!.trim().isNotEmpty) {
      return 'Barcode $barcode';
    }
    return 'General Food & Wellness';
  }
}

class CopilotController extends ChangeNotifier {
  final AppState appState;

  bool _isOpen = false;
  bool _isSending = false;
  String? _lastError;
  String? _lastFailedQuestion;
  CopilotContext _context = const CopilotContext();
  final List<CopilotMessage> _messages = [];

  CopilotController(this.appState);

  bool get isOpen => _isOpen;
  bool get isSending => _isSending;
  String? get lastError => _lastError;
  CopilotContext get contextInfo => _context;
  List<CopilotMessage> get messages => List.unmodifiable(_messages);

  List<String> get suggestedQuestions {
    if (_context.productPayload != null || _context.scanId != null || _context.productId != null) {
      return const [
        'Is this product suitable for my profile?',
        'Explain the ingredients.',
        'Does this contain added sugar?',
        'Explain my nutrition grade.',
        'Suggest a suitable alternative.',
      ];
    }
    return const [
      'What does E412 mean?',
      'What is INS 322?',
      'How do I read NOVA classification?',
      'How does SmartFood AI handle missing nutrients?',
    ];
  }

  void setContext(CopilotContext ctx) {
    _context = ctx;
    notifyListeners();
  }

  void open({CopilotContext? withContext}) {
    if (withContext != null) {
      _context = withContext;
    }
    _isOpen = true;
    notifyListeners();
  }

  void minimize() {
    _isOpen = false;
    notifyListeners();
  }

  void close() {
    _isOpen = false;
    notifyListeners();
  }

  void clearConversation() {
    _messages.clear();
    _lastError = null;
    _lastFailedQuestion = null;
    notifyListeners();
  }

  void newConversation({CopilotContext? withContext}) {
    _messages.clear();
    _lastError = null;
    _lastFailedQuestion = null;
    if (withContext != null) {
      _context = withContext;
    }
    notifyListeners();
  }

  Future<void> retryLast() async {
    if (_lastFailedQuestion != null) {
      final q = _lastFailedQuestion!;
      _lastFailedQuestion = null;
      await sendMessage(q);
    }
  }

  Future<void> sendMessage(String rawText) async {
    final question = rawText.trim();
    if (question.isEmpty || _isSending) return;

    _lastError = null;
    _lastFailedQuestion = null;
    _messages.add(
      CopilotMessage(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        isUser: true,
        text: question,
        timestamp: DateTime.now(),
      ),
    );
    _isSending = true;
    notifyListeners();

    try {
      final body = <String, dynamic>{
        'question': question,
        'include_alternatives': true,
        if (_context.scanId != null) 'scan_id': _context.scanId,
        if (_context.productId != null) 'product_id': _context.productId,
        if (_context.barcode != null && _context.barcode!.isNotEmpty) 'barcode': _context.barcode,
        if (_context.productPayload != null && _context.scanId == null) 'product_payload': _context.productPayload,
        if (appState.selectedFamilyProfileId != null)
          'family_profile_id': appState.selectedFamilyProfileId
        else
          'use_saved_profile': true,
      };

      final resp = await appState.api.postJson(
        '/recommendations/assistant',
        body,
        authenticated: appState.isAuthenticated,
      );

      final answer = (resp['answer'] ?? 'No response generated.').toString();
      final citations = (resp['citations'] as List?)?.map((e) => e.toString()).toList() ?? const <String>[];
      _messages.add(
        CopilotMessage(
          id: '${DateTime.now().microsecondsSinceEpoch}_a',
          isUser: false,
          text: answer,
          intent: resp['intent']?.toString(),
          verdict: resp['verdict']?.toString(),
          citations: citations,
          timestamp: DateTime.now(),
        ),
      );
    } on ApiException catch (e) {
      _lastError = e.message;
      _lastFailedQuestion = question;
      _messages.add(
        CopilotMessage(
          id: '${DateTime.now().microsecondsSinceEpoch}_err',
          isUser: false,
          text: e.message,
          timestamp: DateTime.now(),
          isError: true,
        ),
      );
    } finally {
      _isSending = false;
      notifyListeners();
    }
  }
}
