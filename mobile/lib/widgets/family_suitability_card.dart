import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import 'common_widgets.dart';

class FamilySuitabilityCard extends StatefulWidget {
  final AppState appState;
  final Map<String, dynamic> productPayload;

  const FamilySuitabilityCard({
    super.key,
    required this.appState,
    required this.productPayload,
  });

  @override
  State<FamilySuitabilityCard> createState() => _FamilySuitabilityCardState();
}

class _FamilySuitabilityCardState extends State<FamilySuitabilityCard> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!widget.appState.isAuthenticated) {
      setState(() {
        _loading = false;
        _error =
            'Sign in to evaluate this product for your saved family profiles.';
      });
      return;
    }
    try {
      final result = await widget.appState.api.postJson(
        '/recommendations/evaluate-family?lang=${widget.appState.languageCode}',
        {'product_payload': widget.productPayload},
      );
      if (mounted) setState(() => _result = result);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _grantFamilyConsent() async {
    final granted = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Family profile consent'),
        content: const Text(
          'Use saved family names and sensitive screening details, including allergies and conditions, '
          'to evaluate this product for each person? You can revoke this consent in profile settings.',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Not now')),
          FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Agree and analyze')),
        ],
      ),
    );
    if (granted != true) return;
    try {
      await widget.appState.setFamilyProfilesConsent(true);
      if (mounted) {
        setState(() {
          _loading = true;
          _error = null;
        });
        await _load();
      }
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading) {
      return SmartFoodCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Family suitability', style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            const LinearProgressIndicator(),
          ],
        ),
      );
    }

    if (_error != null) {
      return SmartFoodCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Family suitability unavailable',
                style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(_error!),
            TextButton.icon(
              onPressed: () {
                setState(() {
                  _loading = true;
                  _error = null;
                });
                _load();
              },
              icon: const Icon(Icons.refresh),
              label: const Text('Retry'),
            ),
          ],
        ),
      );
    }

    final result = _result ?? const <String, dynamic>{};
    final profiles = (result['profiles'] as List? ?? const [])
        .whereType<Map>()
        .map((item) => item.cast<String, dynamic>())
        .toList();
    final warnings =
        List<String>.from(result['allergy_warning_profiles'] ?? const []);

    return SmartFoodCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Family suitability',
              style: theme.textTheme.titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          VerdictBadge(
              verdict: (result['overall_verdict'] as String?) ??
                  'VERIFY BEFORE BUYING'),
          const SizedBox(height: 6),
          Text(
            (result['overall_summary'] as String?) ??
                'Family analysis is unavailable.',
            style: TextStyle(
              color: warnings.isNotEmpty ? theme.colorScheme.error : null,
              fontWeight: warnings.isNotEmpty ? FontWeight.w600 : null,
            ),
          ),
          if (result['family_consent_required'] == true) ...[
            const SizedBox(height: 8),
            Text(
              'Saved family profiles are not included until you consent.',
              style: TextStyle(color: theme.colorScheme.tertiary),
            ),
            OutlinedButton.icon(
              onPressed: _grantFamilyConsent,
              icon: const Icon(Icons.privacy_tip_outlined),
              label: const Text('Review consent and analyze family'),
            ),
          ],
          if (profiles.isNotEmpty) ...[
            const Divider(height: 20),
            for (final profile in profiles) ...[
              Semantics(
                label:
                    '${profile['profile_label'] ?? 'Family member'} verdict: ${profile['verdict'] ?? 'unavailable'}',
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      (profile['allergy_concerns'] as List? ?? const [])
                              .isNotEmpty
                          ? Icons.warning_amber_rounded
                          : Icons.person_outline,
                      color: (profile['allergy_concerns'] as List? ?? const [])
                              .isNotEmpty
                          ? theme.colorScheme.error
                          : theme.colorScheme.primary,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${profile['profile_label'] ?? 'Profile'} — ${profile['verdict'] ?? 'VERIFY BEFORE BUYING'}',
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          if (profile['simple_explanation'] != null)
                            Text(profile['simple_explanation'].toString()),
                          for (final concern
                              in (profile['allergy_concerns'] as List? ??
                                  const []))
                            if (concern is Map && concern['reason'] != null)
                              Padding(
                                padding: const EdgeInsets.only(top: 4),
                                child: Text(
                                  'Allergy warning: ${concern['reason']}',
                                  style: TextStyle(
                                      color: theme.colorScheme.error,
                                      fontWeight: FontWeight.w600),
                                ),
                              ),
                          for (final reason in List<String>.from(
                              profile['main_reasons'] ?? const []))
                            Text('• $reason'),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
            ],
          ],
          Text(
            (result['disclaimer'] as String?) ??
                'Each profile is evaluated independently.',
            style: theme.textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}
