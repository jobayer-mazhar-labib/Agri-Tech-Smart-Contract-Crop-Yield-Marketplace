import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../services/auth_controller.dart';
import '../services/batch_store.dart';
import '../widgets/common.dart' as ui;

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  Future<void> _logout(BuildContext context) async {
    final unsynced = context.read<BatchStore>().unsyncedCount;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Log out?'),
        content: Text(unsynced > 0
            ? '$unsynced batch(es) are not uploaded yet. They stay on this phone and will upload after you log in again.'
            : 'You will need internet to log in again.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Log out')),
        ],
      ),
    );
    if (confirmed == true && context.mounted) {
      await context.read<AuthController>().logout();
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final auth = context.watch<AuthController>();
    final user = auth.user;
    if (user == null) return const SizedBox.shrink();

    final (statusLabel, statusBackground, statusForeground) = switch (user.approvalStatus) {
      'approved' => ('Approved', const Color(0xFFDDF3DE), const Color(0xFF1B5E20)),
      'pending' => ('Waiting for approval', const Color(0xFFFFF1CC), const Color(0xFF7A5200)),
      'rejected' => ('Rejected', const Color(0xFFFBDADA), const Color(0xFF8E1B1B)),
      'suspended' => ('Suspended', const Color(0xFFFBDADA), const Color(0xFF8E1B1B)),
      _ => ('Unknown', const Color(0xFFE9ECE6), const Color(0xFF4A5245)),
    };

    return RefreshIndicator(
      onRefresh: auth.refreshProfile,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 28,
                    backgroundColor: theme.colorScheme.primaryContainer,
                    child: Text(user.displayName.characters.first.toUpperCase(),
                        style: theme.textTheme.titleLarge),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(user.displayName, style: theme.textTheme.titleMedium),
                        Text('@${user.username} · Field agent', style: theme.textTheme.bodySmall),
                        const SizedBox(height: 8),
                        ui.StatusChip(label: statusLabel, background: statusBackground, foreground: statusForeground),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Column(
              children: [
                ListTile(
                    leading: const Icon(Icons.map_outlined),
                    title: const Text('Region'),
                    subtitle: Text(user.region.isEmpty ? 'Not set' : user.region)),
                ListTile(
                    leading: const Icon(Icons.phone_outlined),
                    title: const Text('Phone'),
                    subtitle: Text(user.phone.isEmpty ? 'Not set' : user.phone)),
                ListTile(
                    leading: const Icon(Icons.email_outlined),
                    title: const Text('Email'),
                    subtitle: Text(user.email.isEmpty ? 'Not set' : user.email)),
                const ListTile(
                    leading: Icon(Icons.dns_outlined),
                    title: Text('Server'),
                    subtitle: Text(AppConfig.apiBaseUrl)),
              ],
            ),
          ),
          const SizedBox(height: 8),
          Text('Pull down to refresh your approval status.',
              style: theme.textTheme.bodySmall, textAlign: TextAlign.center),
          const SizedBox(height: 24),
          OutlinedButton.icon(
            onPressed: () => _logout(context),
            icon: const Icon(Icons.logout),
            label: const Text('Log out'),
          ),
        ],
      ),
    );
  }
}
