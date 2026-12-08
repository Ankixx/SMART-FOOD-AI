import 'package:flutter/material.dart';
import '../core/app_state.dart';
import '../core/l10n.dart';
import '../widgets/common_widgets.dart';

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
      // Tab 0: Home
      ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            '${l10n.t('welcome')}, ${user?.name ?? 'Guest'}',
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 4),
          Text(l10n.t('tagline'), style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: 16),
          const VerdictBadge(verdict: 'BUY — CONDITIONAL CHOICE'),
          const SizedBox(height: 16),
          SmartFoodCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: const [
                Text('Milestone 5A Core Ready', style: TextStyle(fontWeight: FontWeight.bold)),
                SizedBox(height: 6),
                Text(
                  'Authentication, session persistence, Material 3 light/dark themes, and English/Kannada/Hindi localization are active. Barcode, OCR, recommendations, grocery estimates, PDF reports, and complaints connect in Milestones 5B–5E.',
                ),
              ],
            ),
          ),
        ],
      ),
      // Tab 1: History
      const EmptyStateView(
        icon: Icons.history,
        title: 'Scan & Recommendation History',
        subtitle: 'Your food label scans and verdicts will appear here (Milestone 5D).',
      ),
      // Tab 2: Scan
      const EmptyStateView(
        icon: Icons.qr_code_scanner,
        title: 'Barcode & Label Scanner',
        subtitle: 'Camera barcode and OCR label scanning connect in Milestone 5B.',
      ),
      // Tab 3: Saved
      const EmptyStateView(
        icon: Icons.bookmark_border,
        title: 'Saved Products & Reports',
        subtitle: 'Favorites, grocery lists, and downloaded PDF reports appear here (Milestone 5D).',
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
          const SizedBox(height: 14),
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
