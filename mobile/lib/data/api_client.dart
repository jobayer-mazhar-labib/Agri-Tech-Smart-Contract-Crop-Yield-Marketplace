import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

import '../config.dart';
import '../models/batch.dart';
import '../models/user.dart';
import 'token_store.dart';

/// Every failed API call becomes one of these.
class ApiException implements Exception {
  /// HTTP status, or null when the server could not be reached at all.
  final int? statusCode;

  /// Machine-readable code from the server's error body, e.g. "validation_error".
  final String code;
  final String message;

  const ApiException({this.statusCode, required this.code, required this.message});

  bool get isNetworkError => statusCode == null;

  /// Worth trying again later without the agent doing anything.
  bool get isTemporary =>
      isNetworkError || statusCode == 429 || (statusCode != null && statusCode! >= 500);

  bool get isSessionExpired => code == 'session_expired';

  @override
  String toString() => message;
}

class LoginResult {
  final AppUser user;
  const LoginResult(this.user);
}

/// The only class that talks to the Django API.
/// Endpoints and field names come from docs/API_CONTRACT.md; do not add
/// endpoints here that are not in that document.
class ApiClient {
  final TokenStore tokens;
  final http.Client _http;
  final String baseUrl;

  /// Called when the refresh token is no longer accepted: the agent must log in again.
  void Function()? onSessionExpired;

  Future<bool>? _refreshInFlight;

  ApiClient(this.tokens, {http.Client? httpClient, String? baseUrl})
      : _http = httpClient ?? http.Client(),
        baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  // --- error handling ----------------------------------------------------------

  ApiException _errorFrom(http.Response response) {
    var code = 'http_${response.statusCode}';
    var message = 'The server returned an error (${response.statusCode}).';
    try {
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      final error = (body as Map<String, dynamic>)['error'] as Map<String, dynamic>?;
      if (error != null) {
        code = (error['code'] ?? code).toString();
        message = (error['message'] ?? message).toString();
      }
    } catch (_) {
      // Not our JSON error format (for example an HTML 502 page): keep defaults.
    }
    return ApiException(statusCode: response.statusCode, code: code, message: message);
  }

  /// Runs a request and turns "could not connect" problems into ApiException.
  Future<http.Response> _guard(Future<http.Response> Function() run, Duration timeout) async {
    try {
      return await run().timeout(timeout);
    } on TimeoutException {
      throw const ApiException(code: 'timeout', message: 'The server took too long to answer.');
    } on SocketException {
      throw const ApiException(code: 'network', message: 'No connection to the server.');
    } on http.ClientException {
      throw const ApiException(code: 'network', message: 'No connection to the server.');
    } on HandshakeException {
      throw const ApiException(code: 'network', message: 'Secure connection to the server failed.');
    }
  }

  dynamic _decode(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (response.bodyBytes.isEmpty) return null;
      return jsonDecode(utf8.decode(response.bodyBytes));
    }
    throw _errorFrom(response);
  }

  // --- token handling ----------------------------------------------------------

  /// Ask for a new access token. Several requests failing at once share one refresh.
  Future<bool> _refreshAccessToken() {
    return _refreshInFlight ??= _doRefresh().whenComplete(() => _refreshInFlight = null);
  }

  Future<bool> _doRefresh() async {
    final refresh = await tokens.refreshToken;
    if (refresh == null) return false;
    final response = await _guard(
      () => _http.post(_uri('/auth/refresh/'),
          headers: {'Content-Type': 'application/json'}, body: jsonEncode({'refresh': refresh})),
      AppConfig.requestTimeout,
    );
    if (response.statusCode == 200) {
      final body = jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
      await tokens.saveTokens(access: body['access'] as String, refresh: body['refresh'] as String?);
      return true;
    }
    if (response.statusCode == 401) return false; // refresh token expired or revoked
    throw _errorFrom(response);
  }

  /// Sends an authenticated request. On 401 it refreshes the token ONCE and
  /// repeats the request; if that fails too, the session is over.
  Future<http.Response> _authorized(
    Future<http.Response> Function(Map<String, String> headers) send, {
    Duration timeout = AppConfig.requestTimeout,
  }) async {
    Future<http.Response> attempt() async {
      final access = await tokens.accessToken;
      return _guard(() => send({'Authorization': 'Bearer ${access ?? ''}'}), timeout);
    }

    var response = await attempt();
    if (response.statusCode != 401) return response;

    final refreshed = await _refreshAccessToken();
    if (refreshed) {
      response = await attempt();
      if (response.statusCode != 401) return response;
    }
    onSessionExpired?.call();
    throw const ApiException(
        statusCode: 401, code: 'session_expired', message: 'Your session has expired. Please log in again.');
  }

  // --- auth ----------------------------------------------------------------------

  Future<LoginResult> login(String username, String password) async {
    final response = await _guard(
      () => _http.post(_uri('/auth/login/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'username': username, 'password': password})),
      AppConfig.requestTimeout,
    );
    if (response.statusCode == 401) {
      throw const ApiException(statusCode: 401, code: 'invalid_login', message: 'Wrong username or password.');
    }
    final body = _decode(response) as Map<String, dynamic>;
    final user = AppUser.fromJson(body['user'] as Map<String, dynamic>);
    if (!user.isAgent) {
      // Buyers and administrators use the web portal. Do not keep their tokens.
      throw const ApiException(
          statusCode: 403, code: 'not_an_agent', message: 'This app is for field agents. Please use the web portal.');
    }
    await tokens.saveTokens(access: body['access'] as String, refresh: body['refresh'] as String);
    await tokens.saveUser(user);
    return LoginResult(user);
  }

  Future<AppUser> fetchProfile() async {
    final response = await _authorized((headers) => _http.get(_uri('/auth/me/'), headers: headers));
    final user = AppUser.fromJson(_decode(response) as Map<String, dynamic>);
    await tokens.saveUser(user);
    return user;
  }

  // --- batches ---------------------------------------------------------------------

  /// POST /batches/ . Safe to repeat: the server answers 200 with the existing
  /// batch when it already has this client_uuid.
  Future<ServerBatchState> createBatch(LocalBatch batch) async {
    final response = await _authorized((headers) => _http.post(_uri('/batches/'),
        headers: {...headers, 'Content-Type': 'application/json'}, body: jsonEncode(batch.toApiJson())));
    return ServerBatchState.fromJson(_decode(response) as Map<String, dynamic>);
  }

  /// POST /batches/{id}/photos/ (multipart). Also safe to repeat.
  Future<ServerBatchState> uploadPhoto(String serverBatchId, LocalPhoto photo) async {
    final path = photo.localPath;
    if (path == null || !File(path).existsSync()) {
      throw const ApiException(
          statusCode: 400, code: 'photo_file_missing', message: 'A photo file is missing from this phone.');
    }
    final response = await _authorized(
      (headers) async {
        // A MultipartRequest can only be sent once, so build a new one per attempt.
        final request = http.MultipartRequest('POST', _uri('/batches/$serverBatchId/photos/'))
          ..headers.addAll(headers)
          ..fields['client_uuid'] = photo.clientUuid
          ..fields['captured_at'] = photo.capturedAt.toUtc().toIso8601String()
          ..files.add(await http.MultipartFile.fromPath('image', path,
              contentType: MediaType('image', 'jpeg'), filename: '${photo.clientUuid}.jpg'));
        return http.Response.fromStream(await _http.send(request));
      },
      timeout: AppConfig.uploadTimeout,
    );
    return ServerBatchState.fromJson(_decode(response) as Map<String, dynamic>);
  }

  /// GET /batches/?updated_since=... following every page.
  Future<List<ServerBatchState>> fetchBatches({String? updatedSince}) async {
    final results = <ServerBatchState>[];
    Uri? next = _uri('/batches/', {
      'page_size': '100',
      'ordering': 'updated_at',
      if (updatedSince != null) 'updated_since': updatedSince,
    });
    var pages = 0;
    while (next != null && pages < 50) {
      final url = next;
      final response = await _authorized((headers) => _http.get(url, headers: headers));
      final body = _decode(response) as Map<String, dynamic>;
      for (final item in body['results'] as List<dynamic>) {
        results.add(ServerBatchState.fromJson(item as Map<String, dynamic>));
      }
      final nextText = body['next'] as String?;
      next = nextText == null ? null : Uri.parse(nextText);
      pages++;
    }
    return results;
  }

  /// POST /batches/{id}/grade/ : ask the server to retry AI grading.
  Future<ServerBatchState> retryGrading(String serverBatchId) async {
    final response =
        await _authorized((headers) => _http.post(_uri('/batches/$serverBatchId/grade/'), headers: headers));
    return ServerBatchState.fromJson(_decode(response) as Map<String, dynamic>);
  }
}
