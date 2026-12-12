import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/customer_models.dart';
import '../widgets/common_widgets.dart';

class FamilyProfilesScreen extends StatefulWidget {
  final AppState appState;
  const FamilyProfilesScreen({super.key, required this.appState});

  @override
  State<FamilyProfilesScreen> createState() => _FamilyProfilesScreenState();
}

class _FamilyProfilesScreenState extends State<FamilyProfilesScreen> {
  Future<bool> _ensureConsent() async {
    if (widget.appState.familyProfilesConsentGranted) return true;
    final granted = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Family profile consent'),
        content: const Text(
          'Family profile names, ages, allergies, conditions and dietary preferences are sensitive information. '
          'Allow SmartFood AI to store and use these details for individual food screening? You can revoke this consent later.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Not now'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Agree and continue'),
          ),
        ],
      ),
    );
    if (granted != true) return false;
    try {
      await widget.appState.setFamilyProfilesConsent(true);
      return true;
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
      return false;
    }
  }

  Future<void> _openEditor([FamilyProfileModel? existing]) async {
    if (!await _ensureConsent() || !mounted) return;
    final nameCtrl = TextEditingController(text: existing?.memberName ?? '');
    final relCtrl =
        TextEditingController(text: existing?.relationshipLabel ?? 'Child');
    final ageCtrl =
        TextEditingController(text: existing?.age?.toString() ?? '');
    final allergyCtrl =
        TextEditingController(text: (existing?.allergies ?? []).join(', '));
    final condCtrl =
        TextEditingController(text: (existing?.conditions ?? []).join(', '));
    final dietCtrl = TextEditingController(
        text: (existing?.dietaryPreferences ?? []).join(', '));

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title:
            Text(existing == null ? 'Add Family Member' : 'Edit Family Member'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Member Name')),
              const SizedBox(height: 10),
              TextField(
                  controller: relCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Relationship (e.g. Child, Parent)')),
              const SizedBox(height: 10),
              TextField(
                  controller: ageCtrl,
                  keyboardType: TextInputType.number,
                  decoration:
                      const InputDecoration(labelText: 'Age (optional)')),
              const SizedBox(height: 10),
              TextField(
                  controller: allergyCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Allergies (comma separated)')),
              const SizedBox(height: 10),
              TextField(
                  controller: condCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Conditions (comma separated)')),
              const SizedBox(height: 10),
              TextField(
                  controller: dietCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Dietary Preferences (e.g. vegan)')),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Save'),
          ),
        ],
      ),
    );

    if (saved != true || nameCtrl.text.trim().isEmpty) return;

    List<String> splitCsv(String raw) =>
        raw.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();

    final payload = {
      'member_name': nameCtrl.text.trim(),
      'relationship_label':
          relCtrl.text.trim().isEmpty ? 'Family' : relCtrl.text.trim(),
      'age': int.tryParse(ageCtrl.text.trim()),
      'allergies': splitCsv(allergyCtrl.text),
      'conditions': splitCsv(condCtrl.text),
      'dietary_preferences': splitCsv(dietCtrl.text),
      'health_goals': <String>[],
    };

    try {
      if (existing == null) {
        await widget.appState.createFamilyProfile(payload);
      } else {
        await widget.appState.updateFamilyProfile(existing.id, payload);
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.appState,
      builder: (context, _) {
        final profiles = widget.appState.familyProfiles;
        return Scaffold(
          appBar: AppBar(title: const Text('Family Profiles')),
          floatingActionButton: FloatingActionButton.extended(
            onPressed: () => _openEditor(),
            icon: const Icon(Icons.person_add_alt_1),
            label: const Text('Add Member'),
          ),
          body: profiles.isEmpty
              ? const EmptyStateView(
                  icon: Icons.group_outlined,
                  title: 'No Family Profiles Yet',
                  subtitle:
                      'Add profiles for children, parents, or household members to screen products per person.',
                )
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: profiles.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (ctx, idx) {
                    final fp = profiles[idx];
                    final isActive =
                        widget.appState.activeFamilyProfileId == fp.id;
                    return SmartFoodCard(
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${fp.memberName} (${fp.relationshipLabel})',
                                  style: const TextStyle(
                                      fontWeight: FontWeight.bold,
                                      fontSize: 15),
                                ),
                                if (fp.allergies.isNotEmpty)
                                  Text('Allergies: ${fp.allergies.join(', ')}',
                                      style: const TextStyle(fontSize: 12)),
                                if (fp.conditions.isNotEmpty)
                                  Text(
                                      'Conditions: ${fp.conditions.join(', ')}',
                                      style: const TextStyle(fontSize: 12)),
                              ],
                            ),
                          ),
                          TextButton(
                            onPressed: () async {
                              if (isActive || await _ensureConsent()) {
                                widget.appState.selectActiveFamilyProfile(
                                    isActive ? null : fp.id);
                              }
                            },
                            child: Text(isActive ? 'Active' : 'Use'),
                          ),
                          IconButton(
                            icon: const Icon(Icons.edit_outlined),
                            onPressed: () => _openEditor(fp),
                          ),
                          IconButton(
                            icon: const Icon(Icons.delete_outline),
                            onPressed: () =>
                                widget.appState.deleteFamilyProfile(fp.id),
                          ),
                        ],
                      ),
                    );
                  },
                ),
        );
      },
    );
  }
}
