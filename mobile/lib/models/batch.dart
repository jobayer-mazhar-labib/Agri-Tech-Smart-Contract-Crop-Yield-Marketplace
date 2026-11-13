/// Where a batch is on its way from the phone to the server.
enum SyncStatus {
  /// Saved on the phone, waiting to be sent.
  pending,

  /// Being sent right now.
  syncing,

  /// The server has the batch and all its photos.
  synced,

  /// A temporary problem (no network, server down). Retried automatically.
  failed,

  /// The server refused the data. The agent must fix it; not retried automatically.
  rejected;

  static SyncStatus parse(String? value) =>
      SyncStatus.values.firstWhere((s) => s.name == value, orElse: () => SyncStatus.pending);

  String get label => switch (this) {
        SyncStatus.pending => 'Waiting to sync',
        SyncStatus.syncing => 'Syncing…',
        SyncStatus.synced => 'Synced',
        SyncStatus.failed => 'Will retry',
        SyncStatus.rejected => 'Needs fixing',
      };
}

class LocalPhoto {
  /// Generated on the phone; sent to the server as `client_uuid`.
  final String clientUuid;
  final String batchClientUuid;

  /// File on this phone (null for photos that only exist on the server).
  final String? localPath;
  final String? remoteUrl;
  final bool uploaded;
  final DateTime capturedAt;

  const LocalPhoto({
    required this.clientUuid,
    required this.batchClientUuid,
    this.localPath,
    this.remoteUrl,
    this.uploaded = false,
    required this.capturedAt,
  });

  factory LocalPhoto.fromRow(Map<String, Object?> row) => LocalPhoto(
        clientUuid: row['client_uuid'] as String,
        batchClientUuid: row['batch_client_uuid'] as String,
        localPath: row['local_path'] as String?,
        remoteUrl: row['remote_url'] as String?,
        uploaded: (row['uploaded'] as int) == 1,
        capturedAt: DateTime.parse(row['captured_at'] as String),
      );

  Map<String, Object?> toRow() => {
        'client_uuid': clientUuid,
        'batch_client_uuid': batchClientUuid,
        'local_path': localPath,
        'remote_url': remoteUrl,
        'uploaded': uploaded ? 1 : 0,
        'captured_at': capturedAt.toUtc().toIso8601String(),
      };
}

class LocalBatch {
  /// LOCAL id: generated on the phone, primary key in SQLite, never changes.
  final String clientUuid;

  /// The agent (user id) who owns this row, so two agents sharing a phone
  /// never see each other's batches.
  final int ownerId;

  /// SERVER id: null until the first successful sync.
  final String? serverId;
  final String? batchCode;

  final String cropName;

  /// Decimal numbers are kept as text ("500.00") exactly as the API uses them,
  /// so no rounding errors can creep in.
  final String quantityKg;
  final String pricePerKg;

  /// YYYY-MM-DD
  final String harvestDate;
  final String? latitude;
  final String? longitude;
  final String region;
  final String notes;

  /// "A" | "B" | "DISCARD" | null (not graded yet)
  final String? grade;
  final double? gradeConfidence;

  /// pending | graded | failed
  final String gradingStatus;

  /// active | sold_out | withdrawn | null (not on the marketplace)
  final String? listingStatus;

  final SyncStatus syncStatus;
  final String? syncError;
  final int retryCount;
  final DateTime recordedAt;
  final DateTime updatedAt;
  final List<LocalPhoto> photos;

  const LocalBatch({
    required this.clientUuid,
    required this.ownerId,
    this.serverId,
    this.batchCode,
    required this.cropName,
    required this.quantityKg,
    required this.pricePerKg,
    required this.harvestDate,
    this.latitude,
    this.longitude,
    required this.region,
    this.notes = '',
    this.grade,
    this.gradeConfidence,
    this.gradingStatus = 'pending',
    this.listingStatus,
    this.syncStatus = SyncStatus.pending,
    this.syncError,
    this.retryCount = 0,
    required this.recordedAt,
    required this.updatedAt,
    this.photos = const [],
  });

  bool get hasGps => latitude != null && longitude != null;

  /// A batch can be edited or deleted on the phone only while the server has
  /// never seen it. After that the server copy is the truth.
  bool get isEditable => serverId == null && syncStatus != SyncStatus.syncing;

  String get gradeLabel => switch (grade) {
        'A' => 'Grade A',
        'B' => 'Grade B',
        'DISCARD' => 'Discard',
        _ => gradingStatus == 'failed' ? 'Grading failed' : 'Not graded yet',
      };

  factory LocalBatch.fromRow(Map<String, Object?> row, List<LocalPhoto> photos) => LocalBatch(
        clientUuid: row['client_uuid'] as String,
        ownerId: row['owner_id'] as int,
        serverId: row['server_id'] as String?,
        batchCode: row['batch_code'] as String?,
        cropName: row['crop_name'] as String,
        quantityKg: row['quantity_kg'] as String,
        pricePerKg: row['price_per_kg'] as String,
        harvestDate: row['harvest_date'] as String,
        latitude: row['latitude'] as String?,
        longitude: row['longitude'] as String?,
        region: row['region'] as String,
        notes: (row['notes'] as String?) ?? '',
        grade: row['grade'] as String?,
        gradeConfidence: (row['grade_confidence'] as num?)?.toDouble(),
        gradingStatus: (row['grading_status'] as String?) ?? 'pending',
        listingStatus: row['listing_status'] as String?,
        syncStatus: SyncStatus.parse(row['sync_status'] as String?),
        syncError: row['sync_error'] as String?,
        retryCount: (row['retry_count'] as int?) ?? 0,
        recordedAt: DateTime.parse(row['recorded_at'] as String),
        updatedAt: DateTime.parse(row['updated_at'] as String),
        photos: photos,
      );

  Map<String, Object?> toRow() => {
        'client_uuid': clientUuid,
        'owner_id': ownerId,
        'server_id': serverId,
        'batch_code': batchCode,
        'crop_name': cropName,
        'quantity_kg': quantityKg,
        'price_per_kg': pricePerKg,
        'harvest_date': harvestDate,
        'latitude': latitude,
        'longitude': longitude,
        'region': region,
        'notes': notes,
        'grade': grade,
        'grade_confidence': gradeConfidence,
        'grading_status': gradingStatus,
        'listing_status': listingStatus,
        'sync_status': syncStatus.name,
        'sync_error': syncError,
        'retry_count': retryCount,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
        'updated_at': updatedAt.toUtc().toIso8601String(),
      };

  /// Body of POST /batches/ (docs/API_CONTRACT.md section 4).
  Map<String, dynamic> toApiJson() => {
        'client_uuid': clientUuid,
        'crop_name': cropName,
        'quantity_kg': quantityKg,
        'price_per_kg': pricePerKg,
        'harvest_date': harvestDate,
        'latitude': latitude,
        'longitude': longitude,
        'region': region,
        'notes': notes,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
      };
}

/// The fields the SERVER owns. After a sync they overwrite the local copy.
class ServerBatchState {
  final String serverId;
  final String clientUuid;
  final String? batchCode;
  final String? grade;
  final double? gradeConfidence;
  final String gradingStatus;
  final String? listingStatus;
  final DateTime? updatedAt;
  final Map<String, dynamic> raw;

  const ServerBatchState({
    required this.serverId,
    required this.clientUuid,
    this.batchCode,
    this.grade,
    this.gradeConfidence,
    required this.gradingStatus,
    this.listingStatus,
    this.updatedAt,
    required this.raw,
  });

  factory ServerBatchState.fromJson(Map<String, dynamic> json) => ServerBatchState(
        serverId: json['id'] as String,
        clientUuid: json['client_uuid'] as String,
        batchCode: json['batch_code'] as String?,
        grade: json['grade'] as String?,
        gradeConfidence: (json['grade_confidence'] as num?)?.toDouble(),
        gradingStatus: (json['grading_status'] ?? 'pending') as String,
        listingStatus: json['listing_status'] as String?,
        updatedAt: DateTime.tryParse((json['updated_at'] ?? '') as String),
        raw: json,
      );

  /// client_uuid -> image_url for every photo the server already has.
  Map<String, String> get photoUrls => {
        for (final photo in (raw['photos'] as List<dynamic>? ?? const []))
          (photo as Map<String, dynamic>)['client_uuid'] as String: photo['image_url'] as String,
      };
}
