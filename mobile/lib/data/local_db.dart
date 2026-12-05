import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import '../models/batch.dart';

/// The phone's own SQLite database. Everything the agent enters is written
/// here FIRST, so nothing is lost when there is no network or the app closes.
class LocalDb {
  Database? _db;

  static const _schema = [
    '''
    CREATE TABLE batches (
      client_uuid      TEXT PRIMARY KEY,
      owner_id         INTEGER NOT NULL,
      server_id        TEXT,
      batch_code       TEXT,
      crop_name        TEXT NOT NULL,
      quantity_kg      TEXT NOT NULL,
      price_per_kg     TEXT NOT NULL,
      harvest_date     TEXT NOT NULL,
      latitude         TEXT,
      longitude        TEXT,
      region           TEXT NOT NULL,
      notes            TEXT NOT NULL DEFAULT '',
      grade            TEXT,
      grade_confidence REAL,
      grading_status   TEXT NOT NULL DEFAULT 'pending',
      listing_status   TEXT,
      sync_status      TEXT NOT NULL DEFAULT 'pending',
      sync_error       TEXT,
      retry_count      INTEGER NOT NULL DEFAULT 0,
      recorded_at      TEXT NOT NULL,
      updated_at       TEXT NOT NULL
    )
    ''',
    'CREATE INDEX idx_batches_owner_status ON batches (owner_id, sync_status)',
    '''
    CREATE TABLE photos (
      client_uuid       TEXT PRIMARY KEY,
      batch_client_uuid TEXT NOT NULL REFERENCES batches (client_uuid) ON DELETE CASCADE,
      local_path        TEXT,
      remote_url        TEXT,
      uploaded          INTEGER NOT NULL DEFAULT 0,
      captured_at       TEXT NOT NULL
    )
    ''',
    'CREATE INDEX idx_photos_batch ON photos (batch_client_uuid)',
    'CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)',
  ];

  Future<Database> get _database async {
    final existing = _db;
    if (existing != null) return existing;
    final path = p.join(await getDatabasesPath(), 'agritech.db');
    final opened = await openDatabase(
      path,
      version: 1,
      onConfigure: (db) => db.execute('PRAGMA foreign_keys = ON'),
      onCreate: (db, version) async {
        for (final statement in _schema) {
          await db.execute(statement);
        }
      },
    );
    _db = opened;
    return opened;
  }

  /// If the app was killed in the middle of a sync, rows are left marked
  /// "syncing". Put them back in the queue on start-up.
  Future<void> recoverInterruptedSync() async {
    final db = await _database;
    await db.update('batches', {'sync_status': SyncStatus.pending.name},
        where: 'sync_status = ?', whereArgs: [SyncStatus.syncing.name]);
  }

  // --- reading ---------------------------------------------------------------

  Future<List<LocalPhoto>> _photosOf(DatabaseExecutor db, String batchClientUuid) async {
    final rows = await db.query('photos',
        where: 'batch_client_uuid = ?', whereArgs: [batchClientUuid], orderBy: 'captured_at ASC');
    return rows.map(LocalPhoto.fromRow).toList();
  }

  Future<List<LocalBatch>> _hydrate(DatabaseExecutor db, List<Map<String, Object?>> rows) async {
    final result = <LocalBatch>[];
    for (final row in rows) {
      result.add(LocalBatch.fromRow(row, await _photosOf(db, row['client_uuid'] as String)));
    }
    return result;
  }

  Future<List<LocalBatch>> listBatches(int ownerId) async {
    final db = await _database;
    final rows = await db.query('batches',
        where: 'owner_id = ?', whereArgs: [ownerId], orderBy: 'recorded_at DESC');
    return _hydrate(db, rows);
  }

  Future<LocalBatch?> getBatch(String clientUuid) async {
    final db = await _database;
    final rows = await db.query('batches', where: 'client_uuid = ?', whereArgs: [clientUuid], limit: 1);
    if (rows.isEmpty) return null;
    return (await _hydrate(db, rows)).first;
  }

  /// Batches that still need to go to the server, oldest first.
  Future<List<LocalBatch>> batchesToSync(int ownerId) async {
    final db = await _database;
    final rows = await db.query('batches',
        where: 'owner_id = ? AND sync_status IN (?, ?)',
        whereArgs: [ownerId, SyncStatus.pending.name, SyncStatus.failed.name],
        orderBy: 'recorded_at ASC');
    return _hydrate(db, rows);
  }

  // --- writing ---------------------------------------------------------------

  /// Insert or fully replace a batch and its photos in ONE transaction: either
  /// everything is saved or nothing is.
  Future<void> saveBatch(LocalBatch batch) async {
    final db = await _database;
    await db.transaction((txn) async {
      final exists = (await txn.query('batches',
              columns: ['client_uuid'], where: 'client_uuid = ?', whereArgs: [batch.clientUuid]))
          .isNotEmpty;
      if (exists) {
        await txn.update('batches', batch.toRow(),
            where: 'client_uuid = ?', whereArgs: [batch.clientUuid]);
        await txn.delete('photos', where: 'batch_client_uuid = ?', whereArgs: [batch.clientUuid]);
      } else {
        await txn.insert('batches', batch.toRow());
      }
      for (final photo in batch.photos) {
        await txn.insert('photos', photo.toRow());
      }
    });
  }

  Future<void> updateBatchFields(String clientUuid, Map<String, Object?> fields) async {
    final db = await _database;
    await db.update('batches', fields, where: 'client_uuid = ?', whereArgs: [clientUuid]);
  }

  Future<void> markPhotoUploaded(String photoClientUuid, String? remoteUrl) async {
    final db = await _database;
    await db.update('photos', {'uploaded': 1, 'remote_url': remoteUrl},
        where: 'client_uuid = ?', whereArgs: [photoClientUuid]);
  }

  /// Copy the server-owned fields (grade, listing, ...) onto the local row.
  Future<void> applyServerState(ServerBatchState state) async {
    final db = await _database;
    await db.transaction((txn) async {
      await txn.update(
        'batches',
        {
          'server_id': state.serverId,
          'batch_code': state.batchCode,
          'grade': state.grade,
          'grade_confidence': state.gradeConfidence,
          'grading_status': state.gradingStatus,
          'listing_status': state.listingStatus,
        },
        where: 'client_uuid = ?',
        whereArgs: [state.clientUuid],
      );
      for (final entry in state.photoUrls.entries) {
        await txn.update('photos', {'uploaded': 1, 'remote_url': entry.value},
            where: 'client_uuid = ?', whereArgs: [entry.key]);
      }
    });
  }

  /// A batch that exists on the server but not on this phone (new phone,
  /// reinstalled app). Stored as already synced, with server photo URLs.
  Future<void> insertFromServer(int ownerId, ServerBatchState state) async {
    final json = state.raw;
    final now = DateTime.now();
    final batch = LocalBatch(
      clientUuid: state.clientUuid,
      ownerId: ownerId,
      serverId: state.serverId,
      batchCode: state.batchCode,
      cropName: (json['crop_name'] ?? '') as String,
      quantityKg: (json['quantity_kg'] ?? '0') as String,
      pricePerKg: (json['price_per_kg'] ?? '0') as String,
      harvestDate: (json['harvest_date'] ?? '') as String,
      latitude: json['latitude'] as String?,
      longitude: json['longitude'] as String?,
      region: (json['region'] ?? '') as String,
      notes: (json['notes'] ?? '') as String,
      grade: state.grade,
      gradeConfidence: state.gradeConfidence,
      gradingStatus: state.gradingStatus,
      listingStatus: state.listingStatus,
      syncStatus: SyncStatus.synced,
      recordedAt: DateTime.tryParse((json['recorded_at'] ?? json['created_at'] ?? '') as String) ?? now,
      updatedAt: now,
      photos: [
        for (final photo in (json['photos'] as List<dynamic>? ?? const []))
          LocalPhoto(
            clientUuid: (photo as Map<String, dynamic>)['client_uuid'] as String,
            batchClientUuid: state.clientUuid,
            remoteUrl: photo['image_url'] as String?,
            uploaded: true,
            capturedAt:
                DateTime.tryParse((photo['captured_at'] ?? photo['created_at'] ?? '') as String) ?? now,
          ),
      ],
    );
    await saveBatch(batch);
  }

  Future<void> deleteBatch(String clientUuid) async {
    final db = await _database;
    await db.delete('batches', where: 'client_uuid = ?', whereArgs: [clientUuid]);
  }

  // --- small key/value store ---------------------------------------------------

  Future<String?> getMeta(String key) async {
    final db = await _database;
    final rows = await db.query('meta', where: 'key = ?', whereArgs: [key], limit: 1);
    return rows.isEmpty ? null : rows.first['value'] as String?;
  }

  Future<void> setMeta(String key, String value) async {
    final db = await _database;
    await db.insert('meta', {'key': key, 'value': value}, conflictAlgorithm: ConflictAlgorithm.replace);
  }
}
