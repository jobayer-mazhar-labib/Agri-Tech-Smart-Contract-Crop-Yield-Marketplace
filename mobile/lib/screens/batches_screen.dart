import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/batch.dart';
import '../services/batch_store.dart';
import '../services/sync_service.dart';
import '../utils/format.dart';
import '../widgets/common.dart' as ui;
import 'batch_detail_screen.dart';

/// "My crop batches": everything this agent has recorded on this phone.
class BatchesScreen extends StatefulWidget {
  final VoidCallback onNewBatch;
  const BatchesScreen({super.key, required this.onNewBatch});

  @override
  State<BatchesScreen> createState() => _BatchesScreenState();
}

enum _Filter { all, unsynced, synced }

class _BatchesScreenState extends State<BatchesScreen> {
  _Filter _filter = _Filter.all;
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final store = context.watch<BatchStore>();
    if (store.loading) return const Center(child: CircularProgressIndicator());

    if (store.batches.isEmpty) {
      return ui.EmptyState(
        icon: Icons.inventory_2_outlined,
        title: 'No crop batches yet',
        message: 'Batches you register appear here, even without internet.',
        action: FilledButton.icon(
          onPressed: widget.onNewBatch,
          icon: const Icon(Icons.add_a_photo_outlined),
          label: const Text('Register a batch'),
        ),
      );
    }

    final query = _search.trim().toLowerCase();
    final visible = store.batches.where((batch) {
      final matchesFilter = switch (_filter) {
        _Filter.all => true,
        _Filter.unsynced => batch.syncStatus != SyncStatus.synced,
        _Filter.synced => batch.syncStatus == SyncStatus.synced,
      };
      final matchesSearch = query.isEmpty ||
          batch.cropName.toLowerCase().contains(query) ||
          batch.region.toLowerCase().contains(query) ||
          (batch.batchCode ?? '').toLowerCase().contains(query);
      return matchesFilter && matchesSearch;
    }).toList();

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: TextField(
            decoration: const InputDecoration(
              hintText: 'Search crop, region or batch ID',
              prefixIcon: Icon(Icons.search),
              isDense: true,
            ),
            onChanged: (value) => setState(() => _search = value),
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: SegmentedButton<_Filter>(
            segments: const [
              ButtonSegment(value: _Filter.all, label: Text('All')),
              ButtonSegment(value: _Filter.unsynced, label: Text('Not synced')),
              ButtonSegment(value: _Filter.synced, label: Text('Synced')),
            ],
            selected: {_filter},
            onSelectionChanged: (selection) => setState(() => _filter = selection.first),
          ),
        ),
        const SizedBox(height: 8),
        Expanded(
          child: visible.isEmpty
              ? const ui.EmptyState(
                  icon: Icons.search_off,
                  title: 'Nothing matches',
                  message: 'Try a different search or filter.',
                )
              : RefreshIndicator(
                  onRefresh: () => context.read<SyncService>().syncNow(),
                  child: ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                    itemCount: visible.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (context, index) => _BatchCard(batch: visible[index]),
                  ),
                ),
        ),
      ],
    );
  }
}

class _BatchCard extends StatelessWidget {
  final LocalBatch batch;
  const _BatchCard({required this.batch});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => Navigator.of(context)
            .push(MaterialPageRoute(builder: (_) => BatchDetailScreen(clientUuid: batch.clientUuid))),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: SizedBox(
                  width: 72,
                  height: 72,
                  child: batch.photos.isEmpty
                      ? Container(color: const Color(0xFFE9ECE6), child: const Icon(Icons.image_outlined))
                      : ui.BatchPhotoView(batch.photos.first),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(batch.cropName,
                        style: theme.textTheme.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 2),
                    Text('${kilograms(batch.quantityKg)} · ${taka(batch.pricePerKg)}/kg',
                        style: theme.textTheme.bodyMedium),
                    Text('${batch.region} · harvested ${prettyDate(batch.harvestDate)}',
                        style: theme.textTheme.bodySmall, maxLines: 1, overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 8),
                    Wrap(spacing: 6, runSpacing: 6, children: [ui.SyncChip(batch.syncStatus), ui.GradeChip(batch)]),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right),
            ],
          ),
        ),
      ),
    );
  }
}
