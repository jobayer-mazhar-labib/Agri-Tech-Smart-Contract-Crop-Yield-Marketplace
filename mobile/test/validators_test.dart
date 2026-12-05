import 'package:agritech_mobile/utils/format.dart';
import 'package:agritech_mobile/utils/validators.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('quantity and price', () {
    test('accept positive numbers with up to 2 decimals', () {
      expect(Validators.quantityKg('500'), isNull);
      expect(Validators.quantityKg('120.5'), isNull);
      expect(Validators.pricePerKg('42.50'), isNull);
    });

    test('reject empty, zero, negative, text and too many decimals', () {
      for (final bad in ['', '  ', '0', '0.00', '-5', 'abc', '1.234', '1.2.3', '.']) {
        expect(Validators.quantityKg(bad), isNotNull, reason: 'quantity "$bad"');
        expect(Validators.pricePerKg(bad), isNotNull, reason: 'price "$bad"');
      }
    });

    test('normalise to the two-decimal text the API uses', () {
      expect(Validators.normaliseDecimal(' 120.5 '), '120.50');
      expect(Validators.normaliseDecimal('500'), '500.00');
    });
  });

  group('crop name and region', () {
    test('crop name length rules', () {
      expect(Validators.cropName('Tomato'), isNull);
      expect(Validators.cropName(''), isNotNull);
      expect(Validators.cropName('T'), isNotNull);
      expect(Validators.cropName('x' * 81), isNotNull);
    });

    test('region is required', () {
      expect(Validators.region('Bogura'), isNull);
      expect(Validators.region('   '), isNotNull);
    });
  });

  group('harvest date', () {
    final today = DateTime(2026, 11, 13, 10, 30);

    test('today and the past are fine', () {
      expect(Validators.harvestDate(DateTime(2026, 11, 13), today: today), isNull);
      expect(Validators.harvestDate(DateTime(2026, 11, 1), today: today), isNull);
    });

    test('missing and future dates are refused', () {
      expect(Validators.harvestDate(null, today: today), isNotNull);
      expect(Validators.harvestDate(DateTime(2026, 11, 14), today: today), isNotNull);
    });
  });

  test('photo count rules', () {
    expect(Validators.photos(0, max: 5), isNotNull);
    expect(Validators.photos(1, max: 5), isNull);
    expect(Validators.photos(5, max: 5), isNull);
    expect(Validators.photos(6, max: 5), isNotNull);
  });

  test('coordinates use 6 decimals', () {
    expect(Validators.coordinate(24.8481), '24.848100');
    expect(Validators.coordinate(-89.3730004), '-89.373000');
  });

  test('display formatting', () {
    expect(toApiDate(DateTime(2026, 3, 7)), '2026-03-07');
    expect(prettyDate('2026-11-13'), '13 Nov 2026');
    expect(taka('42.5'), '৳ 42.50');
    expect(kilograms('500.00'), '500 kg');
    expect(kilograms('120.50'), '120.5 kg');
    expect(percent(0.934), '93%');
    expect(percent(null), '-');
  });
}
