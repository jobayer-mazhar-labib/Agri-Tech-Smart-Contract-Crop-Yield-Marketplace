import 'package:flutter/foundation.dart';

import '../data/local_db.dart';
import '../models/batch.dart';
import 'photo_storage.dart';

/// The list of batches shown on screen. It always reads from SQLite, so what
/// the agent sees is exactly what is safely stored on the phone.
class BatchStore extends ChangeNotifier {
  final LocalDb db;
  final PhotoStorage photoStorage;

  int? _ownerId;
  List<LocalBatch> batches = const [];
  bool loading = false;

  BatchStore(this.db, this.photoStorage);

  Future<void> open(int ownerId) async {
    _ownerId = ownerId;
    loading = true;
    notifyListeners();
    await db.recoverInterruptedSync();
    await reload();
  }

  void close() {
    _ownerId = null;
    batches = const [];
    notifyListeners();
  }

  Future<void> reload() async {
    final owner = _ownerId;
    if (owner == null) return;
    batches = await db.listBatches(owner);
    loading = false;
    notifyListeners();
  }

  LocalBatch? byId(String clientUuid) {
    for (final batch in batches) {
      if (batch.clientUuid == clientUuid) return batch;
    }
    return null;
  }

  int countWhere(bool Function(LocalBatch) test) => batches.where(test).length;

  int get unsyncedCount => countWhere((b) => b.syncStatus != SyncStatus.synced);

  /// Save a new or edited batch to SQLite and put it in the sync queue.
  Future<void> save(LocalBatch batch, {List<LocalPhoto> removedPhotos = const []}) async {
    await db.saveBatch(batch);
    for (final photo in removedPhotos) {
      photoStorage.deleteFile(photo.localPath);
    }
    await reload();
  }

  /// Only for batches the server has never received.
  Future<void> deleteLocal(LocalBatch batch) async {
    if (!batch.isEditable) return;
    await db.deleteBatch(batch.clientUuid);
    for (final photo in batch.photos) {
      photoStorage.deleteFile(photo.localPath);
    }
    await reload();
  }
}
