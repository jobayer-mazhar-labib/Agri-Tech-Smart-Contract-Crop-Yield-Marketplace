import 'package:agritech_mobile/data/api_client.dart';
import 'package:agritech_mobile/models/batch.dart';
import 'package:agritech_mobile/models/user.dart';
import 'package:agritech_mobile/services/sync_service.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('decideAfterError', () {
    test('no connection: retry later and stop this run', () {
      const error = ApiException(code: 'network', message: 'No connection');
      expect(decideAfterError(error), SyncDecision.retryLaterAndStop);
    });

    test('server errors and rate limits: retry later', () {
      for (final status in [500, 502, 503, 429]) {
        final error = ApiException(statusCode: status, code: 'http_$status', message: 'x');
        expect(decideAfterError(error), SyncDecision.retryLater, reason: 'status $status');
      }
    });

    test('agent not approved yet: retry later, not a data problem', () {
      const error = ApiException(statusCode: 403, code: 'agent_not_approved', message: 'x');
      expect(decideAfterError(error), SyncDecision.retryLater);
    });

    test('validation and conflict errors: rejected, needs the agent', () {
      const validation = ApiException(statusCode: 400, code: 'validation_error', message: 'x');
      const locked = ApiException(statusCode: 409, code: 'batch_locked', message: 'x');
      expect(decideAfterError(validation), SyncDecision.rejected);
      expect(decideAfterError(locked), SyncDecision.rejected);
    });

    test('expired session: stop and keep the batch', () {
      const error = ApiException(statusCode: 401, code: 'session_expired', message: 'x');
      expect(decideAfterError(error), SyncDecision.sessionEnded);
    });
  });

  group('LocalBatch', () {
    final batch = LocalBatch(
      clientUuid: '9b2e6f0a-1111-4222-8333-444455556666',
      ownerId: 3,
      cropName: 'Tomato',
      quantityKg: '500.00',
      pricePerKg: '42.50',
      harvestDate: '2026-11-10',
      latitude: '24.848100',
      longitude: '89.373000',
      region: 'Bogura',
      recordedAt: DateTime.utc(2026, 11, 12, 10, 2),
      updatedAt: DateTime.utc(2026, 11, 12, 10, 2),
    );

    test('API body uses the contract field names', () {
      final json = batch.toApiJson();
      expect(json.keys, containsAll(<String>[
        'client_uuid', 'crop_name', 'quantity_kg', 'price_per_kg', 'harvest_date',
        'latitude', 'longitude', 'region', 'notes', 'recorded_at',
      ]));
      expect(json['client_uuid'], batch.clientUuid);
      expect(json['quantity_kg'], '500.00');
      expect(json.containsKey('grade'), isFalse, reason: 'the grade is decided by the server');
    });

    test('survives a round trip through a SQLite row', () {
      final copy = LocalBatch.fromRow(batch.toRow(), const []);
      expect(copy.clientUuid, batch.clientUuid);
      expect(copy.syncStatus, SyncStatus.pending);
      expect(copy.recordedAt, batch.recordedAt);
      expect(copy.isEditable, isTrue);
    });

    test('server state is parsed from the batch JSON', () {
      final state = ServerBatchState.fromJson({
        'id': '3f0c2c1e-0000-4000-8000-000000000001',
        'client_uuid': batch.clientUuid,
        'batch_code': 'BAT-20261113-7F3A9C1B',
        'grade': 'A',
        'grade_confidence': 0.93,
        'grading_status': 'graded',
        'listing_status': null,
        'updated_at': '2026-11-13T00:33:10.123456+06:00',
        'photos': [
          {'client_uuid': 'p1', 'image_url': 'http://server/media/a.jpg'},
        ],
      });
      expect(state.grade, 'A');
      expect(state.gradeConfidence, closeTo(0.93, 1e-9));
      expect(state.photoUrls, {'p1': 'http://server/media/a.jpg'});
      expect(state.updatedAt, isNotNull);
    });
  });

  test('AppUser reads the agent profile and round-trips', () {
    final user = AppUser.fromJson({
      'id': 3, 'username': 'demo_agent', 'full_name': 'Demo Field Agent', 'email': '', 'phone': '',
      'role': 'agent', 'agent_profile': {'region': 'Bogura', 'approval_status': 'approved'},
    });
    expect(user.isAgent, isTrue);
    expect(user.isApproved, isTrue);
    expect(AppUser.fromJson(user.toJson()).region, 'Bogura');
  });
}
