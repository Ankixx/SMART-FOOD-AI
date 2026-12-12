import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/app_state.dart';

class HealthProfileScreen extends StatefulWidget {
  final AppState appState;
  const HealthProfileScreen({super.key, required this.appState});

  @override
  State<HealthProfileScreen> createState() => _HealthProfileScreenState();
}

class _HealthProfileScreenState extends State<HealthProfileScreen> {
  static const _conditionOptions = [
    ('diabetes', 'Diabetes'),
    ('high_blood_pressure', 'High Blood Pressure'),
    ('high_cholesterol', 'High Cholesterol'),
    ('heart_disease', 'Heart Concerns'),
    ('gluten_intolerance', 'Gluten Intolerance'),
    ('lactose_intolerance', 'Lactose Intolerance'),
  ];

  static const _dietOptions = [
    ('vegetarian', 'Vegetarian'),
    ('vegan', 'Vegan'),
    ('gluten_free', 'Gluten-Free'),
    ('lactose_free', 'Lactose-Free'),
    ('low_sugar', 'Low Sugar'),
    ('low_sodium', 'Low Sodium'),
  ];

  static const _allergyOptions = [
    ('peanuts', 'Peanuts'),
    ('milk', 'Milk / Dairy'),
    ('wheat', 'Wheat / Gluten'),
    ('soy', 'Soy'),
    ('tree_nuts', 'Tree Nuts'),
    ('eggs', 'Eggs'),
    ('fish', 'Fish'),
    ('sesame', 'Sesame'),
  ];

  static const _goalOptions = [
    ('reduce_sugar', 'Reduce Sugar'),
    ('lower_sodium', 'Lower Sodium'),
    ('heart_health', 'Heart Health'),
    ('weight_loss', 'Weight Management'),
    ('high_protein', 'High Protein'),
    ('high_fibre', 'High Fibre'),
  ];

  late TextEditingController _ageCtrl;
  late TextEditingController _weightCtrl;
  late TextEditingController _heightCtrl;
  late TextEditingController _bloodCtrl;
  late Set<String> _conditions;
  late Set<String> _diets;
  late Set<String> _allergies;
  late Set<String> _goals;
  bool _consentGranted = false;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final hp = widget.appState.healthProfile;
    _ageCtrl = TextEditingController(text: hp?.age?.toString() ?? '');
    _weightCtrl = TextEditingController(text: hp?.weightKg?.toString() ?? '');
    _heightCtrl = TextEditingController(text: hp?.heightCm?.toString() ?? '');
    _bloodCtrl = TextEditingController(text: hp?.bloodGroup ?? '');
    _conditions = Set.from(hp?.conditions ?? const []);
    _diets = Set.from(hp?.dietaryPreferences ?? const []);
    _allergies = Set.from(hp?.allergies ?? const []);
    _goals = Set.from(hp?.healthGoals ?? const []);
    _consentGranted =
        hp != null && widget.appState.healthProfileConsentGranted;
  }

  @override
  void dispose() {
    _ageCtrl.dispose();
    _weightCtrl.dispose();
    _heightCtrl.dispose();
    _bloodCtrl.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_consentGranted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please confirm consent before saving optional health data.')),
      );
      return;
    }
    setState(() => _saving = true);
    try {
      await widget.appState.saveHealthProfile({
        'consent_granted': true,
        'age': int.tryParse(_ageCtrl.text.trim()),
        'weight_kg': double.tryParse(_weightCtrl.text.trim()),
        'height_cm': double.tryParse(_heightCtrl.text.trim()),
        'blood_group': _bloodCtrl.text.trim().isEmpty ? null : _bloodCtrl.text.trim(),
        'conditions': _conditions.toList(),
        'allergies': _allergies.toList(),
        'dietary_preferences': _diets.toList(),
        'health_goals': _goals.toList(),
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Health profile saved.')),
        );
        Navigator.of(context).pop();
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Widget _chipSection(String title, List<(String, String)> options, Set<String> selected) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: options.map((opt) {
            final isSel = selected.contains(opt.$1);
            return FilterChip(
              label: Text(opt.$2),
              selected: isSel,
              onSelected: (v) => setState(() {
                if (v) {
                  selected.add(opt.$1);
                } else {
                  selected.remove(opt.$1);
                }
              }),
            );
          }).toList(),
        ),
        const SizedBox(height: 16),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Optional Health Profile'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Skip'),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Card(
            child: CheckboxListTile(
              value: _consentGranted,
              onChanged: (v) => setState(() => _consentGranted = v ?? false),
              title: const Text('I consent to storing my optional health preferences'),
              subtitle: const Text(
                'All fields are optional and private. Blood group is stored only as profile metadata and never alters nutrition advice.',
              ),
            ),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _ageCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Age (optional)'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: TextField(
                  controller: _bloodCtrl,
                  decoration: const InputDecoration(labelText: 'Blood Group (optional)'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _weightCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Weight kg (optional)'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: TextField(
                  controller: _heightCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Height cm (optional)'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          _chipSection('Health Conditions', _conditionOptions, _conditions),
          _chipSection('Food Allergies', _allergyOptions, _allergies),
          _chipSection('Dietary Preferences', _dietOptions, _diets),
          _chipSection('Nutrition Goals', _goalOptions, _goals),
          FilledButton(
            onPressed: _saving ? null : _save,
            child: _saving
                ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                : const Text('Save Health Profile'),
          ),
          if (widget.appState.healthProfile != null) ...[
            const SizedBox(height: 10),
            OutlinedButton(
              onPressed: _saving
                  ? null
                  : () async {
                      await widget.appState.deleteHealthProfile();
                      if (context.mounted) Navigator.of(context).pop();
                    },
              child: const Text('Clear Health Profile'),
            ),
          ],
        ],
      ),
    );
  }
}
