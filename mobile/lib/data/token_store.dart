import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../models/user.dart';

/// Keeps the JWT tokens and the last known user profile in encrypted storage
/// (Android Keystore). This is what lets the agent open the app without
/// network: the saved session is still there.
class TokenStore {
  static const _access = 'access_token';
  static const _refresh = 'refresh_token';
  static const _user = 'cached_user';

  final FlutterSecureStorage _storage;

  TokenStore([FlutterSecureStorage? storage])
      : _storage = storage ??
            const FlutterSecureStorage(aOptions: AndroidOptions(encryptedSharedPreferences: true));

  Future<String?> get accessToken => _storage.read(key: _access);
  Future<String?> get refreshToken => _storage.read(key: _refresh);

  Future<void> saveTokens({required String access, String? refresh}) async {
    await _storage.write(key: _access, value: access);
    if (refresh != null) await _storage.write(key: _refresh, value: refresh);
  }

  Future<void> saveUser(AppUser user) => _storage.write(key: _user, value: jsonEncode(user.toJson()));

  Future<AppUser?> readUser() async {
    final text = await _storage.read(key: _user);
    if (text == null) return null;
    try {
      return AppUser.fromJson(jsonDecode(text) as Map<String, dynamic>);
    } catch (_) {
      return null; // damaged cache: behave as logged out
    }
  }

  /// Logout: removes the session. Batches in SQLite are NOT touched.
  Future<void> clear() async {
    await _storage.delete(key: _access);
    await _storage.delete(key: _refresh);
    await _storage.delete(key: _user);
  }
}
