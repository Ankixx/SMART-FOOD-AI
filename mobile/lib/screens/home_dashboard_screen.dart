import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/app_state.dart';
import '../core/copilot_controller.dart';
import '../core/theme.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';
import 'account_subscreens.dart';
import 'library_hub_screen.dart';
import 'profiles_screen.dart';
import 'product_comparison_screen.dart';
import 'scan_hub_screen.dart';
import 'wellness_screens.dart';

class HomeDashboardScreen extends StatefulWidget {
  final AppState appState;
  final CopilotController copilot;
  final ValueChanged<int> onSwitchTab;

  const HomeDashboardScreen({
    super.key,
    required this.appState,
    required this.copilot,
    required this.onSwitchTab,
  });

  @override
  State<HomeDashboardScreen> createState() => _HomeDashboardScreenState();
}

class _HomeDashboardScreenState extends State<HomeDashboardScreen> {
  static const List<String> _dailyTips = [
    'Check serving size vs. per-100g values before comparing two packaged foods.',
    'Ingredients are listed in descending order by weight — check the first three items first.',
    'Always verify expiry and best-before dates on the physical package before purchasing.',
    'Added sugars can appear under multiple names like sucrose, dextrose, or glucose syrup.',
    'INS / E-numbers identify approved food additives and their technological function (such as emulsifier or stabilizer).',
    'When a label is incomplete, use SmartFood AI manual entry or check the physical pack before deciding.',
  ];

  bool _loading = true;
  ScanInsightsModel? _insights;
  List<ScanHistoryItem> _recent = const [];
  int _unreadNotifs = 0;

  @override
  void initState() {
    super.initState();
    _loadDashboard();
  }

  Future<void> _loadDashboard() async {
    setState(() => _loading = true);
    final service = CustomerService(widget.appState.api);
    try {
      final results = await Future.wait([
        service.getInsights(),
        service.getHistory(),
        service.getNotifications(),
      ]);
      if (!mounted) return;
      setState(() {
        _insights = results[0] as ScanInsightsModel;
        _recent = (results[1] as List<ScanHistoryItem>).take(4).toList();
        _unreadNotifs = (results[2] as ({
          List<NotificationItemModel> items,
          int unreadCount
        }))
            .unreadCount;
      });
    } catch (_) {
      // Keep dashboard usable offline/when empty
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _greeting() {
    final h = DateTime.now().hour;
    if (h < 12) return 'Good morning';
    if (h < 17) return 'Good afternoon';
    return 'Good evening';
  }

  String _initials(String name) {
    final parts =
        name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return 'SF';
    if (parts.length == 1) return parts[0].substring(0, 1).toUpperCase();
    return (parts[0][0] + parts.last[0]).toUpperCase();
  }

  void _openScan(String title, ScanMode mode, {ImageSource? autoPick}) {
    Navigator.of(context)
        .push(
          MaterialPageRoute(
            builder: (_) => ScanFlowPage(
              appState: widget.appState,
              title: title,
              initialMode: mode,
              autoPickSource: autoPick,
            ),
          ),
        )
        .then((_) => _loadDashboard());
  }

  void _openLibrary(LibrarySection section, String title) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: Text(title)),
          body: LibraryHubScreen(
              appState: widget.appState, initialSection: section),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.appState.user;
    final userName = (user?.name ?? 'User').trim();
    final tip = _dailyTips[DateTime.now().day % _dailyTips.length];

    return RefreshIndicator(
      onRefresh: _loadDashboard,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
        children: [
          // Personalized Header
          Row(
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: SmartFoodTheme.primaryEmerald,
                foregroundColor: Colors.white,
                child: Text(_initials(userName),
                    style: const TextStyle(fontWeight: FontWeight.bold)),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${_greeting()}, $userName',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    InkWell(
                      onTap: () => widget.onSwitchTab(3),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.person_pin_circle_outlined,
                              size: 14, color: SmartFoodTheme.secondaryTeal),
                          const SizedBox(width: 4),
                          Flexible(
                            child: Text(
                              'Profile: ${widget.appState.selectedProfileLabel}',
                              style: Theme.of(context)
                                  .textTheme
                                  .bodySmall
                                  ?.copyWith(
                                    color: SmartFoodTheme.secondaryText,
                                    fontWeight: FontWeight.w600,
                                  ),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              Stack(
                children: [
                  IconButton(
                    tooltip: 'Notifications',
                    icon: const Icon(Icons.notifications_outlined),
                    onPressed: () => Navigator.of(context)
                        .push(MaterialPageRoute(
                            builder: (_) =>
                                NotificationsScreen(appState: widget.appState)))
                        .then((_) => _loadDashboard()),
                  ),
                  if (_unreadNotifs > 0)
                    Positioned(
                      right: 8,
                      top: 8,
                      child: Container(
                        padding: const EdgeInsets.all(4),
                        decoration: const BoxDecoration(
                            color: SmartFoodTheme.dangerRed,
                            shape: BoxShape.circle),
                        child: Text(
                          '$_unreadNotifs',
                          style: const TextStyle(
                              color: Colors.white,
                              fontSize: 10,
                              fontWeight: FontWeight.bold),
                        ),
                      ),
                    ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 16),

          // Main Smart Scanner Card
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: SmartFoodTheme.primaryEmerald,
              borderRadius: BorderRadius.circular(22),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: SmartFoodTheme.accentLime.withValues(alpha: 0.2),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: const Icon(Icons.document_scanner_rounded,
                          color: SmartFoodTheme.accentLime, size: 24),
                    ),
                    const SizedBox(width: 12),
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Smart Food Scanner',
                            style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.w700,
                                fontSize: 17),
                          ),
                          SizedBox(height: 2),
                          Text(
                            'Scan labels, barcodes, or upload photos for grounded screening.',
                            style: TextStyle(
                                color: Color(0xFFD2EBE4), fontSize: 12.5),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _ScannerActionChip(
                      icon: Icons.camera_alt_rounded,
                      label: 'Food Label',
                      onTap: () => _openScan('Scan Food Label', ScanMode.image,
                          autoPick: ImageSource.camera),
                    ),
                    _ScannerActionChip(
                      icon: Icons.qr_code_scanner_rounded,
                      label: 'Barcode',
                      onTap: () => _openScan('Scan Barcode', ScanMode.barcode),
                    ),
                    _ScannerActionChip(
                      icon: Icons.photo_library_outlined,
                      label: 'Gallery',
                      onTap: () => _openScan(
                          'Upload Label Image', ScanMode.image,
                          autoPick: ImageSource.gallery),
                    ),
                    _ScannerActionChip(
                      icon: Icons.edit_note_rounded,
                      label: 'Manual',
                      onTap: () =>
                          _openScan('Manual Food Entry', ScanMode.manual),
                    ),
                    _ScannerActionChip(
                      icon: Icons.search_rounded,
                      label: 'Search',
                      onTap: () =>
                          _openScan('Search Products', ScanMode.search),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),

          // Smart Overview (Real Database Stats)
          const SectionHeader(title: 'Smart Overview'),
          const SizedBox(height: 8),
          if (_loading)
            const Row(
              children: [
                Expanded(child: SkeletonBox(height: 74)),
                SizedBox(width: 8),
                Expanded(child: SkeletonBox(height: 74)),
                SizedBox(width: 8),
                Expanded(child: SkeletonBox(height: 74)),
                SizedBox(width: 8),
                Expanded(child: SkeletonBox(height: 74)),
              ],
            )
          else
            Row(
              children: [
                _StatTile(
                  label: 'Scanned',
                  value: '${_insights?.totalScans ?? 0}',
                  color: SmartFoodTheme.primaryEmerald,
                ),
                const SizedBox(width: 8),
                _StatTile(
                  label: 'Suitable',
                  value: '${_insights?.suitableCount ?? 0}',
                  color: SmartFoodTheme.successGreen,
                ),
                const SizedBox(width: 8),
                _StatTile(
                  label: 'Verify',
                  value: '${_insights?.verifyCount ?? 0}',
                  color: SmartFoodTheme.infoBlue,
                ),
                const SizedBox(width: 8),
                _StatTile(
                  label: 'Avoid',
                  value: '${_insights?.avoidCount ?? 0}',
                  color: SmartFoodTheme.dangerRed,
                ),
              ],
            ),
          const SizedBox(height: 18),

          // Compact 10-Item Quick Actions
          const SectionHeader(title: 'Quick Actions'),
          const SizedBox(height: 8),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 8,
            crossAxisSpacing: 8,
            childAspectRatio: 2.55,
            children: [
              _CompactAction(
                icon: Icons.fastfood_outlined,
                label: 'Food Scanner',
                onTap: () => widget.onSwitchTab(2),
              ),
              _CompactAction(
                icon: Icons.medication_outlined,
                label: 'Medicine Scanner',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          MedicineScannerScreen(appState: widget.appState)),
                ),
              ),
              _CompactAction(
                icon: Icons.shopping_cart_outlined,
                label: 'Grocery List',
                onTap: () =>
                    _openLibrary(LibrarySection.grocery, 'Grocery Lists'),
              ),
              _CompactAction(
                icon: Icons.family_restroom_rounded,
                label: 'Family Profiles',
                onTap: () => widget.onSwitchTab(3),
              ),
              _CompactAction(
                icon: Icons.compare_arrows_rounded,
                label: 'Compare Products',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) =>
                        ProductComparisonScreen(appState: widget.appState),
                  ),
                ),
              ),
              _CompactAction(
                icon: Icons.bookmark_outline,
                label: 'Saved Products',
                onTap: () =>
                    _openLibrary(LibrarySection.saved, 'Saved Products'),
              ),
              _CompactAction(
                icon: Icons.favorite_outline,
                label: 'Health Profile',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          ProfilesScreen(appState: widget.appState)),
                ),
              ),
              _CompactAction(
                icon: Icons.picture_as_pdf_outlined,
                label: 'PDF Reports',
                onTap: () => _openLibrary(
                    LibrarySection.reports, 'PDF Analysis Reports'),
              ),
              _CompactAction(
                icon: Icons.auto_awesome_rounded,
                label: 'AI Assistant',
                onTap: () => widget.copilot.open(),
              ),
            ],
          ),
          const SizedBox(height: 18),

          // Recent Scans (Real DB History Only)
          SectionHeader(
            title: 'Recent Scans',
            actionLabel: _recent.isNotEmpty ? 'View All' : null,
            onAction: () => widget.onSwitchTab(1),
          ),
          const SizedBox(height: 8),
          if (!_loading && _recent.isEmpty)
            SmartFoodCard(
              child: Row(
                children: [
                  const Icon(Icons.qr_code_scanner_rounded,
                      color: SmartFoodTheme.secondaryTeal),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Text(
                        'No scans recorded yet. Scan a food label or barcode to see your real history here.'),
                  ),
                ],
              ),
            )
          else
            ..._recent.map(
              (item) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: SmartFoodCard(
                  onTap: () => widget.onSwitchTab(1),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              item.productName ?? 'Analyzed Product',
                              style:
                                  const TextStyle(fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              '${item.sourceType} • ${item.createdAt.split('T').first}',
                              style: Theme.of(context)
                                  .textTheme
                                  .bodySmall
                                  ?.copyWith(
                                      color: SmartFoodTheme.secondaryText),
                            ),
                          ],
                        ),
                      ),
                      if (item.verdict != null)
                        VerdictBadge(verdict: item.verdict!),
                    ],
                  ),
                ),
              ),
            ),
          const SizedBox(height: 16),

          // Daily Health Tip
          SmartFoodCard(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: SmartFoodTheme.secondaryTeal.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Icon(Icons.lightbulb_outline_rounded,
                      color: SmartFoodTheme.primaryEmerald, size: 20),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Daily Food Literacy Tip',
                          style: TextStyle(fontWeight: FontWeight.w700)),
                      const SizedBox(height: 4),
                      Text(tip, style: Theme.of(context).textTheme.bodySmall),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ScannerActionChip extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;

  const _ScannerActionChip(
      {required this.icon, required this.label, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white.withValues(alpha: 0.14),
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 16, color: Colors.white),
              const SizedBox(width: 6),
              Text(label,
                  style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w600,
                      fontSize: 12.5)),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatTile extends StatelessWidget {
  final String label;
  final String value;
  final Color color;

  const _StatTile(
      {required this.label, required this.value, required this.color});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: SmartFoodCard(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 12),
        child: Column(
          children: [
            Text(value,
                style: TextStyle(
                    fontSize: 18, fontWeight: FontWeight.w800, color: color)),
            const SizedBox(height: 2),
            Text(label,
                style: Theme.of(context).textTheme.bodySmall,
                maxLines: 1,
                overflow: TextOverflow.ellipsis),
          ],
        ),
      ),
    );
  }
}

class _CompactAction extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;

  const _CompactAction(
      {required this.icon, required this.label, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return SmartFoodCard(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      onTap: onTap,
      child: Row(
        children: [
          Icon(icon, size: 20, color: Theme.of(context).colorScheme.primary),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              label,
              style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}
