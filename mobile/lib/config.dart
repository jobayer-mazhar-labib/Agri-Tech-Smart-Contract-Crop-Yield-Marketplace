/// App-wide settings.
///
/// The API address is chosen when the app is built or run:
///
///   flutter run --dart-define=API_BASE_URL=http://192.168.0.105:8000/api/v1
///
/// The default works on the Android emulator, where 10.0.2.2 means
/// "the computer the emulator is running on".
class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000/api/v1',
  );

  /// Must match the backend (docs/API_CONTRACT.md section 4).
  static const int maxPhotosPerBatch = 5;

  static const Duration requestTimeout = Duration(seconds: 20);
  static const Duration uploadTimeout = Duration(seconds: 90);

  /// While the app is open, retry pending uploads this often.
  static const Duration periodicSyncInterval = Duration(seconds: 60);
}
