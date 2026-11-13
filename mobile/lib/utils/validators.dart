/// Form validation. Each function returns null when the value is fine, or a
/// message to show under the field. The rules mirror the backend
/// (docs/API_CONTRACT.md section 4) so most mistakes are caught on the phone,
/// but the backend still checks everything again.
class Validators {
  static final RegExp _decimal = RegExp(r'^\d{1,8}(\.\d{1,2})?$');

  static String? username(String? value) =>
      (value == null || value.trim().isEmpty) ? 'Enter your username.' : null;

  static String? password(String? value) =>
      (value == null || value.isEmpty) ? 'Enter your password.' : null;

  static String? cropName(String? value) {
    final text = (value ?? '').trim();
    if (text.isEmpty) return 'Enter the crop name.';
    if (text.length < 2) return 'Crop name is too short.';
    if (text.length > 80) return 'Crop name is too long (80 characters at most).';
    return null;
  }

  static String? region(String? value) {
    final text = (value ?? '').trim();
    if (text.isEmpty) return 'Enter the region.';
    if (text.length > 100) return 'Region is too long (100 characters at most).';
    return null;
  }

  static String? _positiveDecimal(String? value, String emptyMessage, String what) {
    final text = (value ?? '').trim();
    if (text.isEmpty) return emptyMessage;
    if (!_decimal.hasMatch(text)) return 'Use numbers only, with at most 2 decimals (for example 120.50).';
    if (double.parse(text) <= 0) return '$what must be greater than 0.';
    return null;
  }

  static String? quantityKg(String? value) =>
      _positiveDecimal(value, 'Enter the quantity in kilograms.', 'Quantity');

  static String? pricePerKg(String? value) =>
      _positiveDecimal(value, 'Enter the price per kilogram.', 'Price');

  static String? harvestDate(DateTime? value, {DateTime? today}) {
    if (value == null) return 'Choose the harvest date.';
    final now = today ?? DateTime.now();
    final endOfToday = DateTime(now.year, now.month, now.day, 23, 59, 59);
    if (value.isAfter(endOfToday)) return 'Harvest date cannot be in the future.';
    return null;
  }

  static String? notes(String? value) =>
      (value ?? '').length > 500 ? 'Notes are too long (500 characters at most).' : null;

  static String? photos(int count, {required int max}) {
    if (count < 1) return 'Take at least one photo of the crop.';
    if (count > max) return 'At most $max photos per batch.';
    return null;
  }

  /// "120.5" -> "120.50" (the two-decimal text the API uses).
  static String normaliseDecimal(String value) => double.parse(value.trim()).toStringAsFixed(2);

  /// GPS reading -> 6-decimal text, the precision the API stores.
  static String coordinate(double value) => value.toStringAsFixed(6);
}
