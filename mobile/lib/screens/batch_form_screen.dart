import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:uuid/uuid.dart';

import '../config.dart';
import '../models/batch.dart';
import '../services/auth_controller.dart';
import '../services/batch_store.dart';
import '../services/location_service.dart';
import '../services/photo_storage.dart';
import '../services/sync_service.dart';
import '../utils/format.dart';
import '../utils/validators.dart';
import '../widgets/common.dart' as ui;
import 'camera_screen.dart';

/// Register a new crop batch, or edit one that has not reached the server yet.
/// Works completely offline: "Save" writes to SQLite; the upload happens later.
class BatchFormScreen extends StatefulWidget {
  /// Pass a batch to edit it; leave null to create a new one.
  final LocalBatch? existing;
  const BatchFormScreen({super.key, this.existing});

  @override
  State<BatchFormScreen> createState() => _BatchFormScreenState();
}

class _BatchFormScreenState extends State<BatchFormScreen> {
  static const _uuid = Uuid();

  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _crop;
  late final TextEditingController _quantity;
  late final TextEditingController _price;
  late final TextEditingController _region;
  late final TextEditingController _notes;

  /// The batch's local ID. Created the moment the form opens and never changed,
  /// so saving twice can never produce two batches.
  late final String _batchClientUuid;

  DateTime? _harvestDate;
  String? _latitude;
  String? _longitude;
  double? _gpsAccuracy;
  bool _locating = false;
  String? _gpsError;
  bool _gpsNeedsSettings = false;

  late List<LocalPhoto> _photos;
  final List<LocalPhoto> _removedPhotos = [];
  bool _addingPhoto = false;
  bool _saving = false;
  bool _submittedOnce = false;
  bool _dirty = false;

  bool get _isEdit => widget.existing != null;

  @override
  void initState() {
    super.initState();
    final existing = widget.existing;
    final user = context.read<AuthController>().user;
    _batchClientUuid = existing?.clientUuid ?? _uuid.v4();
    _crop = TextEditingController(text: existing?.cropName ?? '');
    _quantity = TextEditingController(text: existing?.quantityKg ?? '');
    _price = TextEditingController(text: existing?.pricePerKg ?? '');
    _region = TextEditingController(text: existing?.region ?? user?.region ?? '');
    _notes = TextEditingController(text: existing?.notes ?? '');
    _harvestDate = existing == null ? null : DateTime.tryParse(existing.harvestDate);
    _latitude = existing?.latitude;
    _longitude = existing?.longitude;
    _photos = List.of(existing?.photos ?? const []);
  }

  @override
  void dispose() {
    _crop.dispose();
    _quantity.dispose();
    _price.dispose();
    _region.dispose();
    _notes.dispose();
    super.dispose();
  }

  // --- harvest date ------------------------------------------------------------

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _harvestDate ?? now,
      firstDate: DateTime(now.year - 2),
      lastDate: now, // the future cannot be chosen
      helpText: 'Harvest date',
    );
    if (picked != null) {
      setState(() {
        _harvestDate = picked;
        _dirty = true;
      });
    }
  }

  // --- GPS -----------------------------------------------------------------------

  Future<void> _getLocation() async {
    setState(() {
      _locating = true;
      _gpsError = null;
      _gpsNeedsSettings = false;
    });
    try {
      final fix = await context.read<LocationService>().currentPosition();
      if (!mounted) return;
      setState(() {
        _latitude = Validators.coordinate(fix.latitude);
        _longitude = Validators.coordinate(fix.longitude);
        _gpsAccuracy = fix.accuracyMetres;
        _dirty = true;
      });
    } on LocationFailure catch (failure) {
      if (!mounted) return;
      setState(() {
        _gpsError = failure.message;
        _gpsNeedsSettings = failure.openSettings;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _gpsError = 'Could not read the location. Try again.');
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  // --- photos ----------------------------------------------------------------------

  Future<void> _addPhoto() async {
    if (_photos.length >= AppConfig.maxPhotosPerBatch || _addingPhoto) return;
    final capturedPath =
        await Navigator.of(context).push<String>(MaterialPageRoute(builder: (_) => const CameraScreen()));
    if (capturedPath == null || !mounted) return;
    setState(() => _addingPhoto = true);
    try {
      final photoId = _uuid.v4();
      final storedPath = await context.read<PhotoStorage>().importCapturedPhoto(capturedPath, photoId);
      if (!mounted) return;
      setState(() {
        _photos.add(LocalPhoto(
          clientUuid: photoId,
          batchClientUuid: _batchClientUuid,
          localPath: storedPath,
          capturedAt: DateTime.now(),
        ));
        _dirty = true;
      });
    } catch (_) {
      if (mounted) ui.showMessage(context, 'The photo could not be saved. Check free storage and try again.', isError: true);
    } finally {
      if (mounted) setState(() => _addingPhoto = false);
    }
  }

  void _removePhoto(LocalPhoto photo) {
    setState(() {
      _photos.remove(photo);
      _removedPhotos.add(photo);
      _dirty = true;
    });
  }

  // --- save ------------------------------------------------------------------------

  String? get _dateError => Validators.harvestDate(_harvestDate);
  String? get _photoError => Validators.photos(_photos.length, max: AppConfig.maxPhotosPerBatch);

  Future<void> _save() async {
    if (_saving) return;
    setState(() => _submittedOnce = true);
    final fieldsOk = _formKey.currentState!.validate();
    if (!fieldsOk || _dateError != null || _photoError != null) {
      ui.showMessage(context, 'Please fix the highlighted fields.', isError: true);
      return;
    }
    final user = context.read<AuthController>().user;
    if (user == null) return;

    setState(() => _saving = true);
    final now = DateTime.now();
    final existing = widget.existing;
    final batch = LocalBatch(
      clientUuid: _batchClientUuid,
      ownerId: user.id,
      cropName: _crop.text.trim(),
      quantityKg: Validators.normaliseDecimal(_quantity.text),
      pricePerKg: Validators.normaliseDecimal(_price.text),
      harvestDate: toApiDate(_harvestDate!),
      latitude: _latitude,
      longitude: _longitude,
      region: _region.text.trim(),
      notes: _notes.text.trim(),
      syncStatus: SyncStatus.pending, // (re)queued for upload
      recordedAt: existing?.recordedAt ?? now,
      updatedAt: now,
      photos: _photos,
    );
    try {
      await context.read<BatchStore>().save(batch, removedPhotos: _removedPhotos);
    } catch (_) {
      if (!mounted) return;
      setState(() => _saving = false);
      ui.showMessage(context, 'Could not save on this phone. Check free storage and try again.', isError: true);
      return;
    }
    if (!mounted) return;
    final sync = context.read<SyncService>();
    final online = sync.online;
    sync.syncNow(); // not awaited: the upload continues in the background
    _dirty = false;
    final messenger = ScaffoldMessenger.of(context); // looked up before this screen closes
    Navigator.of(context).pop(true);
    messenger.showSnackBar(SnackBar(
      behavior: SnackBarBehavior.floating,
      content: Text(online
          ? 'Batch saved. Uploading now…'
          : 'Batch saved on this phone. It will upload when the internet returns.'),
    ));
  }

  Future<bool> _confirmDiscard() async {
    if (!_dirty) return true;
    final leave = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Discard this batch?'),
        content: const Text('What you entered on this screen has not been saved.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep editing')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Discard')),
        ],
      ),
    );
    if (!mounted) return false;
    if (leave == true && !_isEdit) {
      // Photos taken for a batch that is being thrown away.
      final storage = context.read<PhotoStorage>();
      for (final photo in _photos) {
        storage.deleteFile(photo.localPath);
      }
    }
    return leave ?? false;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final online = context.select<SyncService, bool>((sync) => sync.online);
    final errorStyle = TextStyle(color: theme.colorScheme.error, fontSize: 12);
    final decimalInput = <TextInputFormatter>[FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))];

    return PopScope(
      canPop: !_dirty,
      onPopInvokedWithResult: (didPop, result) async {
        if (didPop) return;
        final navigator = Navigator.of(context);
        if (await _confirmDiscard()) {
          _dirty = false;
          navigator.pop();
        }
      },
      child: Scaffold(
        appBar: AppBar(title: Text(_isEdit ? 'Edit crop batch' : 'New crop batch')),
        body: Form(
          key: _formKey,
          autovalidateMode: _submittedOnce ? AutovalidateMode.onUserInteraction : AutovalidateMode.disabled,
          onChanged: () => _dirty = true,
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (!online) ...[
                const ui.NoticeBox(
                  icon: Icons.wifi_off,
                  message: 'You are offline. The batch will be saved on this phone and uploaded later.',
                ),
                const SizedBox(height: 16),
              ],

              // ---- photos
              Text('Crop photos', style: theme.textTheme.titleMedium),
              const SizedBox(height: 4),
              Text('${_photos.length} of ${AppConfig.maxPhotosPerBatch}. The AI grade is based on these photos.',
                  style: theme.textTheme.bodySmall),
              const SizedBox(height: 8),
              SizedBox(
                height: 104,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  children: [
                    for (final photo in _photos)
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: Stack(
                          children: [
                            ClipRRect(
                              borderRadius: BorderRadius.circular(12),
                              child: SizedBox(width: 104, height: 104, child: ui.BatchPhotoView(photo)),
                            ),
                            Positioned(
                              top: 2,
                              right: 2,
                              child: IconButton.filledTonal(
                                tooltip: 'Remove photo',
                                visualDensity: VisualDensity.compact,
                                icon: const Icon(Icons.close, size: 18),
                                onPressed: () => _removePhoto(photo),
                              ),
                            ),
                          ],
                        ),
                      ),
                    if (_photos.length < AppConfig.maxPhotosPerBatch)
                      SizedBox(
                        width: 104,
                        child: OutlinedButton(
                          style: OutlinedButton.styleFrom(padding: EdgeInsets.zero),
                          onPressed: _addingPhoto ? null : _addPhoto,
                          child: _addingPhoto
                              ? const CircularProgressIndicator(strokeWidth: 2)
                              : const Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [Icon(Icons.add_a_photo_outlined), SizedBox(height: 6), Text('Add photo')],
                                ),
                        ),
                      ),
                  ],
                ),
              ),
              if (_submittedOnce && _photoError != null)
                Padding(padding: const EdgeInsets.only(top: 6, left: 12), child: Text(_photoError!, style: errorStyle)),
              const SizedBox(height: 24),

              // ---- crop details
              Text('Crop details', style: theme.textTheme.titleMedium),
              const SizedBox(height: 12),
              TextFormField(
                controller: _crop,
                decoration: const InputDecoration(labelText: 'Crop name', hintText: 'For example: Tomato'),
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
                maxLength: 80,
                validator: Validators.cropName,
              ),
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _quantity,
                      decoration: const InputDecoration(labelText: 'Quantity', suffixText: 'kg', errorMaxLines: 3),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: decimalInput,
                      textInputAction: TextInputAction.next,
                      validator: Validators.quantityKg,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: TextFormField(
                      controller: _price,
                      decoration: const InputDecoration(
                          labelText: 'Price per kg', prefixText: '৳ ', errorMaxLines: 3),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: decimalInput,
                      textInputAction: TextInputAction.next,
                      validator: Validators.pricePerKg,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              InkWell(
                onTap: _pickDate,
                borderRadius: BorderRadius.circular(12),
                child: InputDecorator(
                  decoration: InputDecoration(
                    labelText: 'Harvest date',
                    suffixIcon: const Icon(Icons.calendar_today_outlined),
                    errorText: _submittedOnce ? _dateError : null,
                  ),
                  child: Text(_harvestDate == null ? 'Tap to choose' : prettyDate(toApiDate(_harvestDate!))),
                ),
              ),
              const SizedBox(height: 16),
              TextFormField(
                controller: _region,
                decoration: const InputDecoration(labelText: 'Region / district'),
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
                validator: Validators.region,
              ),
              const SizedBox(height: 16),
              TextFormField(
                controller: _notes,
                decoration: const InputDecoration(labelText: 'Notes (optional)'),
                maxLines: 3,
                maxLength: 500,
                validator: Validators.notes,
              ),
              const SizedBox(height: 16),

              // ---- GPS
              Text('Farm location (GPS)', style: theme.textTheme.titleMedium),
              const SizedBox(height: 4),
              Text('Optional. GPS works without internet.', style: theme.textTheme.bodySmall),
              const SizedBox(height: 8),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.location_on_outlined, color: theme.colorScheme.primary),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              _latitude == null
                                  ? 'No location recorded'
                                  : '$_latitude, $_longitude'
                                      '${_gpsAccuracy == null ? '' : '  (±${_gpsAccuracy!.round()} m)'}',
                            ),
                          ),
                          if (_latitude != null)
                            IconButton(
                              tooltip: 'Clear location',
                              icon: const Icon(Icons.close),
                              onPressed: () => setState(() {
                                _latitude = null;
                                _longitude = null;
                                _gpsAccuracy = null;
                                _dirty = true;
                              }),
                            ),
                        ],
                      ),
                      if (_gpsError != null) ...[
                        const SizedBox(height: 8),
                        ui.NoticeBox(message: _gpsError!, isError: true),
                        if (_gpsNeedsSettings)
                          TextButton(
                            onPressed: () => context.read<LocationService>().openSettings(),
                            child: const Text('Open settings'),
                          ),
                      ],
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        onPressed: _locating ? null : _getLocation,
                        icon: _locating
                            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                            : const Icon(Icons.my_location),
                        label: Text(_locating
                            ? 'Getting location…'
                            : _latitude == null
                                ? 'Use current location'
                                : 'Update location'),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),
              FilledButton.icon(
                onPressed: _saving ? null : _save,
                icon: _saving
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.save_outlined),
                label: Text(_isEdit ? 'Save changes' : 'Save batch'),
              ),
              const SizedBox(height: 24),
            ],
          ),
        ),
      ),
    );
  }
}
