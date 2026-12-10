import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';
import 'onboarding_screen.dart';

class NotificationsScreen extends StatefulWidget {
  final AppState appState;
  const NotificationsScreen({super.key, required this.appState});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  late final CustomerService _service;
  bool _loading = true;
  String? _error;
  List<NotificationItemModel> _items = const [];

  @override
  void initState() {
    super.initState();
    _service = CustomerService(widget.appState.api);
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await _service.getNotifications();
      if (mounted) setState(() => _items = res.items);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _markRead(NotificationItemModel item) async {
    if (item.isRead) return;
    try {
      await _service.markNotificationRead(item.id);
      await _load();
    } on ApiException catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Notifications')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? ErrorStateView(message: _error!, onRetry: _load)
              : _items.isEmpty
                  ? const EmptyStateView(
                      icon: Icons.notifications_none_rounded,
                      title: 'No Notifications Yet',
                      subtitle: 'Scan completions, generated reports, and account security alerts will appear here.',
                    )
                  : RefreshIndicator(
                      onRefresh: _load,
                      child: ListView.separated(
                        padding: const EdgeInsets.all(16),
                        itemCount: _items.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 10),
                        itemBuilder: (_, i) {
                          final n = _items[i];
                          return SmartFoodCard(
                            onTap: () => _markRead(n),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Icon(
                                  n.isRead ? Icons.notifications_none : Icons.notifications_active_rounded,
                                  color: n.isRead ? Colors.grey : Theme.of(context).colorScheme.primary,
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(n.title, style: const TextStyle(fontWeight: FontWeight.bold)),
                                      const SizedBox(height: 4),
                                      Text(n.body),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
                    ),
    );
  }
}

class SubscriptionUsageScreen extends StatefulWidget {
  final AppState appState;
  const SubscriptionUsageScreen({super.key, required this.appState});

  @override
  State<SubscriptionUsageScreen> createState() => _SubscriptionUsageScreenState();
}

class _SubscriptionUsageScreenState extends State<SubscriptionUsageScreen> {
  bool _loading = true;
  ScanInsightsModel? _insights;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final ins = await CustomerService(widget.appState.api).getInsights();
      if (mounted) setState(() => _insights = ins);
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Plan & Usage')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const Text('SmartFood Free Plan', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
                          StatusPill(label: 'Active', color: Theme.of(context).colorScheme.primary),
                        ],
                      ),
                      const SizedBox(height: 10),
                      Text('Total Scans Recorded: ${_insights?.totalScans ?? 0}'),
                      Text('Scans This Month: ${_insights?.monthlyScans ?? 0}'),
                      const SizedBox(height: 8),
                      const Text(
                        'All core food scanning, OCR, ML classification, family profiles, grocery lists, and PDF reports are unlocked on the Free plan.',
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
                const SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Future Premium Option', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                      SizedBox(height: 6),
                      Text(
                        'Payment integration is not enabled in this academic build. Future Premium features are informational only and no purchases are processed.',
                      ),
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}

class SupportInfoScreen extends StatelessWidget {
  final AppState appState;
  const SupportInfoScreen({super.key, required this.appState});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Help, Tour & About')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('SmartFood AI', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
                const SizedBox(height: 4),
                const Text('Version 0.1.0+1 • Know What You Eat. Choose What You Buy.'),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute(builder: (_) => OnboardingScreen(appState: appState)),
                  ),
                  icon: const Icon(Icons.explore_outlined),
                  label: const Text('Launch App Tour'),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          const SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Prototype & Medical Disclaimers', style: TextStyle(fontWeight: FontWeight.bold)),
                SizedBox(height: 6),
                Text('• SmartFood AI provides informational food label analysis and screening only.'),
                SizedBox(height: 4),
                Text('• ML predictions (NOVA group and Nutrition Grade) are automated estimates, not official certifications.'),
                SizedBox(height: 4),
                Text('• Missing nutrients remain unavailable (null) and are never zero-filled.'),
                SizedBox(height: 4),
                Text('• Consult a qualified healthcare professional or registered dietitian for medical or allergy-critical advice.'),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
