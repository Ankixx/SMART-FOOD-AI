import 'package:flutter/material.dart';
import '../core/app_state.dart';
import '../widgets/common_widgets.dart';
import 'ai_assistant_screen.dart';
import 'barcode_scanner_screen.dart';
import 'family_profiles_screen.dart';
import 'health_profile_screen.dart';
import 'label_scanner_screen.dart';
import 'product_comparison_screen.dart';
import 'product_search_screen.dart';

class HomeDashboardScreen extends StatelessWidget {
  final AppState appState;
  final void Function(int tabIndex) onNavigateTab;

  const HomeDashboardScreen({
    super.key,
    required this.appState,
    required this.onNavigateTab,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = appState.l10n;
    final user = appState.user;

    final quickActions = [
      (
        icon: Icons.qr_code_scanner_rounded,
        label: 'Barcode Scan',
        color: const Color(0xFF059669),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => BarcodeScannerScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.document_scanner_outlined,
        label: 'Label OCR',
        color: const Color(0xFF0284C7),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => LabelScannerScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.photo_library_outlined,
        label: 'Gallery Upload',
        color: const Color(0xFF7C3AED),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => LabelScannerScreen(appState: appState, startWithGallery: true)),
        ),
      ),
      (
        icon: Icons.search_rounded,
        label: 'Product Search',
        color: const Color(0xFFD97706),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => ProductSearchScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.edit_note_rounded,
        label: 'Manual Entry',
        color: const Color(0xFF0D9488),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => LabelScannerScreen(appState: appState, startManualMode: true)),
        ),
      ),
      (
        icon: Icons.favorite_outline,
        label: 'Health Profile',
        color: const Color(0xFFDC2626),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => HealthProfileScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.group_outlined,
        label: 'Family Profiles',
        color: const Color(0xFF2563EB),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => FamilyProfilesScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.smart_toy_outlined,
        label: 'AI Assistant',
        color: const Color(0xFF059669),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => AiAssistantScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.compare_arrows_rounded,
        label: 'Compare Foods',
        color: const Color(0xFF0284C7),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => ProductComparisonScreen(appState: appState)),
        ),
      ),
      (
        icon: Icons.history_rounded,
        label: 'Recent Scans',
        color: const Color(0xFF475569),
        onTap: () => onNavigateTab(1),
      ),
    ];

    return RefreshIndicator(
      onRefresh: appState.loadCustomerContext,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            '${l10n.t('welcome')}, ${user?.name ?? 'Guest'}',
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 4),
          Text(l10n.t('tagline'), style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: 16),

          // Active Profile Switcher Card
          SmartFoodCard(
            child: Row(
              children: [
                CircleAvatar(
                  backgroundColor: Theme.of(context).colorScheme.primaryContainer,
                  child: Icon(Icons.person_outline, color: Theme.of(context).colorScheme.primary),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Active Screening Profile', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                      const SizedBox(height: 2),
                      Text(appState.activeProfileLabel, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                    ],
                  ),
                ),
                PopupMenuButton<String?>(
                  tooltip: 'Switch Profile',
                  onSelected: (id) => appState.selectActiveFamilyProfile(id),
                  itemBuilder: (ctx) => [
                    const PopupMenuItem<String?>(
                      value: null,
                      child: Text('Personal / General Profile'),
                    ),
                    ...appState.familyProfiles.map(
                      (fp) => PopupMenuItem<String?>(
                        value: fp.id,
                        child: Text('${fp.memberName} (${fp.relationshipLabel})'),
                      ),
                    ),
                  ],
                  child: Chip(
                    label: const Text('Switch'),
                    avatar: const Icon(Icons.swap_horiz, size: 16),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),

          Text('Quick Actions', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 10),
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: quickActions.length,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              mainAxisSpacing: 10,
              crossAxisSpacing: 10,
              childAspectRatio: 2.1,
            ),
            itemBuilder: (ctx, i) {
              final act = quickActions[i];
              return SmartFoodCard(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                onTap: act.onTap,
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: act.color.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Icon(act.icon, color: act.color, size: 22),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        act.label,
                        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 20),

          Text('Recent Scans', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          if (appState.recentScans.isEmpty)
            const SmartFoodCard(
              child: Text('No scans recorded yet. Scan a barcode or food label to get a personalized recommendation.'),
            )
          else
            ...appState.recentScans.take(4).map(
              (s) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        (s['product_name'] as String?) ?? 'Scanned Product',
                        style: const TextStyle(fontWeight: FontWeight.bold),
                      ),
                      const SizedBox(height: 6),
                      if (s['verdict'] != null) VerdictBadge(verdict: s['verdict'] as String),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
