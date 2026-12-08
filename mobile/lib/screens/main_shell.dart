import 'package:flutter/material.dart';
import '../core/app_state.dart';
import '../core/l10n.dart';
import '../widgets/common_widgets.dart';
import 'barcode_scanner_screen.dart';
import 'family_profiles_screen.dart';
import 'health_profile_screen.dart';
import 'home_dashboard_screen.dart';
import 'label_scanner_screen.dart';
import 'product_search_screen.dart';

class MainShell extends StatefulWidget {
  final AppState appState;
  const MainShell({super.key, required this.appState});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final user = widget.appState.user;

    final pages = [
      // Tab 0: Home Dashboard
      HomeDashboardScreen(
        appState: widget.appState,
        onNavigateTab: (i) => setState(() => _tab = i),
      ),
      // Tab 1: History (recent scans preview; full filters & deletion in Milestone 5D)
      widget.appState.recentScans.isEmpty
          ? const EmptyStateView(
              icon: Icons.history,
              title: 'Scan & Recommendation History',
              subtitle: 'Your food label scans and verdicts will appear here.',
            )
          : ListView.separated(
              padding: const EdgeInsets.all(16),
              itemCount: widget.appState.recentScans.length,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (ctx, i) {
                final s = widget.appState.recentScans[i];
                return SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text((s['product_name'] as String?) ?? 'Scanned Product', style: const TextStyle(fontWeight: FontWeight.bold)),
                      const SizedBox(height: 6),
                      if (s['verdict'] != null) VerdictBadge(verdict: s['verdict'] as String),
                    ],
                  ),
                );
              },
            ),
      // Tab 2: Scan Launcher
      ListView(
        padding: const EdgeInsets.all(20),
        children: [
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => BarcodeScannerScreen(appState: widget.appState)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.qr_code_scanner, size: 32),
              title: Text('Scan Barcode', style: TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text('Use camera or enter EAN/UPC barcode manually'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => LabelScannerScreen(appState: widget.appState)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.document_scanner_outlined, size: 32),
              title: Text('Scan Food Label (OCR)', style: TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text('Capture camera or gallery photo, extract & edit text'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => ProductSearchScreen(appState: widget.appState)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.search_rounded, size: 32),
              title: Text('Search Product Database', style: TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text('Search Open Food Facts and cached products'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => LabelScannerScreen(appState: widget.appState, startManualMode: true)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.edit_note, size: 32),
              title: Text('Manual Label Entry', style: TextStyle(fontWeight: FontWeight.bold)),
              subtitle: Text('Enter ingredients and nutrition table manually'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
        ],
      ),
      // Tab 3: Saved
      const EmptyStateView(
        icon: Icons.bookmark_border,
        title: 'Saved Products, Grocery & Reports',
        subtitle: 'Favorites, grocery bill estimates, and PDF reports connect in Milestone 5D.',
      ),
      // Tab 4: Profile & Settings
      ListView(
        padding: const EdgeInsets.all(20),
        children: [
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(user?.name ?? '', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
                const SizedBox(height: 4),
                Text(user?.email ?? ''),
                Text(user?.phone ?? ''),
              ],
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => HealthProfileScreen(appState: widget.appState)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.favorite_outline),
              title: Text('Personal Health Profile'),
              subtitle: Text('Optional conditions, allergies, diet & goals'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
          const SizedBox(height: 10),
          SmartFoodCard(
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => FamilyProfilesScreen(appState: widget.appState)),
            ),
            child: const ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.group_outlined),
              title: Text('Family Profiles'),
              subtitle: Text('Manage independent household screening profiles'),
              trailing: Icon(Icons.chevron_right),
            ),
          ),
          const SizedBox(height: 12),
          SmartFoodCard(
            child: Column(
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(l10n.t('darkMode')),
                  value: widget.appState.themeMode == ThemeMode.dark,
                  onChanged: widget.appState.toggleDarkMode,
                ),
                const Divider(),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(l10n.t('language')),
                  trailing: DropdownButton<String>(
                    value: widget.appState.languageCode,
                    items: AppL10n.supportedLanguages
                        .map((lang) => DropdownMenuItem(value: lang['code'], child: Text(lang['label']!)))
                        .toList(),
                    onChanged: (v) {
                      if (v != null) widget.appState.setLanguage(v);
                    },
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),
          OutlinedButton.icon(
            onPressed: widget.appState.logout,
            icon: const Icon(Icons.logout),
            label: Text(l10n.t('logout')),
          ),
        ],
      ),
    ];

    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('appName'))),
      body: pages[_tab],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.home_outlined), selectedIcon: const Icon(Icons.home), label: l10n.t('navHome')),
          NavigationDestination(icon: const Icon(Icons.history_outlined), selectedIcon: const Icon(Icons.history), label: l10n.t('navHistory')),
          NavigationDestination(icon: const Icon(Icons.qr_code_scanner), label: l10n.t('navScan')),
          NavigationDestination(icon: const Icon(Icons.bookmark_outline), selectedIcon: const Icon(Icons.bookmark), label: l10n.t('navSaved')),
          NavigationDestination(icon: const Icon(Icons.person_outline), selectedIcon: const Icon(Icons.person), label: l10n.t('navProfile')),
        ],
      ),
    );
  }
}
