import 'package:flutter/material.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/customer_models.dart';
import '../services/customer_service.dart';
import '../widgets/common_widgets.dart';

class ProfilesScreen extends StatefulWidget {
  final AppState appState;
  final bool embedded;

  const ProfilesScreen(
      {super.key, required this.appState, this.embedded = false});

  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> {
  late final CustomerService _service;
  bool _loading = true;
  bool _saving = false;
  String? _error;

  bool _healthConsent = false;
  bool _familyConsent = false;
  final _ageCtrl = TextEditingController();
  final _weightCtrl = TextEditingController();
  final _heightCtrl = TextEditingController();
  final _conditionsCtrl = TextEditingController();
  final _allergiesCtrl = TextEditingController();
  final _dietCtrl = TextEditingController();
  final _goalsCtrl = TextEditingController();

  List<FamilyProfileModel> _familyProfiles = const [];

  @override
  void initState() {
    super.initState();
    _service = CustomerService(widget.appState.api);
    _loadAll();
  }

  @override
  void dispose() {
    _ageCtrl.dispose();
    _weightCtrl.dispose();
    _heightCtrl.dispose();
    _conditionsCtrl.dispose();
    _allergiesCtrl.dispose();
    _dietCtrl.dispose();
    _goalsCtrl.dispose();
    super.dispose();
  }

  List<String> _splitCsv(String raw) =>
      raw.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final consents = await _service.getConsents();
      final hpConsent =
          consents.where((c) => c.consentType == 'health_profile').firstOrNull;
      _healthConsent = hpConsent?.granted ?? false;
      final familyConsent =
          consents.where((c) => c.consentType == 'family_profiles').firstOrNull;
      _familyConsent = familyConsent?.granted ?? false;

      final hp = await _service.getHealthProfile();
      if (hp != null) {
        _ageCtrl.text = hp.age?.toString() ?? '';
        _weightCtrl.text = hp.weightKg?.toString() ?? '';
        _heightCtrl.text = hp.heightCm?.toString() ?? '';
        _conditionsCtrl.text = hp.conditions.join(', ');
        _allergiesCtrl.text = hp.allergies.join(', ');
        _dietCtrl.text = hp.dietaryPreferences.join(', ');
        _goalsCtrl.text = hp.healthGoals.join(', ');
      }

      _familyProfiles = await _service.getFamilyProfiles();
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _toggleConsent(bool value) async {
    setState(() => _saving = true);
    try {
      await widget.appState.setHealthProfileConsent(value);
      if (mounted) setState(() => _healthConsent = value);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content: Text(value
                  ? 'Health profile consent granted.'
                  : 'Health profile consent revoked.')),
        );
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _toggleFamilyConsent(bool value) async {
    setState(() => _saving = true);
    try {
      await widget.appState.setFamilyProfilesConsent(value);
      if (mounted) setState(() => _familyConsent = value);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              value
                  ? 'Family profile consent granted.'
                  : 'Family profile consent revoked. Stored profiles are retained but no longer used for family screening.',
            ),
          ),
        );
      }
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<bool> _ensureFamilyConsent() async {
    if (_familyConsent) return true;
    final granted = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Family profile consent'),
        content: const Text(
          'Family profile names, ages, allergies, conditions and dietary preferences are sensitive information. '
          'Allow SmartFood AI to store and use these details for individual food screening?',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Not now')),
          FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Agree and continue')),
        ],
      ),
    );
    if (granted != true) return false;
    await _toggleFamilyConsent(true);
    return _familyConsent;
  }

  Future<void> _saveHealthProfile() async {
    if (!_healthConsent) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
            content: Text('Please grant health profile consent first.')),
      );
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await _service.upsertHealthProfile(
        consentGranted: true,
        age: int.tryParse(_ageCtrl.text.trim()),
        weightKg: double.tryParse(_weightCtrl.text.trim()),
        heightCm: double.tryParse(_heightCtrl.text.trim()),
        conditions: _splitCsv(_conditionsCtrl.text),
        allergies: _splitCsv(_allergiesCtrl.text),
        dietaryPreferences: _splitCsv(_dietCtrl.text),
        healthGoals: _splitCsv(_goalsCtrl.text),
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Health profile saved.')),
        );
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _openFamilyDialog({FamilyProfileModel? existing}) async {
    if (!await _ensureFamilyConsent() || !mounted) return;
    final nameCtrl = TextEditingController(text: existing?.memberName ?? '');
    final relCtrl =
        TextEditingController(text: existing?.relationshipLabel ?? '');
    final ageCtrl =
        TextEditingController(text: existing?.age?.toString() ?? '');
    final condCtrl =
        TextEditingController(text: existing?.conditions.join(', ') ?? '');
    final allergyCtrl =
        TextEditingController(text: existing?.allergies.join(', ') ?? '');
    final dietCtrl = TextEditingController(
        text: existing?.dietaryPreferences.join(', ') ?? '');
    final goalCtrl =
        TextEditingController(text: existing?.healthGoals.join(', ') ?? '');

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
            existing == null ? 'Add Family Profile' : 'Edit Family Profile'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                  controller: nameCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Member Name *')),
              TextField(
                  controller: relCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Relationship (e.g. Child, Parent) *')),
              TextField(
                  controller: ageCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Age')),
              TextField(
                  controller: condCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Conditions (comma-separated)')),
              TextField(
                  controller: allergyCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Allergies (comma-separated)')),
              TextField(
                  controller: dietCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Dietary Preferences (comma-separated)')),
              TextField(
                  controller: goalCtrl,
                  decoration: const InputDecoration(
                      labelText: 'Health Goals (comma-separated)')),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              if (nameCtrl.text.trim().isEmpty || relCtrl.text.trim().isEmpty) {
                return;
              }
              try {
                if (existing == null) {
                  await _service.createFamilyProfile(
                    memberName: nameCtrl.text.trim(),
                    relationshipLabel: relCtrl.text.trim(),
                    age: int.tryParse(ageCtrl.text.trim()),
                    conditions: _splitCsv(condCtrl.text),
                    allergies: _splitCsv(allergyCtrl.text),
                    dietaryPreferences: _splitCsv(dietCtrl.text),
                    healthGoals: _splitCsv(goalCtrl.text),
                  );
                } else {
                  await _service.updateFamilyProfile(
                    id: existing.id,
                    memberName: nameCtrl.text.trim(),
                    relationshipLabel: relCtrl.text.trim(),
                    age: int.tryParse(ageCtrl.text.trim()),
                    conditions: _splitCsv(condCtrl.text),
                    allergies: _splitCsv(allergyCtrl.text),
                    dietaryPreferences: _splitCsv(dietCtrl.text),
                    healthGoals: _splitCsv(goalCtrl.text),
                  );
                }
                if (ctx.mounted) Navigator.pop(ctx, true);
              } on ApiException catch (e) {
                if (ctx.mounted) {
                  ScaffoldMessenger.of(ctx)
                      .showSnackBar(SnackBar(content: Text(e.message)));
                }
              }
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (saved == true) {
      await _loadAll();
    }
  }

  Future<void> _deleteFamily(FamilyProfileModel fp) async {
    try {
      await _service.deleteFamilyProfile(fp.id);
      if (widget.appState.selectedFamilyProfileId == fp.id) {
        widget.appState.setSelectedProfile(familyProfileId: null, label: null);
      }
      await _loadAll();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
  }

  Future<void> _deleteHealthData() async {
    setState(() => _saving = true);
    try {
      await _service.deleteHealthProfile();
      _ageCtrl.clear();
      _weightCtrl.clear();
      _heightCtrl.clear();
      _conditionsCtrl.clear();
      _allergiesCtrl.clear();
      _dietCtrl.clear();
      _goalsCtrl.clear();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Stored health data deleted.')));
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final activeId = widget.appState.selectedFamilyProfileId;

    final body = _loading
        ? const Center(child: CircularProgressIndicator())
        : RefreshIndicator(
            onRefresh: _loadAll,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
              children: [
                if (_error != null) ...[
                  SmartFoodCard(
                    child: Text(_error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                  ),
                  const SizedBox(height: 12),
                ],

                // Active profile for recommendations
                SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Active Profile for Scans',
                          style: Theme.of(context)
                              .textTheme
                              .titleMedium
                              ?.copyWith(fontWeight: FontWeight.bold)),
                      const SizedBox(height: 6),
                      const Text(
                          'Personalized verdicts will use this profile when you scan or search food.'),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String?>(
                        initialValue: activeId,
                        decoration: const InputDecoration(
                            border: OutlineInputBorder(),
                            labelText: 'Selected Profile'),
                        items: [
                          const DropdownMenuItem<String?>(
                              value: null, child: Text('My Health Profile')),
                          ..._familyProfiles.map(
                            (fp) => DropdownMenuItem<String?>(
                              value: fp.id,
                              child: Text(
                                  '${fp.memberName} (${fp.relationshipLabel})'),
                            ),
                          ),
                        ],
                        onChanged: (val) {
                          final match = _familyProfiles
                              .where((e) => e.id == val)
                              .firstOrNull;
                          widget.appState.setSelectedProfile(
                            familyProfileId: val,
                            label: match != null
                                ? '${match.memberName} (${match.relationshipLabel})'
                                : null,
                          );
                          setState(() {});
                        },
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),

                // Health Profile + Consent
                SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text('My Health Profile',
                          style: Theme.of(context)
                              .textTheme
                              .titleMedium
                              ?.copyWith(fontWeight: FontWeight.bold)),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Health Profile Consent'),
                        subtitle: const Text(
                            'I consent to storing my health & dietary preferences for personalized screening.'),
                        value: _healthConsent,
                        onChanged: _saving ? null : _toggleConsent,
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              controller: _ageCtrl,
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(
                                  labelText: 'Age',
                                  border: OutlineInputBorder()),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: TextField(
                              controller: _weightCtrl,
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(
                                  labelText: 'Weight (kg)',
                                  border: OutlineInputBorder()),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: TextField(
                              controller: _heightCtrl,
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(
                                  labelText: 'Height (cm)',
                                  border: OutlineInputBorder()),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _allergiesCtrl,
                        decoration: const InputDecoration(
                          labelText:
                              'Allergies (comma-separated, e.g. peanut, milk)',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _conditionsCtrl,
                        decoration: const InputDecoration(
                          labelText:
                              'Health Conditions (e.g. diabetes, hypertension)',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _dietCtrl,
                        decoration: const InputDecoration(
                          labelText:
                              'Dietary Preferences (e.g. vegetarian, vegan)',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _goalsCtrl,
                        decoration: const InputDecoration(
                          labelText:
                              'Health Goals (e.g. low_sugar, low_sodium)',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      FilledButton.icon(
                        onPressed: _saving ? null : _saveHealthProfile,
                        icon: const Icon(Icons.save_outlined),
                        label: const Text('Save Health Profile'),
                      ),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        onPressed: _saving ? null : _deleteHealthData,
                        icon: const Icon(Icons.delete_outline),
                        label: const Text('Delete Stored Health Data'),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),

                // Family Profiles
                SmartFoodCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Family Profile Consent'),
                        subtitle: const Text(
                            'Allow storage and screening of family members’ ages, allergies, conditions and dietary preferences.'),
                        value: _familyConsent,
                        onChanged: _saving ? null : _toggleFamilyConsent,
                      ),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('Family Profiles',
                              style: Theme.of(context)
                                  .textTheme
                                  .titleMedium
                                  ?.copyWith(fontWeight: FontWeight.bold)),
                          TextButton.icon(
                            onPressed: () => _openFamilyDialog(),
                            icon: const Icon(Icons.add),
                            label: const Text('Add'),
                          ),
                        ],
                      ),
                      if (_familyProfiles.isEmpty)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 8),
                          child: Text('No family profiles added yet.'),
                        )
                      else
                        ..._familyProfiles.map(
                          (fp) => ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.family_restroom),
                            title: Text(
                                '${fp.memberName} (${fp.relationshipLabel})'),
                            subtitle: Text([
                              if (fp.age != null) 'Age ${fp.age}',
                              if (fp.allergies.isNotEmpty)
                                'Allergies: ${fp.allergies.join(', ')}',
                              if (fp.conditions.isNotEmpty)
                                'Conditions: ${fp.conditions.join(', ')}',
                            ].join(' • ')),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: const Icon(Icons.edit_outlined),
                                  onPressed: () =>
                                      _openFamilyDialog(existing: fp),
                                ),
                                IconButton(
                                  icon: const Icon(Icons.delete_outline),
                                  onPressed: () => _deleteFamily(fp),
                                ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          );

    if (widget.embedded) return body;
    return Scaffold(
      appBar: AppBar(title: const Text('Health & Family Profiles')),
      body: body,
    );
  }
}
