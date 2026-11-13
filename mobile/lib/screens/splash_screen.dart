import 'package:flutter/material.dart';

/// Shown for a moment at start-up while the saved session is read.
class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: scheme.primary,
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.agriculture, size: 88, color: scheme.onPrimary),
            const SizedBox(height: 16),
            Text('Agri-Tech',
                style: Theme.of(context)
                    .textTheme
                    .headlineMedium
                    ?.copyWith(color: scheme.onPrimary, fontWeight: FontWeight.bold)),
            const SizedBox(height: 4),
            Text('Field agent app', style: TextStyle(color: scheme.onPrimary.withValues(alpha: 0.85))),
            const SizedBox(height: 32),
            CircularProgressIndicator(color: scheme.onPrimary),
          ],
        ),
      ),
    );
  }
}
