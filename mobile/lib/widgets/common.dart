import 'dart:io';

import 'package:flutter/material.dart';

import '../models/batch.dart';

/// Small coloured label, e.g. "Synced" or "Grade A".
class StatusChip extends StatelessWidget {
  final String label;
  final Color background;
  final Color foreground;
  final IconData? icon;

  const StatusChip({
    super.key,
    required this.label,
    required this.background,
    required this.foreground,
    this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[Icon(icon, size: 14, color: foreground), const SizedBox(width: 4)],
          Text(label, style: TextStyle(color: foreground, fontSize: 12, fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class SyncChip extends StatelessWidget {
  final SyncStatus status;
  const SyncChip(this.status, {super.key});

  @override
  Widget build(BuildContext context) {
    final (background, foreground, icon) = switch (status) {
      SyncStatus.synced => (const Color(0xFFDDF3DE), const Color(0xFF1B5E20), Icons.cloud_done_outlined),
      SyncStatus.syncing => (const Color(0xFFDCEBFB), const Color(0xFF0D47A1), Icons.sync),
      SyncStatus.pending => (const Color(0xFFFFF1CC), const Color(0xFF7A5200), Icons.schedule),
      SyncStatus.failed => (const Color(0xFFFFE3CC), const Color(0xFF8A3B00), Icons.refresh),
      SyncStatus.rejected => (const Color(0xFFFBDADA), const Color(0xFF8E1B1B), Icons.error_outline),
    };
    return StatusChip(label: status.label, background: background, foreground: foreground, icon: icon);
  }
}

class GradeChip extends StatelessWidget {
  final LocalBatch batch;
  const GradeChip(this.batch, {super.key});

  @override
  Widget build(BuildContext context) {
    final (background, foreground) = switch (batch.grade) {
      'A' => (const Color(0xFFDDF3DE), const Color(0xFF1B5E20)),
      'B' => (const Color(0xFFFFF1CC), const Color(0xFF7A5200)),
      'DISCARD' => (const Color(0xFFFBDADA), const Color(0xFF8E1B1B)),
      _ => (const Color(0xFFE9ECE6), const Color(0xFF4A5245)),
    };
    return StatusChip(label: batch.gradeLabel, background: background, foreground: foreground);
  }
}

/// Shown instead of a list when there is nothing in it.
class EmptyState extends StatelessWidget {
  final IconData icon;
  final String title;
  final String message;
  final Widget? action;

  const EmptyState({super.key, required this.icon, required this.title, required this.message, this.action});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 56, color: theme.colorScheme.primary),
            const SizedBox(height: 16),
            Text(title, style: theme.textTheme.titleMedium, textAlign: TextAlign.center),
            const SizedBox(height: 8),
            Text(message, style: theme.textTheme.bodyMedium, textAlign: TextAlign.center),
            if (action != null) ...[const SizedBox(height: 20), action!],
          ],
        ),
      ),
    );
  }
}

/// Coloured message box for warnings and errors inside a screen.
class NoticeBox extends StatelessWidget {
  final String message;
  final bool isError;
  final IconData? icon;

  const NoticeBox({super.key, required this.message, this.isError = false, this.icon});

  @override
  Widget build(BuildContext context) {
    final background = isError ? const Color(0xFFFBDADA) : const Color(0xFFFFF1CC);
    final foreground = isError ? const Color(0xFF8E1B1B) : const Color(0xFF7A5200);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(12)),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon ?? (isError ? Icons.error_outline : Icons.info_outline), color: foreground, size: 20),
          const SizedBox(width: 8),
          Expanded(child: Text(message, style: TextStyle(color: foreground))),
        ],
      ),
    );
  }
}

/// One crop photo: from the phone's own file when it has one, otherwise from the server.
class BatchPhotoView extends StatelessWidget {
  final LocalPhoto photo;
  final BoxFit fit;
  const BatchPhotoView(this.photo, {super.key, this.fit = BoxFit.cover});

  Widget _placeholder(BuildContext context, IconData icon) => Container(
        color: const Color(0xFFE9ECE6),
        alignment: Alignment.center,
        child: Icon(icon, color: const Color(0xFF6B7466)),
      );

  @override
  Widget build(BuildContext context) {
    final path = photo.localPath;
    if (path != null && File(path).existsSync()) {
      return Image.file(File(path), fit: fit, errorBuilder: (c, e, s) => _placeholder(c, Icons.broken_image_outlined));
    }
    final url = photo.remoteUrl;
    if (url != null) {
      return Image.network(
        url,
        fit: fit,
        errorBuilder: (c, e, s) => _placeholder(c, Icons.cloud_off_outlined), // offline: cannot load
        loadingBuilder: (c, child, progress) =>
            progress == null ? child : const Center(child: CircularProgressIndicator(strokeWidth: 2)),
      );
    }
    return _placeholder(context, Icons.image_not_supported_outlined);
  }
}

void showMessage(BuildContext context, String message, {bool isError = false}) {
  final messenger = ScaffoldMessenger.of(context);
  messenger.hideCurrentSnackBar();
  messenger.showSnackBar(SnackBar(
    content: Text(message),
    backgroundColor: isError ? Theme.of(context).colorScheme.error : null,
    behavior: SnackBarBehavior.floating,
  ));
}
