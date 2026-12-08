class HealthProfileModel {
  final int? age;
  final double? weightKg;
  final double? heightCm;
  final String? bloodGroup;
  final List<String> conditions;
  final List<String> allergies;
  final List<String> dietaryPreferences;
  final List<String> healthGoals;

  const HealthProfileModel({
    this.age,
    this.weightKg,
    this.heightCm,
    this.bloodGroup,
    this.conditions = const [],
    this.allergies = const [],
    this.dietaryPreferences = const [],
    this.healthGoals = const [],
  });

  factory HealthProfileModel.fromJson(Map<String, dynamic> json) {
    return HealthProfileModel(
      age: json['age'] as int?,
      weightKg: (json['weight_kg'] as num?)?.toDouble(),
      heightCm: (json['height_cm'] as num?)?.toDouble(),
      bloodGroup: json['blood_group'] as String?,
      conditions: List<String>.from(json['conditions'] ?? const []),
      allergies: List<String>.from(json['allergies'] ?? const []),
      dietaryPreferences: List<String>.from(json['dietary_preferences'] ?? const []),
      healthGoals: List<String>.from(json['health_goals'] ?? const []),
    );
  }

  Map<String, dynamic> toScreeningMap(String label) => {
        'profile_label': label,
        'age': age,
        'weight_kg': weightKg,
        'height_cm': heightCm,
        'blood_group': bloodGroup,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      };
}

class FamilyProfileModel {
  final String id;
  final String memberName;
  final String relationshipLabel;
  final int? age;
  final List<String> conditions;
  final List<String> allergies;
  final List<String> dietaryPreferences;
  final List<String> healthGoals;

  const FamilyProfileModel({
    required this.id,
    required this.memberName,
    required this.relationshipLabel,
    this.age,
    this.conditions = const [],
    this.allergies = const [],
    this.dietaryPreferences = const [],
    this.healthGoals = const [],
  });

  factory FamilyProfileModel.fromJson(Map<String, dynamic> json) {
    return FamilyProfileModel(
      id: json['id'] as String,
      memberName: json['member_name'] as String,
      relationshipLabel: json['relationship_label'] as String,
      age: json['age'] as int?,
      conditions: List<String>.from(json['conditions'] ?? const []),
      allergies: List<String>.from(json['allergies'] ?? const []),
      dietaryPreferences: List<String>.from(json['dietary_preferences'] ?? const []),
      healthGoals: List<String>.from(json['health_goals'] ?? const []),
    );
  }

  Map<String, dynamic> toScreeningMap() => {
        'profile_label': '$memberName ($relationshipLabel)',
        'age': age,
        'conditions': conditions,
        'allergies': allergies,
        'dietary_preferences': dietaryPreferences,
        'health_goals': healthGoals,
      };
}
