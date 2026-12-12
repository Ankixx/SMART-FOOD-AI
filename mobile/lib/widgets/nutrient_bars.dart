import 'dart:math' as math;

import 'package:flutter/material.dart';

class NutrientBars extends StatelessWidget {
  final Map<String, dynamic> nutrients;

  const NutrientBars({super.key, required this.nutrients});

  @override
  Widget build(BuildContext context) {
    final entries = nutrients.entries.where((entry) {
      final value = (entry.value as Map?)?['value'];
      return value is num && value >= 0;
    }).toList();
    if (entries.isEmpty) return const SizedBox.shrink();

    final theme = Theme.of(context);
    final byUnit = <String, List<MapEntry<String, dynamic>>>{};
    for (final entry in entries) {
      final data = entry.value as Map;
      final unit = (data['unit'] ?? '').toString();
      byUnit.putIfAbsent(unit, () => []).add(entry);
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Recorded nutrient amounts',
            style: theme.textTheme.titleMedium
                ?.copyWith(fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text(
          'Bar lengths compare values only within the same unit. They are not daily-value percentages.',
          style: theme.textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        for (final unitGroup in byUnit.entries) ...[
          for (final entry in unitGroup.value)
            _NutrientBarRow(
              name: entry.key.replaceAll('_', ' '),
              unit: unitGroup.key,
              value: ((entry.value as Map)['value'] as num).toDouble(),
              maximum: math.max(
                1.0,
                unitGroup.value
                    .map((item) =>
                        ((item.value as Map)['value'] as num).toDouble())
                    .reduce(math.max),
              ),
            ),
          const SizedBox(height: 4),
        ],
      ],
    );
  }
}

class _NutrientBarRow extends StatelessWidget {
  final String name;
  final String unit;
  final double value;
  final double maximum;

  const _NutrientBarRow({
    required this.name,
    required this.unit,
    required this.value,
    required this.maximum,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      label: '$name: $value $unit',
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            SizedBox(width: 105, child: Text(name)),
            Expanded(
              child: ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(
                  value: value / maximum,
                  minHeight: 8,
                  backgroundColor: theme.colorScheme.surfaceContainerHighest,
                  color: theme.colorScheme.primary,
                ),
              ),
            ),
            const SizedBox(width: 8),
            SizedBox(
              width: 68,
              child: Text(
                '${value.toStringAsPrecision(4)} $unit'.trim(),
                textAlign: TextAlign.end,
                style: theme.textTheme.bodySmall
                    ?.copyWith(fontWeight: FontWeight.w600),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
