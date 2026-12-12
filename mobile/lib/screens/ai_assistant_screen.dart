import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';

class _ChatMessage {
  final bool isUser;
  final String text;
  final String? verdict;
  final List<String> citations;
  final String? providerStatus;

  const _ChatMessage({
    required this.isUser,
    required this.text,
    this.verdict,
    this.citations = const [],
    this.providerStatus,
  });
}

class AiAssistantScreen extends StatefulWidget {
  final AppState appState;
  final Map<String, dynamic>? product;
  final List<Map<String, dynamic>> comparisonProducts;

  const AiAssistantScreen({
    super.key,
    required this.appState,
    this.product,
    this.comparisonProducts = const [],
  });

  @override
  State<AiAssistantScreen> createState() => _AiAssistantScreenState();
}

class _AiAssistantScreenState extends State<AiAssistantScreen> {
  static const _suggestedQuestions = [
    'Should I buy this product?',
    'Why is this product flagged?',
    'Does this product contain my allergens?',
    'What does this ingredient mean?',
    'What is INS 330?',
    'Why is this product classified as NOVA 4?',
    'Does this product match my dietary preferences?',
    'What information is missing?',
    'Are there healthier alternatives?',
    'Which product better suits my selected profile?',
  ];

  final _inputCtrl = TextEditingController();
  final List<_ChatMessage> _messages = [];
  bool _loading = false;
  bool _externalAiConsent = false;
  String? _lastFailedQuestion;
  String? _error;

  @override
  void dispose() {
    _inputCtrl.dispose();
    super.dispose();
  }

  Future<void> _sendQuestion(String rawQuestion) async {
    final q = rawQuestion.trim();
    if (q.isEmpty || _loading) return;
    final history = _messages
        .take(12)
        .map((message) => {
              'role': message.isUser ? 'user' : 'assistant',
              'content': message.text,
            })
        .toList();

    setState(() {
      _messages.add(_ChatMessage(isUser: true, text: q));
      _inputCtrl.clear();
      _loading = true;
      _error = null;
      _lastFailedQuestion = null;
    });

    try {
      final res =
          await widget.appState.api.postJson('/recommendations/assistant', {
        'question': q,
        if (widget.product != null) 'product_payload': widget.product,
        if (widget.appState.activeScreeningProfileMap != null)
          'profile': widget.appState.activeScreeningProfileMap,
        if (widget.comparisonProducts.length >= 2)
          'comparison_inline_products': widget.comparisonProducts,
        'include_alternatives': widget.product != null,
        'conversation_history': history,
        'external_ai_consent': _externalAiConsent,
      });

      if (!mounted) return;
      setState(() {
        _messages.add(
          _ChatMessage(
            isUser: false,
            text: (res['answer'] as String?) ?? 'No response returned.',
            verdict: res['verdict'] as String?,
            citations: List<String>.from(res['citations'] ?? const []),
            providerStatus:
                res['provider_status'] as String? ?? 'local_fallback',
          ),
        );
      });
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _lastFailedQuestion = q;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Failed to reach AI Food Assistant.';
          _lastFailedQuestion = q;
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _providerLabel(String? status) {
    switch (status) {
      case 'conversational':
        return 'Gemini · grounded with selected data';
      case 'unavailable_fallback':
      case 'empty_response_fallback':
        return 'Gemini unavailable · local answer used';
      case 'safety_fallback':
        return 'Safety-focused local answer';
      default:
        return 'Local grounded response';
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final prodName = (widget.product?['name'] as String?) ??
        (widget.product?['product_name'] as String?);

    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.t('aiAssistant')),
        actions: [
          if (_messages.isNotEmpty)
            IconButton(
              tooltip: l10n.t('clearChat'),
              icon: const Icon(Icons.delete_sweep_outlined),
              onPressed: () => setState(() {
                _messages.clear();
                _error = null;
                _lastFailedQuestion = null;
              }),
            ),
        ],
      ),
      body: Column(
        children: [
          // Context Header
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            child: Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                Chip(
                  avatar: const Icon(Icons.person_outline, size: 16),
                  label: Text('Profile: ${widget.appState.activeProfileLabel}'),
                ),
                if (prodName != null)
                  Chip(
                    avatar: const Icon(Icons.inventory_2_outlined, size: 16),
                    label: Text(prodName, overflow: TextOverflow.ellipsis),
                  ),
              ],
            ),
          ),
          // Suggested Questions
          SizedBox(
            height: 44,
            child: ListView.separated(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              scrollDirection: Axis.horizontal,
              itemCount: _suggestedQuestions.length,
              separatorBuilder: (_, __) => const SizedBox(width: 8),
              itemBuilder: (ctx, i) {
                final q = _suggestedQuestions[i];
                return ActionChip(
                  label: Text(q, style: const TextStyle(fontSize: 12)),
                  onPressed: _loading ? null : () => _sendQuestion(q),
                );
              },
            ),
          ),
          CheckboxListTile(
            dense: true,
            contentPadding: const EdgeInsets.symmetric(horizontal: 16),
            value: _externalAiConsent,
            onChanged: _loading
                ? null
                : (value) =>
                    setState(() => _externalAiConsent = value ?? false),
            title: const Text('Allow optional Gemini Copilot'),
            subtitle: const Text(
              'If enabled on the server, this sends your question, conversation and selected product/profile context. Otherwise local answers are used.',
            ),
          ),
          const Divider(height: 12),

          // Conversation List
          Expanded(
            child: _messages.isEmpty
                ? const EmptyStateView(
                    icon: Icons.smart_toy_outlined,
                    title: 'Grounded AI Food Assistant',
                    subtitle:
                        'Ask about ingredients, INS/E additives, allergens, NOVA class, missing info, or purchase verdicts. Answers strictly use real label data.',
                  )
                : ListView.builder(
                    padding: const EdgeInsets.all(16),
                    itemCount: _messages.length,
                    itemBuilder: (ctx, idx) {
                      final msg = _messages[idx];
                      return Align(
                        alignment: msg.isUser
                            ? Alignment.centerRight
                            : Alignment.centerLeft,
                        child: Container(
                          margin: const EdgeInsets.only(bottom: 10),
                          padding: const EdgeInsets.all(12),
                          constraints: const BoxConstraints(maxWidth: 320),
                          decoration: BoxDecoration(
                            color: msg.isUser
                                ? Theme.of(context).colorScheme.primaryContainer
                                : Theme.of(context)
                                    .colorScheme
                                    .surfaceContainerHighest,
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              if (!msg.isUser && msg.verdict != null) ...[
                                VerdictBadge(verdict: msg.verdict!),
                                const SizedBox(height: 6),
                              ],
                              Text(msg.text),
                              if (!msg.isUser &&
                                  msg.providerStatus != null) ...[
                                const SizedBox(height: 4),
                                Text(
                                  _providerLabel(msg.providerStatus),
                                  style: Theme.of(context).textTheme.labelSmall,
                                ),
                              ],
                              if (!msg.isUser && msg.citations.isNotEmpty) ...[
                                const SizedBox(height: 6),
                                Text(
                                  'Sources: ${msg.citations.join(', ')}',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ],
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),

          if (_loading) const LinearProgressIndicator(),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              child: Row(
                children: [
                  Expanded(
                      child: Text(_error!,
                          style: const TextStyle(
                              color: Color(0xFFDC2626), fontSize: 12))),
                  if (_lastFailedQuestion != null)
                    TextButton(
                      onPressed: () => _sendQuestion(_lastFailedQuestion!),
                      child: const Text('Retry'),
                    ),
                ],
              ),
            ),

          // Input Bar
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 6, 16, 12),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _inputCtrl,
                      onSubmitted: _sendQuestion,
                      decoration: InputDecoration(
                        hintText: l10n.t('askQuestionHint'),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.filled(
                    onPressed:
                        _loading ? null : () => _sendQuestion(_inputCtrl.text),
                    icon: const Icon(Icons.send_rounded),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
