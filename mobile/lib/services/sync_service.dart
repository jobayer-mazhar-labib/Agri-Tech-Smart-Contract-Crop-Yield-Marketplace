import 'dart:async';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';

import '../config.dart';
import '../data/api_client.dart';
import '../data/local_db.dart';
import '../models/batch.dart';
import 'batch_store.dart';

/// What to do with a batch after the server (or the network) said no.
enum SyncDecision {
  /// Temporary problem: keep it in the queue and try again later.
  retryLater,

  /// Temporary problem AND the server is unreachable: stop this sync run.
  retryLaterAndStop,

  /// The agent must log in again. Keep the batch pending and stop.
  sessionEnded,

  /// The server refused the data itself. Needs the agent; do not retry automatically.
  rejected,
}

/// Pure decision logic, separated so it can be unit-tested without a phone.
SyncDecision decideAfterError(ApiException error) {
  if (error.isSessionExpired) return SyncDecision.sessionEnded;
  if (error.isNetworkError) return SyncDecision.retryLaterAndStop;
  if (error.isTemporary) return SyncDecision.retryLater;
  // The agent is waiting for an administrator's approval: not a data problem,
  // it will start working by itself once they are approved.
  if (error.code == 'agent_not_approved') return SyncDecision.retryLater;
  return SyncDecision.rejected; // 400 validation, 403, 404, 409 ...
}

/// Sends locally saved batches to the server and brings back grades.
///
/// Sync order for each batch (docs/API_CONTRACT.md section 9):
///   1. POST /batches/                -> remember server_id
///   2. POST /batches/{id}/photos/    -> once per photo not uploaded yet
///   3. mark the batch "synced"
/// Each finished step is written to SQLite immediately, so an interrupted sync
/// continues from where it stopped. Both POSTs are idempotent on client_uuid,
/// so repeating a step can never create a duplicate on the server.
class SyncService extends ChangeNotifier {
  final ApiClient api;
  final LocalDb db;
  final BatchStore store;
  final Connectivity _connectivity;

  static const _lastPullKeyPrefix = 'last_pull_';

  int? _ownerId;
  StreamSubscription<List<ConnectivityResult>>? _connectivitySub;
  Timer? _timer;

  /// Whether the phone reports any network. (It can still be a network
  /// without internet; the real test is whether a request succeeds.)
  bool online = true;
  bool running = false;
  DateTime? lastSuccessAt;
  String? lastMessage;
  bool _runAgain = false;

  SyncService(this.api, this.db, this.store, {Connectivity? connectivity})
      : _connectivity = connectivity ?? Connectivity();

  /// Start watching the network for this agent. Called after login.
  Future<void> start(int ownerId) async {
    await stop();
    _ownerId = ownerId;
    online = _hasNetwork(await _connectivity.checkConnectivity());
    _connectivitySub = _connectivity.onConnectivityChanged.listen((results) {
      final nowOnline = _hasNetwork(results);
      final cameBack = nowOnline && !online;
      online = nowOnline;
      notifyListeners();
      if (cameBack) syncNow(); // internet returned: sync automatically
    });
    _timer = Timer.periodic(AppConfig.periodicSyncInterval, (_) {
      if (online && store.unsyncedCount > 0) syncNow();
    });
    notifyListeners();
    syncNow();
  }

  Future<void> stop() async {
    await _connectivitySub?.cancel();
    _connectivitySub = null;
    _timer?.cancel();
    _timer = null;
    _ownerId = null;
  }

  bool _hasNetwork(List<ConnectivityResult> results) =>
      results.any((result) => result != ConnectivityResult.none);

  /// Run one sync. Safe to call as often as you like: if a sync is already
  /// running, one more run is queued instead of starting a second in parallel.
  Future<void> syncNow() async {
    final owner = _ownerId;
    if (owner == null) return;
    if (running) {
      _runAgain = true;
      return;
    }
    if (!online) {
      lastMessage = 'Offline. Batches are saved on this phone and will sync when the internet returns.';
      notifyListeners();
      return;
    }

    running = true;
    notifyListeners();
    try {
      final reachedServer = await _pushPending(owner);
      if (reachedServer && _ownerId == owner) {
        await _pullUpdates(owner);
        lastSuccessAt = DateTime.now();
        final left = (await db.batchesToSync(owner)).length;
        lastMessage = left == 0 ? 'Everything is synced.' : '$left batch(es) still waiting.';
      }
    } on ApiException catch (error) {
      lastMessage = error.message;
    } catch (error) {
      lastMessage = 'Sync stopped unexpectedly: $error';
    } finally {
      running = false;
      await store.reload();
      notifyListeners();
    }

    if (_runAgain) {
      _runAgain = false;
      unawaited(syncNow());
    }
  }

  /// Returns false when the server could not be reached (or the session ended).
  Future<bool> _pushPending(int owner) async {
    final queue = await db.batchesToSync(owner);
    for (final queued in queue) {
      await db.updateBatchFields(queued.clientUuid, {'sync_status': SyncStatus.syncing.name});
      await store.reload();
      try {
        await _pushOne(queued);
      } on ApiException catch (error) {
        final decision = decideAfterError(error);
        switch (decision) {
          case SyncDecision.sessionEnded:
            await db.updateBatchFields(queued.clientUuid, {'sync_status': SyncStatus.pending.name});
            lastMessage = error.message;
            return false;
          case SyncDecision.retryLater:
          case SyncDecision.retryLaterAndStop:
            await db.updateBatchFields(queued.clientUuid, {
              'sync_status': SyncStatus.failed.name,
              'sync_error': error.message,
              'retry_count': queued.retryCount + 1,
            });
            if (decision == SyncDecision.retryLaterAndStop) {
              lastMessage = '${error.message} Will retry automatically.';
              return false;
            }
          case SyncDecision.rejected:
            await db.updateBatchFields(queued.clientUuid, {
              'sync_status': SyncStatus.rejected.name,
              'sync_error': error.message,
            });
        }
      }
    }
    return true;
  }

  Future<void> _pushOne(LocalBatch batch) async {
    // Step 1: the batch itself (skipped if an earlier run already did it).
    var serverId = batch.serverId;
    if (serverId == null) {
      final state = await api.createBatch(batch);
      serverId = state.serverId;
      await db.applyServerState(state);
    }

    // Step 2: photos, one at a time, each recorded as soon as it is accepted.
    for (final photo in batch.photos.where((photo) => !photo.uploaded)) {
      final state = await api.uploadPhoto(serverId, photo);
      await db.markPhotoUploaded(photo.clientUuid, state.photoUrls[photo.clientUuid]);
      await db.applyServerState(state); // carries the AI grade when grading succeeded
    }

    // Step 3: done.
    await db.updateBatchFields(batch.clientUuid, {
      'sync_status': SyncStatus.synced.name,
      'sync_error': null,
      'updated_at': DateTime.now().toUtc().toIso8601String(),
    });
  }

  /// Fetch batches changed on the server since the last pull (new grades,
  /// marketplace status) and copy the server-owned fields onto local rows.
  Future<void> _pullUpdates(int owner) async {
    final key = '$_lastPullKeyPrefix$owner';
    final since = await db.getMeta(key);
    final changed = await api.fetchBatches(updatedSince: since);
    DateTime? newest;
    for (final state in changed) {
      final local = await db.getBatch(state.clientUuid);
      if (local == null) {
        await db.insertFromServer(owner, state);
      } else if (local.ownerId == owner) {
        await db.applyServerState(state);
      }
      final updated = state.updatedAt;
      if (updated != null && (newest == null || updated.isAfter(newest))) newest = updated;
    }
    // Use the SERVER's clock (newest updated_at seen), never the phone's:
    // phone clocks are often wrong.
    if (newest != null) await db.setMeta(key, newest.toUtc().toIso8601String());
  }

  /// Ask the server to retry AI grading for one synced batch.
  Future<String?> retryGrading(LocalBatch batch) async {
    final serverId = batch.serverId;
    if (serverId == null) return 'Sync the batch first.';
    try {
      await db.applyServerState(await api.retryGrading(serverId));
      await store.reload();
      return null;
    } on ApiException catch (error) {
      return error.message;
    }
  }

  @override
  void dispose() {
    _connectivitySub?.cancel();
    _timer?.cancel();
    super.dispose();
  }
}
