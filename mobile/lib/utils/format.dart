/// Small display helpers (kept dependency-free on purpose).

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

String _two(int n) => n.toString().padLeft(2, '0');

/// DateTime -> "2026-11-13", the format the API expects for harvest_date.
String toApiDate(DateTime date) => '${date.year}-${_two(date.month)}-${_two(date.day)}';

/// "2026-11-13" -> "13 Nov 2026"
String prettyDate(String apiDate) {
  final parsed = DateTime.tryParse(apiDate);
  if (parsed == null) return apiDate;
  return '${parsed.day} ${_months[parsed.month - 1]} ${parsed.year}';
}

/// DateTime -> "13 Nov 2026, 14:05" in the phone's time zone.
String prettyDateTime(DateTime time) {
  final local = time.toLocal();
  return '${local.day} ${_months[local.month - 1]} ${local.year}, ${_two(local.hour)}:${_two(local.minute)}';
}

/// "42.5" -> "৳ 42.50"
String taka(String amount) {
  final value = double.tryParse(amount);
  return value == null ? '৳ $amount' : '৳ ${value.toStringAsFixed(2)}';
}

/// "500.00" -> "500 kg", "120.50" -> "120.5 kg"
String kilograms(String quantity) {
  final value = double.tryParse(quantity);
  if (value == null) return '$quantity kg';
  final text = value.toStringAsFixed(2).replaceFirst(RegExp(r'\.?0+$'), '');
  return '$text kg';
}

/// 0.934 -> "93%"
String percent(double? confidence) => confidence == null ? '-' : '${(confidence * 100).round()}%';
