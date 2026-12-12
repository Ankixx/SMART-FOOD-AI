import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/copilot_controller.dart';
import '../core/l10n.dart';
import '../core/theme.dart';
import '../services/customer_service.dart';
import '../widgets/api_server_dialog.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_overlay.dart';
import 'account_subscreens.dart';
import 'complaint_form_screen.dart';
import 'history_screen.dart';
import 'home_dashboard_screen.dart';
import 'library_hub_screen.dart';
import 'profiles_screen.dart';
import 'product_comparison_screen.dart';
import 'scan_hub_screen.dart';
import 'wellness_screens.dart';

class MainShell extends StatefulWidget {
  final AppState appState;
  const MainShell({super.key, required this.appState});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _tab = 0;
  late final CopilotController _copilot;

  @override
  void initState() {
    super.initState();
    _copilot = CopilotController(widget.appState);
  }

  @override
  void dispose() {
    _copilot.dispose();
    super.dispose();
  }

  void _openLibrarySection(LibrarySection section, String title) {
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

  Future<void> _confirmDeleteAccount() async {
    final passCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete Account'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
                'This permanently deletes your SmartFood AI account, scans, and profile data. Enter your password to confirm.'),
            const SizedBox(height: 10),
            TextField(
              controller: passCtrl,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Password'),
            ),
          ],
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: SmartFoodTheme.dangerRed),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok == true && passCtrl.text.isNotEmpty) {
      try {
        await widget.appState.deleteAccount(passCtrl.text);
      } on ApiException catch (e) {
        if (mounted)
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.appState.l10n;
    final titles = [
      l10n.t('appName'),
      l10n.t('navHistory'),
      'Smart Scanner',
      l10n.t('navFamily'),
      l10n.t('navProfile'),
    ];

    final pages = [
      HomeDashboardScreen(
        appState: widget.appState,
        copilot: _copilot,
        onSwitchTab: (i) => setState(() => _tab = i),
      ),
      HistoryScreen(appState: widget.appState, copilot: _copilot),
      ScanHubScreen(appState: widget.appState, copilot: _copilot),
      ProfilesScreen(appState: widget.appState, embedded: true),
      _buildProfileTab(context),
    ];

    return AnimatedBuilder(
      animation: _copilot,
      builder: (context, _) {
        return PopScope(
          canPop: !_copilot.isOpen && _tab == 0,
          onPopInvokedWithResult: (didPop, _) {
            if (didPop) return;
            if (_copilot.isOpen) {
              _copilot.minimize();
            } else if (_tab != 0) {
              setState(() => _tab = 0);
            }
          },
          child: CopilotOverlay(
            controller: _copilot,
            fabBottomOffset: 88,
            child: Scaffold(
              appBar: AppBar(
                title: Text(titles[_tab]),
                actions: [
                  IconButton(
                    tooltip: 'SmartFood Copilot',
                    icon: const Icon(Icons.auto_awesome_rounded),
                    onPressed: () => _copilot.open(),
                  ),
                ],
              ),
              body: IndexedStack(index: _tab, children: pages),
              bottomNavigationBar: _buildBottomNav(context, l10n),
            ),
          ),
        );
      },
    );
  }

  Widget _buildBottomNav(BuildContext context, AppL10n l10n) {
    final scheme = Theme.of(context).colorScheme;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return Container(
      decoration: BoxDecoration(
        color:
            isDark ? SmartFoodTheme.darkSurface : SmartFoodTheme.lightSurface,
        border: Border(
            top: BorderSide(
                color: scheme.outlineVariant.withValues(alpha: 0.4))),
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: 68,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _NavItem(
                icon: Icons.home_outlined,
                selectedIcon: Icons.home_rounded,
                label: l10n.t('navHome'),
                selected: _tab == 0,
                onTap: () => setState(() => _tab = 0),
              ),
              _NavItem(
                icon: Icons.history_outlined,
                selectedIcon: Icons.history_rounded,
                label: l10n.t('navHistory'),
                selected: _tab == 1,
                onTap: () => setState(() => _tab = 1),
              ),
              // Prominent Center Scan Button
              GestureDetector(
                onTap: () => setState(() => _tab = 2),
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
                  decoration: BoxDecoration(
                    color: _tab == 2
                        ? SmartFoodTheme.secondaryTeal
                        : SmartFoodTheme.primaryEmerald,
                    borderRadius: BorderRadius.circular(22),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.qr_code_scanner_rounded,
                          color: Colors.white, size: 22),
                      const SizedBox(width: 6),
                      Text(
                        l10n.t('navScan'),
                        style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize: 13),
                      ),
                    ],
                  ),
                ),
              ),
              _NavItem(
                icon: Icons.family_restroom_outlined,
                selectedIcon: Icons.family_restroom_rounded,
                label: l10n.t('navFamily'),
                selected: _tab == 3,
                onTap: () => setState(() => _tab = 3),
              ),
              _NavItem(
                icon: Icons.person_outline_rounded,
                selectedIcon: Icons.person_rounded,
                label: l10n.t('navProfile'),
                selected: _tab == 4,
                onTap: () => setState(() => _tab = 4),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildProfileTab(BuildContext context) {
    final l10n = widget.appState.l10n;
    final user = widget.appState.user;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
      children: [
        // Account Header
        SmartFoodCard(
          child: Row(
            children: [
              CircleAvatar(
                radius: 26,
                backgroundColor: SmartFoodTheme.primaryEmerald,
                foregroundColor: Colors.white,
                child: Text(
                  (user?.name.isNotEmpty == true ? user!.name[0] : 'S')
                      .toUpperCase(),
                  style: const TextStyle(
                      fontWeight: FontWeight.bold, fontSize: 20),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(user?.name ?? 'User',
                        style: const TextStyle(
                            fontWeight: FontWeight.w700, fontSize: 17)),
                    Text(user?.email ?? '',
                        style: Theme.of(context).textTheme.bodySmall),
                    if (user?.phone != null && user!.phone.isNotEmpty)
                      Text(user.phone,
                          style: Theme.of(context).textTheme.bodySmall),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Account'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.favorite_outline),
                title: const Text('Personal Health Preferences'),
                subtitle:
                    Text('Active: ${widget.appState.selectedProfileLabel}'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          ProfilesScreen(appState: widget.appState)),
                ),
              ),
              const Divider(height: 1),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.workspace_premium_outlined),
                title: const Text('Plan & Scan Usage'),
                subtitle: const Text('SmartFood Free Plan'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          SubscriptionUsageScreen(appState: widget.appState)),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Quick Access'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              _menuTile(Icons.family_restroom_outlined, 'Family Profiles',
                  () => setState(() => _tab = 3)),
              const Divider(height: 1),
              _menuTile(Icons.history_rounded, 'Scan History & Insights',
                  () => setState(() => _tab = 1)),
              const Divider(height: 1),
              _menuTile(
                  Icons.shopping_cart_outlined,
                  'Grocery Lists',
                  () => _openLibrarySection(
                      LibrarySection.grocery, 'Grocery Lists')),
              const Divider(height: 1),
              _menuTile(
                  Icons.bookmark_outline,
                  'Saved Products',
                  () => _openLibrarySection(
                      LibrarySection.saved, 'Saved Products')),
              const Divider(height: 1),
              _menuTile(
                  Icons.picture_as_pdf_outlined,
                  'PDF Analysis Reports',
                  () => _openLibrarySection(
                      LibrarySection.reports, 'PDF Analysis Reports')),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Smart Features'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              _menuTile(
                Icons.compare_arrows_rounded,
                'Compare Products',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) =>
                        ProductComparisonScreen(appState: widget.appState),
                  ),
                ),
              ),
              const Divider(height: 1),
              _menuTile(Icons.auto_awesome_rounded, 'SmartFood Copilot AI',
                  () => _copilot.open()),
              const Divider(height: 1),
              _menuTile(
                Icons.medication_outlined,
                'Medicine Packaging Scanner',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          MedicineScannerScreen(appState: widget.appState)),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Preferences'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.language_rounded),
                title: Text(l10n.t('language')),
                trailing: DropdownButton<String>(
                  value: widget.appState.languageCode,
                  underline: const SizedBox.shrink(),
                  items: AppL10n.supportedLanguages
                      .map((lang) => DropdownMenuItem(
                          value: lang['code'], child: Text(lang['label']!)))
                      .toList(),
                  onChanged: (v) {
                    if (v != null) widget.appState.setLanguage(v);
                  },
                ),
              ),
              const Divider(height: 1),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.brightness_6_outlined),
                title: const Text('Theme'),
                trailing: DropdownButton<ThemeMode>(
                  value: widget.appState.themeMode,
                  underline: const SizedBox.shrink(),
                  items: const [
                    DropdownMenuItem(
                        value: ThemeMode.system, child: Text('System')),
                    DropdownMenuItem(
                        value: ThemeMode.light, child: Text('Light')),
                    DropdownMenuItem(
                        value: ThemeMode.dark, child: Text('Dark')),
                  ],
                  onChanged: (m) {
                    if (m != null) widget.appState.setThemeMode(m);
                  },
                ),
              ),
              const Divider(height: 1),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.dns_outlined),
                title: const Text('API Server URL'),
                subtitle: Text(
                  widget.appState.currentApiBaseUrl,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                trailing: const Icon(Icons.edit_outlined, size: 18),
                onTap: () => showApiServerDialog(context, widget.appState)
                    .then((_) => setState(() {})),
              ),
              const Divider(height: 1),
              _menuTile(
                Icons.notifications_outlined,
                'Notifications',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          NotificationsScreen(appState: widget.appState)),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Privacy & Security'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              _menuTile(
                Icons.privacy_tip_outlined,
                'Consent & Health Data Controls',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          ProfilesScreen(appState: widget.appState)),
                ),
              ),
              const Divider(height: 1),
              _menuTile(
                  Icons.delete_sweep_outlined, 'Clear Copilot Chat History',
                  () {
                _copilot.clearConversation();
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                      content: Text('Copilot chat history cleared.')),
                );
              }),
              const Divider(height: 1),
              _menuTile(
                  Icons.heart_broken_outlined, 'Delete Stored Health Data',
                  () async {
                try {
                  await CustomerService(widget.appState.api)
                      .deleteHealthProfile();
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                          content: Text('Stored health data deleted.')),
                    );
                  }
                } on ApiException catch (e) {
                  if (context.mounted) {
                    ScaffoldMessenger.of(context)
                        .showSnackBar(SnackBar(content: Text(e.message)));
                  }
                }
              }),
              const Divider(height: 1),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.no_accounts_outlined,
                    color: SmartFoodTheme.dangerRed),
                title: const Text('Delete Account',
                    style: TextStyle(color: SmartFoodTheme.dangerRed)),
                onTap: _confirmDeleteAccount,
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Support'),
        const SizedBox(height: 6),
        SmartFoodCard(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              _menuTile(
                Icons.report_problem_outlined,
                'Report a Food Issue / Complaint',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          ComplaintFormScreen(appState: widget.appState)),
                ),
              ),
              const Divider(height: 1),
              _menuTile(
                Icons.help_outline_rounded,
                'Help, App Tour & Disclaimers',
                () => Navigator.of(context).push(
                  MaterialPageRoute(
                      builder: (_) =>
                          SupportInfoScreen(appState: widget.appState)),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),

        OutlinedButton.icon(
          onPressed: widget.appState.logout,
          icon: const Icon(Icons.logout_rounded),
          label: Text(l10n.t('logout')),
        ),
      ],
    );
  }

  Widget _menuTile(IconData icon, String title, VoidCallback onTap) {
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: Icon(icon),
      title: Text(title),
      trailing: const Icon(Icons.chevron_right),
      onTap: onTap,
    );
  }
}

class _NavItem extends StatelessWidget {
  final IconData icon;
  final IconData selectedIcon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  const _NavItem({
    required this.icon,
    required this.selectedIcon,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final color = selected
        ? Theme.of(context).colorScheme.primary
        : SmartFoodTheme.secondaryText;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(selected ? selectedIcon : icon, color: color, size: 22),
            const SizedBox(height: 2),
            Text(
              label,
              style: TextStyle(
                color: color,
                fontSize: 11,
                fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
