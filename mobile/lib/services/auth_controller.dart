import 'package:flutter/foundation.dart';

import '../data/api_client.dart';
import '../data/token_store.dart';
import '../models/user.dart';

enum AuthState { loading, loggedOut, loggedIn }

/// Holds "who is logged in" for the whole app.
class AuthController extends ChangeNotifier {
  final ApiClient api;
  final TokenStore tokens;

  AuthState state = AuthState.loading;
  AppUser? user;

  /// Shown once on the login screen (for example "Session expired").
  String? notice;

  AuthController(this.api, this.tokens) {
    api.onSessionExpired = _handleSessionExpired;
  }

  /// Called at app start. If a session was saved earlier the agent goes
  /// straight in, with or without network (session persistence).
  Future<void> restoreSession() async {
    final cachedUser = await tokens.readUser();
    final refresh = await tokens.refreshToken;
    if (cachedUser != null && refresh != null) {
      user = cachedUser;
      state = AuthState.loggedIn;
      notifyListeners();
      refreshProfile(); // best effort, in the background
    } else {
      state = AuthState.loggedOut;
      notifyListeners();
    }
  }

  /// Throws [ApiException] with a message suitable for showing to the agent.
  Future<void> login(String username, String password) async {
    final result = await api.login(username.trim(), password);
    user = result.user;
    notice = null;
    state = AuthState.loggedIn;
    notifyListeners();
  }

  /// Re-read the profile so a new approval status shows up. Silent when offline.
  Future<void> refreshProfile() async {
    if (state != AuthState.loggedIn) return;
    try {
      user = await api.fetchProfile();
      notifyListeners();
    } on ApiException {
      // Offline, or the session ended (handled by _handleSessionExpired).
    }
  }

  Future<void> logout() async {
    await tokens.clear();
    user = null;
    state = AuthState.loggedOut;
    notifyListeners();
  }

  void _handleSessionExpired() {
    if (state != AuthState.loggedIn) return;
    notice = 'Your session has expired. Please log in again. Your saved batches are still on this phone.';
    logout();
  }
}
