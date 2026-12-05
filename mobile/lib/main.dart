import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'data/api_client.dart';
import 'data/local_db.dart';
import 'data/token_store.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/splash_screen.dart';
import 'services/auth_controller.dart';
import 'services/batch_store.dart';
import 'services/location_service.dart';
import 'services/photo_storage.dart';
import 'services/sync_service.dart';
import 'theme.dart';

/// Lets code outside the widget tree close open screens (used at logout).
final navigatorKey = GlobalKey<NavigatorState>();

void main() {
  WidgetsFlutterBinding.ensureInitialized();

  // Build the app's long-lived objects once and hand them to the widget tree.
  final tokens = TokenStore();
  final api = ApiClient(tokens);
  final db = LocalDb();
  final photoStorage = PhotoStorage();
  final auth = AuthController(api, tokens);
  final store = BatchStore(db, photoStorage);
  final sync = SyncService(api, db, store);

  // When the agent logs in or out, open or close their local data and the sync.
  int? activeUserId;
  auth.addListener(() {
    final userId = auth.state == AuthState.loggedIn ? auth.user?.id : null;
    if (userId == activeUserId) return;
    activeUserId = userId;
    if (userId != null) {
      store.open(userId).then((_) => sync.start(userId));
    } else {
      // Logged out (or session expired): close detail screens, stop syncing.
      navigatorKey.currentState?.popUntil((route) => route.isFirst);
      sync.stop();
      store.close();
    }
  });

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider.value(value: auth),
        ChangeNotifierProvider.value(value: store),
        ChangeNotifierProvider.value(value: sync),
        Provider.value(value: photoStorage),
        Provider(create: (_) => LocationService()),
      ],
      child: const AgriTechApp(),
    ),
  );

  auth.restoreSession();
}

class AgriTechApp extends StatefulWidget {
  const AgriTechApp({super.key});

  @override
  State<AgriTechApp> createState() => _AgriTechAppState();
}

class _AgriTechAppState extends State<AgriTechApp> with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Coming back to the app is a good moment to try a sync.
    if (state == AppLifecycleState.resumed) {
      context.read<SyncService>().syncNow();
      context.read<AuthController>().refreshProfile();
    }
  }

  @override
  Widget build(BuildContext context) {
    final authState = context.select<AuthController, AuthState>((auth) => auth.state);
    return MaterialApp(
      title: 'Agri-Tech Field Agent',
      navigatorKey: navigatorKey,
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      // The key gives each state (splash, login, home) a fresh widget subtree.
      home: KeyedSubtree(
        key: ValueKey(authState),
        child: switch (authState) {
          AuthState.loading => const SplashScreen(),
          AuthState.loggedOut => const LoginScreen(),
          AuthState.loggedIn => const HomeShell(),
        },
      ),
    );
  }
}
