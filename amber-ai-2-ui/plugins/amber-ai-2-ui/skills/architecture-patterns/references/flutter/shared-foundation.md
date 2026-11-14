# Shared foundation (Flutter, all architectures)

> Templates written without a build; verified on first project build (v2.0.0).
> APIs were checked against the local Flutter 3.47.5 SDK and the pub-cache sources of
> `http`, `flutter_secure_storage`, `shared_preferences`, `flutter_svg`, `provider` and
> `flutter_riverpod 2.6.1`. Fix anything the first `flutter analyze` reports here, in this file,
> so the next project starts clean.

These files are the same for every architecture. Read `PLATFORM.md` first (toolchain, packages,
commands), then this file, then the one architecture file. Each block starts with its path.
Replace `shop_app` in imports with the `name:` from `pubspec.yaml`, and every sample value with
the measured value from `Design_System.md`.

Conventions:
- Dart 3 (records, `sealed`, `final class`), null safety, no `!` and no `late` outside tests,
  no `dynamic` calls on JSON (cast once with `asJsonMap`).
- Hand-written `fromJson`/`toJson` (no build_runner).
- Test ids: `Key('<screen>.<element>')` on the widget the test drives, plus
  `Semantics(identifier: '<screen>.<element>')` (through `TestId`) for Appium/Maestro/XCUITest.
- Debug options (dart-defines, see `PLATFORM.md`): `USE_MOCK_API`, `API_BASE_URL`,
  `MOCK_SCENARIO`, `UI_TESTING`, `START_ROUTE`.

```
lib/
├── main.dart                      composition root (per architecture file)
├── app/                           app_shell.dart, routes.dart, router.dart (+ DI file per architecture)
├── core/config/                   launch_options.dart
├── core/network/                  endpoint, api_exception, api_client, http_api_client, mock_api_client, app_environment
├── core/storage/                  token_store.dart
├── core/utils/                    validators.dart
└── design_system/
    ├── tokens/                    app_colors, app_gradients, app_text_styles, app_dimensions, app_theme
    ├── theme_controller.dart
    └── components/                test_id, primary_button, app_text_field, app_toast, app_bottom_sheet, app_svg_icon
assets/mockdata/  assets/icons/  assets/images/  fonts/
```

## Configuration

```dart
// File: lib/core/config/launch_options.dart
import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';

/// Debug and test switches. Compile-time `--dart-define`s win. In debug builds (and builds made
/// with UI_TESTING=true) the same keys are also read from the process environment, so one build
/// can open different screens: iOS simulator `SIMCTL_CHILD_START_ROUTE=/home xcrun simctl launch …`.
/// Release builds ignore the environment entirely.
abstract final class LaunchOptions {
  static const bool _useMockApiDefine = bool.fromEnvironment('USE_MOCK_API');
  static const bool _uiTestingDefine = bool.fromEnvironment('UI_TESTING');
  static const String _apiBaseUrlDefine = String.fromEnvironment('API_BASE_URL');
  static const String _mockScenarioDefine = String.fromEnvironment('MOCK_SCENARIO');
  static const String _startRouteDefine = String.fromEnvironment('START_ROUTE');

  static bool get isUiTesting => _uiTestingDefine || _runtime('UI_TESTING') == 'true';

  static bool get useMockApi => _useMockApiDefine || _runtime('USE_MOCK_API') == 'true';

  static String? get apiBaseUrl => _nonEmpty(_apiBaseUrlDefine) ?? _nonEmpty(_runtime('API_BASE_URL'));

  /// `MOCK_SCENARIO=auth_login=invalid_credentials,accounts=empty`
  static Map<String, String> get mockScenarios =>
      parseScenarios(_nonEmpty(_mockScenarioDefine) ?? _runtime('MOCK_SCENARIO') ?? '');

  /// Debug/visual-QA entry point, e.g. `START_ROUTE=/home`. Null in release builds.
  static String? get startRoute {
    if (!allowsDebugEntry) return null;
    final value = _nonEmpty(_startRouteDefine) ?? _nonEmpty(_runtime('START_ROUTE'));
    if (value == null) return null;
    return value.startsWith('/') ? value : '/$value';
  }

  /// Screens may be opened directly (with sample data) only in debug or UI-testing builds.
  static bool get allowsDebugEntry => kDebugMode || isUiTesting;

  static Map<String, String> parseScenarios(String raw) {
    final result = <String, String>{};
    for (final pair in raw.split(',')) {
      final parts = pair.split('=');
      if (parts.length == 2 && parts[0].trim().isNotEmpty && parts[1].trim().isNotEmpty) {
        result[parts[0].trim()] = parts[1].trim();
      }
    }
    return result;
  }

  static String? _runtime(String key) {
    if (!(kDebugMode || _uiTestingDefine)) return null;
    try {
      return Platform.environment[key];
    } catch (_) {
      return null; // platforms without a process environment
    }
  }

  static String? _nonEmpty(String? value) => (value == null || value.isEmpty) ? null : value;
}
```

## Networking

`package:http` (see `PLATFORM.md` for why not dio). One `Endpoint<T>` per API call; it carries
its own decoder, so there is no reflection and no code generation.

```dart
// File: lib/core/network/endpoint.dart
import 'api_exception.dart';

enum HttpMethod {
  get('GET'),
  post('POST'),
  put('PUT'),
  patch('PATCH'),
  delete('DELETE');

  const HttpMethod(this.value);
  final String value;
}

typedef ResponseDecoder<T> = T Function(Object? json);

/// One API call. `mockFile` names `assets/mockdata/<mockFile>.json`, which MockApiClient serves.
class Endpoint<T> {
  const Endpoint({
    required this.path,
    required this.mockFile,
    required this.decode,
    this.method = HttpMethod.get,
    this.query = const {},
    this.headers = const {},
    this.body,
    this.requiresAuth = true,
  });

  final String path;
  final HttpMethod method;
  final Map<String, String> query;
  final Map<String, String> headers;

  /// A `Map` or an object with `toJson()`; encoded with `jsonEncode`.
  final Object? body;
  final bool requiresAuth;
  final String mockFile;
  final ResponseDecoder<T> decode;
}

/// Decoder for 204 / ignored bodies: `Endpoint<void>(…, decode: ignoreBody)`.
void ignoreBody(Object? _) {}

/// Casts a decoded JSON value to an object, or throws a FormatException (reported as decoding).
Map<String, dynamic> asJsonMap(Object? json) {
  if (json is Map<String, dynamic>) return json;
  throw FormatException('Expected a JSON object, got ${json.runtimeType}');
}

/// Shared by the live and mock clients so both treat envelopes and decode errors the same way.
/// `envelopeKey` is set when the API wraps every success body, e.g. `{ "data": { … } }`.
T decodeResponse<T>(Endpoint<T> endpoint, Object? json, String? envelopeKey) {
  var payload = json;
  if (envelopeKey != null && payload is Map<String, dynamic> && payload.containsKey(envelopeKey)) {
    payload = payload[envelopeKey];
  }
  try {
    return endpoint.decode(payload);
  } catch (error) {
    // fromJson casts throw TypeError (an Error, not an Exception), so catch everything here.
    throw ApiException.decoding('${endpoint.mockFile}: $error');
  }
}
```

```dart
// File: lib/core/network/api_exception.dart
enum ApiErrorKind { invalidUrl, unauthorized, http, decoding, transport, mockNotFound }

/// The only error type the network layer throws. `message` is user-facing copy.
class ApiException implements Exception {
  const ApiException(this.kind, {this.statusCode, this.serverMessage, this.code, this.detail});

  const ApiException.unauthorized() : this(ApiErrorKind.unauthorized, statusCode: 401);
  const ApiException.http(int status, {String? message, String? code})
      : this(ApiErrorKind.http, statusCode: status, serverMessage: message, code: code);
  const ApiException.decoding(String detail) : this(ApiErrorKind.decoding, detail: detail);
  const ApiException.transport(String detail) : this(ApiErrorKind.transport, detail: detail);
  const ApiException.mockNotFound(String name) : this(ApiErrorKind.mockNotFound, detail: name);

  final ApiErrorKind kind;
  final int? statusCode;
  final String? serverMessage;
  final String? code;
  final String? detail;

  /// Use the design's own error copy wherever the HTML shows one.
  String get message => switch (kind) {
        ApiErrorKind.invalidUrl => 'Invalid request.',
        ApiErrorKind.unauthorized => 'Your session has expired. Please sign in again.',
        ApiErrorKind.http => serverMessage ?? 'Something went wrong. Please try again.',
        ApiErrorKind.decoding => 'We received an unexpected response.',
        ApiErrorKind.transport => 'Check your internet connection and try again.',
        ApiErrorKind.mockNotFound => 'Mock data $detail.json not found.',
      };

  /// Server error body: `{ "code", "message" }` or `{ "error": { "code", "message" } }`
  /// (match the error model in the API report / proposed spec).
  static ({String? code, String? message}) parseErrorBody(Object? json) {
    if (json is! Map<String, dynamic>) return (code: null, message: null);
    final inner = json['error'];
    final source = inner is Map<String, dynamic> ? inner : json;
    final code = source['code'];
    final message = source['message'];
    return (code: code is String ? code : null, message: message is String ? message : null);
  }

  @override
  bool operator ==(Object other) =>
      other is ApiException &&
      other.kind == kind &&
      other.statusCode == statusCode &&
      other.serverMessage == serverMessage &&
      other.code == code;

  @override
  int get hashCode => Object.hash(kind, statusCode, serverMessage, code);

  @override
  String toString() => 'ApiException($kind, status: $statusCode, code: $code, message: $message, detail: $detail)';
}
```

```dart
// File: lib/core/network/api_client.dart
import 'endpoint.dart';

abstract interface class ApiClient {
  Future<T> send<T>(Endpoint<T> endpoint);
}
```

```dart
// File: lib/core/network/http_api_client.dart
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../storage/token_store.dart';
import 'api_client.dart';
import 'api_exception.dart';
import 'endpoint.dart';

class HttpApiClient implements ApiClient {
  HttpApiClient({
    required Uri baseUrl,
    required TokenStore tokenStore,
    http.Client? httpClient,
    this.envelopeKey,
    this.timeout = const Duration(seconds: 30),
  })  : _baseUrl = baseUrl,
        _tokenStore = tokenStore,
        _http = httpClient ?? http.Client();

  final Uri _baseUrl;
  final TokenStore _tokenStore;
  final http.Client _http;
  final String? envelopeKey;
  final Duration timeout;

  @override
  Future<T> send<T>(Endpoint<T> endpoint) async {
    final request = http.Request(endpoint.method.value, resolve(endpoint));
    request.headers['Accept'] = 'application/json';
    request.headers.addAll(endpoint.headers);
    if (endpoint.requiresAuth) {
      final token = await _tokenStore.readAccessToken();
      if (token != null) request.headers['Authorization'] = 'Bearer $token';
    }
    final body = endpoint.body;
    if (body != null) {
      request.headers['Content-Type'] = 'application/json; charset=utf-8';
      request.body = jsonEncode(body);
    }

    final response = await _execute(request);
    final status = response.statusCode;
    final isSuccess = status >= 200 && status < 300;
    final json = _decodeJson(response.bodyBytes, isSuccess: isSuccess, endpoint: endpoint);

    if (status == 401 && endpoint.requiresAuth) {
      throw const ApiException.unauthorized(); // expired session; a failed login (public endpoint) falls through
    }
    if (!isSuccess) {
      final error = ApiException.parseErrorBody(json);
      throw ApiException.http(status, message: error.message, code: error.code);
    }
    return decodeResponse(endpoint, json, envelopeKey);
  }

  /// `baseUrl` may or may not end with `/`; endpoint paths may or may not start with `/`.
  /// (`Uri.resolve` alone would drop a base path such as `/v1`.)
  Uri resolve(Endpoint<Object?> endpoint) {
    final base = _baseUrl.path.endsWith('/') ? _baseUrl : _baseUrl.replace(path: '${_baseUrl.path}/');
    final path = endpoint.path.startsWith('/') ? endpoint.path.substring(1) : endpoint.path;
    final uri = base.resolve(path);
    if (endpoint.query.isEmpty) return uri;
    return uri.replace(queryParameters: {...uri.queryParameters, ...endpoint.query});
  }

  Future<http.Response> _execute(http.Request request) async {
    try {
      final streamed = await _http.send(request).timeout(timeout);
      return await http.Response.fromStream(streamed).timeout(timeout);
    } on TimeoutException {
      throw const ApiException.transport('Request timed out');
    } on Exception catch (error) {
      throw ApiException.transport(error.toString()); // ClientException, SocketException, HandshakeException
    }
  }

  /// Always UTF-8: `Response.body` falls back to latin1 when the server omits the charset.
  Object? _decodeJson(List<int> bytes, {required bool isSuccess, required Endpoint<Object?> endpoint}) {
    if (bytes.isEmpty) return null;
    try {
      return jsonDecode(utf8.decode(bytes));
    } on FormatException catch (error) {
      if (isSuccess) throw ApiException.decoding('${endpoint.mockFile}: $error');
      return null; // non-JSON error page (proxy, HTML 502): report the status only
    }
  }
}
```

```dart
// File: lib/core/network/mock_api_client.dart
import 'dart:convert';

import 'package:flutter/services.dart';

import '../config/launch_options.dart';
import 'api_client.dart';
import 'api_exception.dart';
import 'endpoint.dart';

/// Serves `assets/mockdata/<mockFile>.json` with a small delay so loading states are visible.
/// A scenario (`MOCK_SCENARIO=auth_login=invalid_credentials`, or `scenarios:` in tests) loads
/// `<mockFile>__<scenario>.json` instead. A file containing `"__httpStatus": 401` (or any non-2xx)
/// simulates that error, with its `code` and `message`.
class MockApiClient implements ApiClient {
  MockApiClient({
    AssetBundle? bundle,
    this.latency = const Duration(milliseconds: 400),
    Map<String, String>? scenarios,
    this.envelopeKey,
  })  : _bundle = bundle ?? rootBundle,
        _scenarios = scenarios ?? LaunchOptions.mockScenarios;

  static const String assetDirectory = 'assets/mockdata';

  final AssetBundle _bundle;
  final Map<String, String> _scenarios;
  final Duration latency;

  /// Same value as the live client: mock files mirror the live JSON, envelope included.
  final String? envelopeKey;

  @override
  Future<T> send<T>(Endpoint<T> endpoint) async {
    if (latency > Duration.zero) await Future<void>.delayed(latency);
    final scenario = _scenarios[endpoint.mockFile];
    final name = scenario == null ? endpoint.mockFile : '${endpoint.mockFile}__$scenario';
    final json = _parse(await _load(name), name);
    if (json is Map<String, dynamic>) {
      final status = json['__httpStatus'];
      if (status is int && (status < 200 || status >= 300)) {
        if (status == 401 && endpoint.requiresAuth) throw const ApiException.unauthorized();
        final error = ApiException.parseErrorBody(json);
        throw ApiException.http(status, message: error.message, code: error.code);
      }
    }
    return decodeResponse(endpoint, json, envelopeKey);
  }

  Object? _parse(String raw, String name) {
    try {
      return jsonDecode(raw);
    } on FormatException catch (error) {
      throw ApiException.decoding('$name.json: $error');
    }
  }

  Future<String> _load(String name) async {
    try {
      return await _bundle.loadString('$assetDirectory/$name.json');
    } catch (_) {
      throw ApiException.mockNotFound(name); // missing file or not listed under flutter/assets
    }
  }
}
```

```dart
// File: lib/core/network/app_environment.dart
import '../config/launch_options.dart';
import '../storage/token_store.dart';
import 'api_client.dart';
import 'http_api_client.dart';
import 'mock_api_client.dart';

/// The only place that decides mock vs live. Feature code never checks which one is active.
sealed class AppEnvironment {
  const AppEnvironment();

  /// Dart-defines win (`USE_MOCK_API=true`, `API_BASE_URL=<url>`); otherwise [defaultEnvironment].
  static AppEnvironment get current {
    if (LaunchOptions.useMockApi) return const MockEnvironment();
    final url = LaunchOptions.apiBaseUrl;
    final parsed = url == null ? null : Uri.tryParse(url);
    if (parsed != null && parsed.hasScheme) return LiveEnvironment(parsed);
    return defaultEnvironment;
  }

  /// Phase 3 sets this: MockEnvironment when no API docs were provided, otherwise
  /// `LiveEnvironment(Uri.parse('<base url from the docs>'))`.
  /// (A LiveEnvironment is not const: change `static const` to `static final` when switching.)
  static const AppEnvironment defaultEnvironment = MockEnvironment();

  ApiClient makeClient(TokenStore tokenStore);
}

final class MockEnvironment extends AppEnvironment {
  const MockEnvironment();

  @override
  ApiClient makeClient(TokenStore tokenStore) => MockApiClient();
}

final class LiveEnvironment extends AppEnvironment {
  const LiveEnvironment(this.baseUrl);

  final Uri baseUrl;

  @override
  ApiClient makeClient(TokenStore tokenStore) => HttpApiClient(baseUrl: baseUrl, tokenStore: tokenStore);
}
```

## Storage and utilities

```dart
// File: lib/core/storage/token_store.dart
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

abstract interface class TokenStore {
  Future<String?> readAccessToken();

  /// `null` deletes the token (logout).
  Future<void> writeAccessToken(String? token);
}

/// Tests and UI_TESTING builds.
class InMemoryTokenStore implements TokenStore {
  InMemoryTokenStore([this._token]);

  String? _token;

  @override
  Future<String?> readAccessToken() async => _token;

  @override
  Future<void> writeAccessToken(String? token) async => _token = token;
}

/// Production: Keychain on iOS, encrypted storage on Android. Never shared_preferences.
class SecureTokenStore implements TokenStore {
  SecureTokenStore({FlutterSecureStorage storage = const FlutterSecureStorage()}) : _storage = storage;

  static const String _key = 'accessToken';
  final FlutterSecureStorage _storage;

  @override
  Future<String?> readAccessToken() => _storage.read(key: _key);

  @override
  Future<void> writeAccessToken(String? token) =>
      token == null ? _storage.delete(key: _key) : _storage.write(key: _key, value: token);
}
```

```dart
// File: lib/core/utils/validators.dart
/// Messages are copied verbatim from the HTML validation states (Screen_Specifications.md).
abstract final class Validators {
  static final RegExp _email = RegExp(r'^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$', caseSensitive: false);

  static String? email(String value) {
    final trimmed = value.trim();
    if (trimmed.isEmpty) return 'Please enter your email';
    return _email.hasMatch(trimmed) ? null : 'Please enter a valid email';
  }

  static String? password(String value) =>
      value.length < 8 ? 'Password must be at least 8 characters' : null;
}
```

## Design system

### Tokens

```dart
// File: lib/design_system/tokens/app_colors.dart
import 'package:flutter/material.dart';

/// Values from Documentation/Design_System.md (measured in the browser). Never approximate.
/// `dark` only when the design defines dark colours; otherwise keep it equal to `light` and
/// set ThemeController.defaultMode to ThemeMode.light.
@immutable
class AppColors extends ThemeExtension<AppColors> {
  const AppColors({
    required this.primary,
    required this.onPrimary,
    required this.background,
    required this.surface,
    required this.textPrimary,
    required this.textSecondary,
    required this.border,
    required this.error,
  });

  static const AppColors light = AppColors(
    primary: Color(0xFF1A73E8),
    onPrimary: Color(0xFFFFFFFF),
    background: Color(0xFFF7F8FA),
    surface: Color(0xFFFFFFFF),
    textPrimary: Color(0xFF1F2937),
    textSecondary: Color(0xFF6B7280),
    border: Color(0xFFE5E7EB),
    error: Color(0xFFD93025),
  );

  static const AppColors dark = AppColors(
    primary: Color(0xFF8AB4F8),
    onPrimary: Color(0xFF0B1220),
    background: Color(0xFF0F1115),
    surface: Color(0xFF1A1D23),
    textPrimary: Color(0xFFF3F4F6),
    textSecondary: Color(0xFF9CA3AF),
    border: Color(0xFF2D3139),
    error: Color(0xFFF28B82),
  );

  final Color primary;
  final Color onPrimary;
  final Color background;
  final Color surface;
  final Color textPrimary;
  final Color textSecondary;
  final Color border;
  final Color error;

  @override
  AppColors copyWith({
    Color? primary,
    Color? onPrimary,
    Color? background,
    Color? surface,
    Color? textPrimary,
    Color? textSecondary,
    Color? border,
    Color? error,
  }) {
    return AppColors(
      primary: primary ?? this.primary,
      onPrimary: onPrimary ?? this.onPrimary,
      background: background ?? this.background,
      surface: surface ?? this.surface,
      textPrimary: textPrimary ?? this.textPrimary,
      textSecondary: textSecondary ?? this.textSecondary,
      border: border ?? this.border,
      error: error ?? this.error,
    );
  }

  @override
  AppColors lerp(ThemeExtension<AppColors>? other, double t) {
    if (other is! AppColors) return this;
    Color mix(Color a, Color b) => Color.lerp(a, b, t) ?? a;
    return AppColors(
      primary: mix(primary, other.primary),
      onPrimary: mix(onPrimary, other.onPrimary),
      background: mix(background, other.background),
      surface: mix(surface, other.surface),
      textPrimary: mix(textPrimary, other.textPrimary),
      textSecondary: mix(textSecondary, other.textSecondary),
      border: mix(border, other.border),
      error: mix(error, other.error),
    );
  }
}

extension AppColorsContext on BuildContext {
  AppColors get appColors => Theme.of(this).extension<AppColors>() ?? AppColors.light;
}
```

```dart
// File: lib/design_system/tokens/app_gradients.dart
import 'dart:math' as math;

import 'package:flutter/material.dart';

/// CSS `linear-gradient(<angle>deg, …)`: 0deg points up, 90deg right, 180deg down.
/// CSS stretches the gradient line so the first/last stops touch the corners; pass the box's
/// `aspectRatio` (width / height) to reproduce that exactly.
LinearGradient cssLinearGradient(
  double degrees,
  List<Color> colors, {
  List<double>? stops,
  double aspectRatio = 1,
}) {
  final radians = degrees * math.pi / 180;
  final s = math.sin(radians);
  final c = math.cos(radians);
  final endX = (s.abs() + c.abs() / aspectRatio) * s;
  final endY = -(s.abs() * aspectRatio + c.abs()) * c;
  return LinearGradient(
    begin: Alignment(-endX, -endY),
    end: Alignment(endX, endY),
    colors: colors,
    stops: stops,
  );
}

abstract final class AppGradients {
  /// CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%) on a 345×180 card.
  static final LinearGradient balanceCard = cssLinearGradient(
    135,
    const [Color(0xFF1A73E8), Color(0xFF6C5CE7)],
    stops: const [0, 1],
    aspectRatio: 345 / 180,
  );
}
```

```dart
// File: lib/design_system/tokens/app_text_styles.dart
import 'package:flutter/material.dart';

/// Family names must equal `family:` in pubspec.yaml (not the PostScript name).
abstract final class AppFonts {
  static const String primary = 'Inter';
}

/// One CSS text style each: font-size → fontSize, line-height → height (= lineHeight / fontSize),
/// letter-spacing (px) → letterSpacing, font-weight → FontWeight. Colour is applied at use site
/// from context.appColors. `leadingDistribution: even` puts half the leading above and half
/// below each line, like CSS (Flutter's default is proportional to ascent/descent).
abstract final class AppTextStyles {
  static const TextStyle title1 = TextStyle(
    fontFamily: AppFonts.primary,
    fontSize: 28,
    height: 34 / 28,
    fontWeight: FontWeight.w600,
    letterSpacing: -0.2,
    leadingDistribution: TextLeadingDistribution.even,
  );

  static const TextStyle body = TextStyle(
    fontFamily: AppFonts.primary,
    fontSize: 16,
    height: 24 / 16,
    fontWeight: FontWeight.w400,
    leadingDistribution: TextLeadingDistribution.even,
  );

  static const TextStyle caption = TextStyle(
    fontFamily: AppFonts.primary,
    fontSize: 13,
    height: 18 / 13,
    fontWeight: FontWeight.w400,
    leadingDistribution: TextLeadingDistribution.even,
  );

  static const TextStyle button = TextStyle(
    fontFamily: AppFonts.primary,
    fontSize: 16,
    height: 20 / 16,
    fontWeight: FontWeight.w600,
    leadingDistribution: TextLeadingDistribution.even,
  );
}
```

```dart
// File: lib/design_system/tokens/app_dimensions.dart
abstract final class AppSpacing {
  static const double xs = 4;
  static const double s = 8;
  static const double m = 16;
  static const double l = 24;
}

abstract final class AppRadius {
  static const double button = 8;
  static const double card = 12;
  static const double sheet = 20;
}
```

```dart
// File: lib/design_system/tokens/app_theme.dart
import 'package:flutter/material.dart';

import 'app_colors.dart';
import 'app_dimensions.dart';
import 'app_text_styles.dart';

abstract final class AppTheme {
  static ThemeData light() => _build(AppColors.light, Brightness.light);
  static ThemeData dark() => _build(AppColors.dark, Brightness.dark);

  static ThemeData _build(AppColors colors, Brightness brightness) {
    final scheme = ColorScheme.fromSeed(seedColor: colors.primary, brightness: brightness).copyWith(
      primary: colors.primary,
      onPrimary: colors.onPrimary,
      surface: colors.surface,
      onSurface: colors.textPrimary,
      error: colors.error,
      outline: colors.border,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: colors.background,
      fontFamily: AppFonts.primary,
      extensions: <ThemeExtension<dynamic>>[colors],
      // The HTML has no ink ripple; keep taps visually quiet unless the design shows feedback.
      splashFactory: NoSplash.splashFactory,
      textTheme: TextTheme(
        bodyMedium: AppTextStyles.body.copyWith(color: colors.textPrimary),
        bodySmall: AppTextStyles.caption.copyWith(color: colors.textSecondary),
        titleLarge: AppTextStyles.title1.copyWith(color: colors.textPrimary),
        labelLarge: AppTextStyles.button,
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: colors.background,
        foregroundColor: colors.textPrimary,
        elevation: 0,
        scrolledUnderElevation: 0,
        surfaceTintColor: Colors.transparent,
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: colors.surface,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.sheet)),
        ),
      ),
      snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
    );
  }
}
```

```dart
// File: lib/design_system/theme_controller.dart
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// In-app light/dark/system override, persisted across launches.
class ThemeController extends ValueNotifier<ThemeMode> {
  ThemeController._(this._prefs, ThemeMode mode) : super(mode);

  /// Tests and UI_TESTING builds: nothing is persisted.
  ThemeController.inMemory([ThemeMode mode = defaultMode]) : this._(null, mode);

  /// ThemeMode.light when the design has no dark mode; ThemeMode.system when it has one.
  static const ThemeMode defaultMode = ThemeMode.light;
  static const String _key = 'themeMode';

  final SharedPreferences? _prefs;

  static Future<ThemeController> load() async {
    final prefs = await SharedPreferences.getInstance();
    final stored = prefs.getString(_key);
    final mode = ThemeMode.values.asNameMap()[stored] ?? defaultMode;
    return ThemeController._(prefs, mode);
  }

  Future<void> setMode(ThemeMode mode) async {
    value = mode;
    await _prefs?.setString(_key, mode.name);
  }
}
```

### Components

```dart
// File: lib/design_system/components/test_id.dart
import 'package:flutter/widgets.dart';

/// Exposes `<screen>.<element>` to native UI-automation tools (Android `resource-id`,
/// iOS `accessibilityIdentifier`). `container: true` gives the id its own semantics node, so it
/// is not merged into a parent. Flutter tests use the `Key` on the inner widget instead.
class TestId extends StatelessWidget {
  const TestId(this.id, {super.key, required this.child});

  final String id;
  final Widget child;

  @override
  Widget build(BuildContext context) => Semantics(identifier: id, container: true, child: child);
}
```

```dart
// File: lib/design_system/components/primary_button.dart
import 'package:flutter/material.dart';

import '../tokens/app_colors.dart';
import '../tokens/app_dimensions.dart';
import '../tokens/app_text_styles.dart';
import 'test_id.dart';

class PrimaryButton extends StatelessWidget {
  const PrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    required this.testId,
    this.isLoading = false,
  });

  final String label;

  /// null = disabled (40% opacity, as measured in the HTML).
  final VoidCallback? onPressed;
  final bool isLoading;
  final String testId;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final enabled = onPressed != null && !isLoading;
    return TestId(
      testId,
      child: SizedBox(
        width: double.infinity,
        height: 48,
        child: FilledButton(
          key: Key(testId),
          onPressed: enabled ? onPressed : null,
          style: FilledButton.styleFrom(
            backgroundColor: colors.primary,
            foregroundColor: colors.onPrimary,
            disabledBackgroundColor: colors.primary.withValues(alpha: isLoading ? 1 : 0.4),
            disabledForegroundColor: colors.onPrimary,
            textStyle: AppTextStyles.button,
            elevation: 0,
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.m),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.button)),
          ),
          child: isLoading
              ? Semantics(
                  label: label,
                  child: SizedBox.square(
                    dimension: 20,
                    child: CircularProgressIndicator(strokeWidth: 2, color: colors.onPrimary),
                  ),
                )
              : Text(label),
        ),
      ),
    );
  }
}
```

```dart
// File: lib/design_system/components/app_text_field.dart
import 'package:flutter/material.dart';

import '../tokens/app_colors.dart';
import '../tokens/app_dimensions.dart';
import '../tokens/app_text_styles.dart';
import 'test_id.dart';

/// 48 pt field (24 line height + 2 × 12 padding) with a measured border, error text below
/// (`<testId>.error`) and an optional reveal button (`<testId>.reveal`).
class AppTextField extends StatefulWidget {
  const AppTextField({
    super.key,
    required this.label,
    required this.testId,
    this.controller,
    this.onChanged,
    this.onSubmitted,
    this.errorText,
    this.isSecure = false,
    this.keyboardType,
    this.textInputAction,
    this.autofillHints,
  });

  final String label;
  final String testId;
  final TextEditingController? controller;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final String? errorText;
  final bool isSecure;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final Iterable<String>? autofillHints;

  @override
  State<AppTextField> createState() => _AppTextFieldState();
}

class _AppTextFieldState extends State<AppTextField> {
  bool _revealed = false;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final error = widget.errorText;
    OutlineInputBorder border(Color color) => OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.button),
          borderSide: BorderSide(color: color),
        );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        TestId(
          widget.testId,
          child: TextField(
            key: Key(widget.testId),
            controller: widget.controller,
            onChanged: widget.onChanged,
            onSubmitted: widget.onSubmitted,
            obscureText: widget.isSecure && !_revealed,
            enableSuggestions: !widget.isSecure,
            autocorrect: false,
            keyboardType: widget.keyboardType,
            textInputAction: widget.textInputAction,
            autofillHints: widget.autofillHints,
            style: AppTextStyles.body.copyWith(color: colors.textPrimary),
            cursorColor: colors.primary,
            decoration: InputDecoration(
              hintText: widget.label,
              hintStyle: AppTextStyles.body.copyWith(color: colors.textSecondary),
              filled: true,
              fillColor: colors.surface,
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: AppSpacing.m, vertical: 12),
              enabledBorder: border(error == null ? colors.border : colors.error),
              focusedBorder: border(error == null ? colors.primary : colors.error),
              suffixIcon: widget.isSecure
                  ? TestId(
                      '${widget.testId}.reveal',
                      child: IconButton(
                        key: Key('${widget.testId}.reveal'),
                        tooltip: _revealed ? 'Hide password' : 'Show password',
                        icon: Icon(
                          _revealed ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                          color: colors.textSecondary,
                        ),
                        onPressed: () => setState(() => _revealed = !_revealed),
                      ),
                    )
                  : null,
            ),
          ),
        ),
        if (error != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: TestId(
              '${widget.testId}.error',
              child: Text(
                error,
                key: Key('${widget.testId}.error'),
                style: AppTextStyles.caption.copyWith(color: colors.error),
              ),
            ),
          ),
      ],
    );
  }
}
```

Replace the Material eye icon with the design's SVG (`AppSvgIcon('assets/icons/ic_eye.svg')`) once
it is imported.

```dart
// File: lib/design_system/components/app_svg_icon.dart
import 'package:flutter/widgets.dart';
import 'package:flutter_svg/flutter_svg.dart';

/// Single-colour icons are tinted with srcIn; multi-colour illustrations pass `color: null`.
class AppSvgIcon extends StatelessWidget {
  const AppSvgIcon(this.assetPath, {super.key, this.size = 24, this.color, this.semanticLabel});

  final String assetPath;
  final double size;
  final Color? color;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final tint = color;
    return SvgPicture.asset(
      assetPath,
      width: size,
      height: size,
      semanticsLabel: semanticLabel,
      excludeFromSemantics: semanticLabel == null,
      colorFilter: tint == null ? null : ColorFilter.mode(tint, BlendMode.srcIn),
    );
  }
}
```

```dart
// File: lib/design_system/components/app_toast.dart
import 'package:flutter/material.dart';

import '../tokens/app_colors.dart';
import '../tokens/app_dimensions.dart';
import '../tokens/app_text_styles.dart';
import 'test_id.dart';

/// Toasts and banners from the HTML. Needs a ScaffoldMessenger above (MaterialApp provides one).
abstract final class AppToast {
  static void show(BuildContext context, String message, {bool isError = false, String testId = 'toast'}) {
    final colors = context.appColors;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          behavior: SnackBarBehavior.floating,
          duration: const Duration(seconds: 3),
          backgroundColor: isError ? colors.error : colors.textPrimary,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.button)),
          content: TestId(
            testId,
            child: Text(
              message,
              key: Key(testId),
              style: AppTextStyles.body.copyWith(color: colors.surface),
            ),
          ),
        ),
      );
  }
}
```

```dart
// File: lib/design_system/components/app_bottom_sheet.dart
import 'package:flutter/material.dart';

import '../tokens/app_colors.dart';
import '../tokens/app_dimensions.dart';
import 'test_id.dart';

/// Modal sheet with the design's top radius and backdrop. Content sizes itself
/// (isScrollControlled), so a sheet as tall as the HTML one is just a SizedBox(height: …).
Future<T?> showAppBottomSheet<T>(
  BuildContext context, {
  required WidgetBuilder builder,
  required String testId,
  Color barrierColor = const Color(0x66000000),
}) {
  final colors = context.appColors;
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: colors.surface,
    barrierColor: barrierColor,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.sheet)),
    ),
    builder: (context) => TestId(testId, child: KeyedSubtree(key: Key(testId), child: builder(context))),
  );
}
```

## App shell and routes

The router and DI differ per architecture (see its file). The shell is shared:

```dart
// File: lib/app/routes.dart
/// One path per screen in Navigation_Flow.md. START_ROUTE uses these values.
abstract final class AppRoutes {
  static const String login = '/login';
  static const String home = '/home';
}
```

```dart
// File: lib/app/app_shell.dart
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../core/config/launch_options.dart';
import '../design_system/theme_controller.dart';
import '../design_system/tokens/app_theme.dart';

class AppShell extends StatelessWidget {
  const AppShell({super.key, required this.router, required this.themeController});

  final GoRouter router;
  final ThemeController themeController;

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<ThemeMode>(
      valueListenable: themeController,
      builder: (context, mode, _) => MaterialApp.router(
        title: 'Shop',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.light(),
        darkTheme: AppTheme.dark(),
        themeMode: mode,
        routerConfig: router,
        // Visual QA compares against fixed-size HTML: freeze text scaling in UI_TESTING builds only.
        builder: (context, child) {
          final content = child ?? const SizedBox.shrink();
          if (!LaunchOptions.isUiTesting) return content;
          return MediaQuery(
            data: MediaQuery.of(context).copyWith(textScaler: TextScaler.noScaling),
            child: content,
          );
        },
      ),
    );
  }
}
```

`main.dart` (shape; each architecture file has the full version):

```dart
// File: lib/main.dart
// Future<void> main() async {
//   WidgetsFlutterBinding.ensureInitialized();
//   final dependencies = await AppDependencies.create();   // tokens, client, ThemeController.load()
//   runApp(App(dependencies: dependencies));               // DI wrapper → AppShell(router, themeController)
// }
```

## Mock data (sample domain)

`assets/mockdata/auth_login.json` (the file name is the endpoint's `mockFile`):

```json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

`assets/mockdata/auth_login__invalid_credentials.json`:

```json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

Every file must be under a folder listed in `pubspec.yaml` → `flutter: assets:`
(`- assets/mockdata/` lists that folder's files, not sub-folders). Keep files under 50 KB: larger
strings are decoded on a background isolate by `loadString`, which never completes inside
`testWidgets`' fake-async zone.

The sample flow every architecture file implements: Login (email + password, validation messages
above) → `auth/login` (public endpoint, mock `auth_login`) → Home with greeting **"Hi, Priya"** →
**Transfer** button opens a bottom sheet (`transfer.sheet`). Scenario `invalid_credentials` shows
"Email or password is incorrect" in `login.formError` and clears the password.
