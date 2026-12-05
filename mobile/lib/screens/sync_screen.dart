import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../services/batch_store.dart';
import '../services/sync_service.dart';
import '../utils/format.dart';
import '../widgets/common.dart' as ui;
import 'batch_detail_screen.dart';

/// Shows what is still on the phone only, what went wrong, and lets the agent
/// start a sync by hand.
class SyncScreen extends StatelessWidget {
  const SyncScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final sync = context.watch<SyncService>();
    final store = context.watch<BatchStore>();
    final unsynced = store.batches.where((b) => b.syncStatus != SyncStatus.synced).toList();
    final synced = store.batches.length - unsynced.length;

    return RefreshIndicator(
      onRefresh: sync.syncNow,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(sync.online ? Icons.wifi : Icons.wifi_off,
                          color: sync.online ? theme.colorScheme.primary : theme.colorScheme.error),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(sync.online ? 'Network available' : 'No network',
                            style: theme.textTheme.titleMedium),
                      ),
                      if (sync.running)
                        const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.5)),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Text('$synced synced · ${unsynced.length} not synced yet'),
                  const SizedBox(height: 4),
                  Text(
                    sync.lastSuccessAt == null
                        ? 'No successful sync since the app was opened.'
                        : 'Last successful sync: ${prettyDateTime(sync.lastSuccessAt!)}',
                    style: theme.textTheme.bodySmall,
                  ),
                  if (sync.lastMessage != null) ...[
                    const SizedBox(height: 8),
                    Text(sync.lastMessage!, style: theme.textTheme.bodySmall),
                  ],
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: sync.running ? null : sync.syncNow,
                    icon: const Icon(Icons.sync),
                    label: Text(sync.running ? 'Syncing…' : 'Sync now'),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),
          Text('Not synced yet', style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          if (unsynced.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: Row(
                  children: [
                    Icon(Icons.cloud_done_outlined),
                    SizedBox(width: 12),
                    Expanded(child: Text('Everything on this phone has been uploaded.')),
                  ],
                ),
              ),
            )
          else
            for (final batch in unsynced)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  clipBehavior: Clip.antiAlias,
                  child: ListTile(
                    isThreeLine: batch.syncError != null,
                    title: Text('${batch.cropName} · ${kilograms(batch.quantityKg)}'),
                    subtitle: Text(
                      [
                        'Recorded ${prettyDateTime(batch.recordedAt)}',
                        '${batch.photos.where((p) => p.uploaded).length}/${batch.photos.length} photos uploaded',
                        if (batch.syncError != null) batch.syncError!,
                      ].join('\n'),
                    ),
                    trailing: ui.SyncChip(batch.syncStatus),
                    onTap: () => Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => BatchDetailScreen(clientUuid: batch.clientUuid))),
                  ),
                ),
              ),
          const SizedBox(height: 16),
          Text(
            'Batches are saved on this phone first. They upload automatically when the '
            'internet returns, when you open the app, and every minute while it is open. '
            'Sending the same batch twice is safe: the server recognises it and keeps one copy.',
            style: theme.textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}
