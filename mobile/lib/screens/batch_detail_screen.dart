import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../services/batch_store.dart';
import '../services/sync_service.dart';
import '../utils/format.dart';
import '../widgets/common.dart' as ui;
import 'batch_form_screen.dart';

class BatchDetailScreen extends StatelessWidget {
  /// The batch's LOCAL id. The screen re-reads the batch from the store on
  /// every rebuild, so sync progress and new grades appear by themselves.
  final String clientUuid;
  const BatchDetailScreen({super.key, required this.clientUuid});

  Future<void> _delete(BuildContext context, LocalBatch batch) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete this batch?'),
        content: const Text('It has not been uploaded, so it will be removed completely, with its photos.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed != true || !context.mounted) return;
    final navigator = Navigator.of(context);
    await context.read<BatchStore>().deleteLocal(batch);
    navigator.pop();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final batch = context.watch<BatchStore>().byId(clientUuid);
    final sync = context.watch<SyncService>();

    if (batch == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Batch')),
        body: const ui.EmptyState(
          icon: Icons.inventory_2_outlined,
          title: 'Batch not found',
          message: 'It may have been deleted from this phone.',
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(batch.cropName),
        actions: [
          if (batch.isEditable) ...[
            IconButton(
              tooltip: 'Edit',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () => Navigator.of(context)
                  .push(MaterialPageRoute(builder: (_) => BatchFormScreen(existing: batch))),
            ),
            IconButton(
              tooltip: 'Delete',
              icon: const Icon(Icons.delete_outline),
              onPressed: () => _delete(context, batch),
            ),
          ],
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // ---- photos
          if (batch.photos.isNotEmpty)
            SizedBox(
              height: 220,
              child: PageView(
                children: [
                  for (final photo in batch.photos)
                    Padding(
                      padding: const EdgeInsets.only(right: 4),
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          ClipRRect(borderRadius: BorderRadius.circular(16), child: ui.BatchPhotoView(photo)),
                          Positioned(
                            left: 8,
                            bottom: 8,
                            child: ui.StatusChip(
                              label: photo.uploaded ? 'Uploaded' : 'On this phone only',
                              background: Colors.black54,
                              foreground: Colors.white,
                              icon: photo.uploaded ? Icons.cloud_done_outlined : Icons.phone_android,
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          if (batch.photos.length > 1)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text('${batch.photos.length} photos · swipe to see them',
                  style: theme.textTheme.bodySmall, textAlign: TextAlign.center),
            ),
          const SizedBox(height: 16),

          // ---- sync
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text('Synchronization', style: theme.textTheme.titleMedium),
                      ui.SyncChip(batch.syncStatus),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(switch (batch.syncStatus) {
                    SyncStatus.synced => 'Stored on the server with all photos.',
                    SyncStatus.syncing => 'Uploading now…',
                    SyncStatus.pending => 'Saved on this phone. It uploads automatically when there is internet.',
                    SyncStatus.failed =>
                      'The last upload did not finish. It will be retried automatically (attempts so far: ${batch.retryCount}).',
                    SyncStatus.rejected => batch.isEditable
                        ? 'The server refused this batch. Edit it to fix the problem, then save again.'
                        : 'The server refused part of this batch. Show this screen to your administrator.',
                  }),
                  if (batch.syncError != null && batch.syncStatus != SyncStatus.synced) ...[
                    const SizedBox(height: 8),
                    ui.NoticeBox(message: batch.syncError!, isError: batch.syncStatus == SyncStatus.rejected),
                  ],
                  if (batch.syncStatus == SyncStatus.pending || batch.syncStatus == SyncStatus.failed) ...[
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                      onPressed: sync.running ? null : sync.syncNow,
                      icon: const Icon(Icons.sync),
                      label: Text(sync.running ? 'Syncing…' : 'Sync now'),
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),

          // ---- grade
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text('Quality grade', style: theme.textTheme.titleMedium),
                      ui.GradeChip(batch),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (batch.grade != null)
                    Text(batch.gradeConfidence != null
                        ? 'AI confidence: ${percent(batch.gradeConfidence)}'
                        : 'Set manually by an administrator.')
                  else if (batch.serverId == null)
                    const Text('The grade is worked out on the server after the photos are uploaded.')
                  else if (batch.gradingStatus == 'failed') ...[
                    const Text('The server could not grade the photos. Your batch and photos are safe.'),
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                      onPressed: () async {
                        final problem = await sync.retryGrading(batch);
                        if (context.mounted) {
                          ui.showMessage(context, problem ?? 'Grading requested.', isError: problem != null);
                        }
                      },
                      icon: const Icon(Icons.refresh),
                      label: const Text('Try grading again'),
                    ),
                  ] else
                    const Text('Not graded yet. Pull down on the batch list to check for updates.'),
                  if (batch.grade != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      'The grade is estimated from leaf photos. It is a guide, not a certificate of produce quality.',
                      style: theme.textTheme.bodySmall,
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),

          // ---- details
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Batch details', style: theme.textTheme.titleMedium),
                  const SizedBox(height: 8),
                  _Row('Batch ID', batch.batchCode ?? 'Given after first sync'),
                  _Row('Crop', batch.cropName),
                  _Row('Quantity', kilograms(batch.quantityKg)),
                  _Row('Price per kg', taka(batch.pricePerKg)),
                  _Row('Harvest date', prettyDate(batch.harvestDate)),
                  _Row('Region', batch.region),
                  _Row('GPS', batch.hasGps ? '${batch.latitude}, ${batch.longitude}' : 'Not recorded'),
                  _Row('Recorded', prettyDateTime(batch.recordedAt)),
                  _Row(
                      'Marketplace',
                      switch (batch.listingStatus) {
                        'active' => 'Listed for buyers',
                        'sold_out' => 'Sold out',
                        'withdrawn' => 'Withdrawn',
                        _ => 'Not listed',
                      }),
                  if (batch.notes.isNotEmpty) _Row('Notes', batch.notes),
                ],
              ),
            ),
          ),
          const SizedBox(height: 24),
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  final String label;
  final String value;
  const _Row(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 112, child: Text(label, style: theme.textTheme.bodySmall)),
          Expanded(child: Text(value, style: theme.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}
