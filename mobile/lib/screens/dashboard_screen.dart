import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../services/auth_controller.dart';
import '../services/batch_store.dart';
import '../services/sync_service.dart';
import '../widgets/common.dart' as ui;
import 'batch_detail_screen.dart';

class DashboardScreen extends StatelessWidget {
  final VoidCallback onOpenBatches;
  final VoidCallback onOpenSync;
  final VoidCallback onNewBatch;

  const DashboardScreen({
    super.key,
    required this.onOpenBatches,
    required this.onOpenSync,
    required this.onNewBatch,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final user = context.watch<AuthController>().user;
    final store = context.watch<BatchStore>();
    final sync = context.watch<SyncService>();
    if (user == null) return const SizedBox.shrink();
    if (store.loading) return const Center(child: CircularProgressIndicator());

    final waiting = store.countWhere((b) => b.syncStatus == SyncStatus.pending || b.syncStatus == SyncStatus.failed);
    final rejected = store.countWhere((b) => b.syncStatus == SyncStatus.rejected);
    final recent = store.batches.take(3).toList();

    return RefreshIndicator(
      onRefresh: () async {
        await context.read<AuthController>().refreshProfile();
        await sync.syncNow();
      },
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
        children: [
          Text('Hello, ${user.displayName}', style: theme.textTheme.titleLarge),
          const SizedBox(height: 4),
          Row(
            children: [
              Icon(sync.online ? Icons.wifi : Icons.wifi_off,
                  size: 16, color: sync.online ? theme.colorScheme.primary : theme.colorScheme.error),
              const SizedBox(width: 6),
              Text(sync.online ? 'Online' : 'Offline: batches are saved on this phone'),
            ],
          ),
          const SizedBox(height: 16),
          if (!user.isApproved) ...[
            ui.NoticeBox(
              message: switch (user.approvalStatus) {
                'pending' =>
                  'Your account is waiting for administrator approval. You can record batches now; they will be sent once you are approved.',
                'rejected' => 'Your agent application was rejected. Contact the administrator.',
                'suspended' => 'Your account is suspended. Contact the administrator.',
                _ => 'Your account is not approved yet.',
              },
            ),
            const SizedBox(height: 16),
          ],
          if (rejected > 0) ...[
            InkWell(
              onTap: onOpenSync,
              child: ui.NoticeBox(
                isError: true,
                message: '$rejected batch(es) were refused by the server and need fixing. Tap to see why.',
              ),
            ),
            const SizedBox(height: 16),
          ],
          Row(
            children: [
              Expanded(
                  child: _StatCard(
                      label: 'Total batches', value: '${store.batches.length}', icon: Icons.inventory_2_outlined, onTap: onOpenBatches)),
              const SizedBox(width: 12),
              Expanded(
                  child: _StatCard(
                      label: 'Waiting to sync', value: '$waiting', icon: Icons.schedule, onTap: onOpenSync)),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                  child: _StatCard(
                      label: 'Grade A', value: '${store.countWhere((b) => b.grade == 'A')}', icon: Icons.verified_outlined)),
              const SizedBox(width: 12),
              Expanded(
                  child: _StatCard(
                      label: 'Grade B', value: '${store.countWhere((b) => b.grade == 'B')}', icon: Icons.thumb_up_alt_outlined)),
              const SizedBox(width: 12),
              Expanded(
                  child: _StatCard(
                      label: 'Discard', value: '${store.countWhere((b) => b.grade == 'DISCARD')}', icon: Icons.block)),
            ],
          ),
          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: onNewBatch,
            icon: const Icon(Icons.add_a_photo_outlined),
            label: const Text('Register a new crop batch'),
          ),
          const SizedBox(height: 24),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Recent batches', style: theme.textTheme.titleMedium),
              if (store.batches.length > 3) TextButton(onPressed: onOpenBatches, child: const Text('See all')),
            ],
          ),
          const SizedBox(height: 8),
          if (recent.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: Text('No batches yet. Register your first crop batch to see it here.'),
              ),
            )
          else
            for (final batch in recent)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  clipBehavior: Clip.antiAlias,
                  child: ListTile(
                    title: Text(batch.cropName),
                    subtitle: Text('${batch.region} · ${batch.gradeLabel}'),
                    trailing: ui.SyncChip(batch.syncStatus),
                    onTap: () => Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => BatchDetailScreen(clientUuid: batch.clientUuid))),
                  ),
                ),
              ),
        ],
      ),
    );
  }
}

class _StatCard extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  final VoidCallback? onTap;

  const _StatCard({required this.label, required this.value, required this.icon, this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, color: theme.colorScheme.primary),
              const SizedBox(height: 8),
              Text(value, style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
              Text(label, style: theme.textTheme.bodySmall, maxLines: 1, overflow: TextOverflow.ellipsis),
            ],
          ),
        ),
      ),
    );
  }
}
