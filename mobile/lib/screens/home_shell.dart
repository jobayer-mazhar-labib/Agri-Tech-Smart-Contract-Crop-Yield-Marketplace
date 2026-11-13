import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../services/batch_store.dart';
import 'batch_form_screen.dart';
import 'batches_screen.dart';
import 'dashboard_screen.dart';
import 'profile_screen.dart';
import 'sync_screen.dart';

/// The four main tabs, with a bottom navigation bar.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;

  void _goTo(int tab) => setState(() => _tab = tab);

  Future<void> _newBatch() async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const BatchFormScreen()));
  }

  @override
  Widget build(BuildContext context) {
    final unsynced = context.select<BatchStore, int>((store) => store.unsyncedCount);
    const titles = ['Dashboard', 'My crop batches', 'Synchronization', 'Profile'];
    return Scaffold(
      appBar: AppBar(title: Text(titles[_tab])),
      body: IndexedStack(
        index: _tab,
        children: [
          DashboardScreen(onOpenBatches: () => _goTo(1), onOpenSync: () => _goTo(2), onNewBatch: _newBatch),
          BatchesScreen(onNewBatch: _newBatch),
          const SyncScreen(),
          const ProfileScreen(),
        ],
      ),
      floatingActionButton: _tab <= 1
          ? FloatingActionButton.extended(
              onPressed: _newBatch,
              icon: const Icon(Icons.add_a_photo_outlined),
              label: const Text('New batch'),
            )
          : null,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: _goTo,
        destinations: [
          const NavigationDestination(
              icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Dashboard'),
          const NavigationDestination(
              icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Batches'),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: unsynced > 0,
              label: Text('$unsynced'),
              child: const Icon(Icons.sync_outlined),
            ),
            label: 'Sync',
          ),
          const NavigationDestination(
              icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}
