# Riverpod (Flutter, flutter_riverpod)

> Templates written without a build; verified on first project build (v2.0.0).
> Written against `flutter_riverpod 2.6.1` (source checked in the local pub cache), without code
> generation. Riverpod 3 notes are at the end.

Packages: `flutter_riverpod`, `go_router`; dev: `mocktail` (pins in `PLATFORM.md`).
Read `shared-foundation.md` first.

```
lib/
├── main.dart                         ProviderScope + overrides (composition root)
├── app/                              app.dart, providers.dart (core providers), router.dart, routes.dart, app_shell.dart
├── core/  design_system/             shared foundation
├── data/
│   ├── models/                       user.dart, auth_models.dart
│   ├── endpoints/                    auth_endpoints.dart
│   └── repositories/                 auth_repository.dart (+ its provider)
└── features/<feature>/
    ├── providers/                    <feature>_notifier.dart (Notifier + state + provider)
    ├── view/                         <feature>_screen.dart (ConsumerWidget / ConsumerStatefulWidget)
    └── widgets/
test/features/<feature>/  test/doubles/  integration_test/
```

## Rules

- **Core providers** (`app/providers.dart`): `tokenStoreProvider`, `apiClientProvider`,
  `themeControllerProvider`. Things that need async setup (ThemeController) are created in
  `main` and injected with `overrideWithValue`.
- **Repository providers** live next to the repository (`authRepositoryProvider`), built from
  core providers with `ref.watch`.
- **Screen state**: one `AutoDisposeNotifier<XState>` per screen, immutable state with
  `copyWith`, exposed through `AutoDisposeNotifierProvider`. Methods are the intents
  (`emailChanged`, `submit`). Read dependencies with `ref.read` **before** the first `await`.
- **Widgets**: `ref.watch(provider)` (or `.select`) in `build`, `ref.read(provider.notifier)` in
  callbacks, `ref.listen` in `build` for side effects (navigation, toasts, clearing controllers).
- **Navigation**: go_router, triggered from `ref.listen` when state reports success.
- **Tests**: `ProviderContainer(overrides: […])` for notifiers, `ProviderScope(overrides: […])`
  for widgets. Override the lowest seam that makes the test honest (repository for notifier
  tests, `apiClientProvider` with `MockApiClient(latency: Duration.zero)` for flows).

## Example: Login → Home

Data layer (models, endpoints, repository) — the same classes as `bloc.md`, plus the provider:

```dart
// File: lib/data/models/user.dart
import '../../core/network/endpoint.dart';

class User {
  const User({required this.id, required this.firstName});

  factory User.fromJson(Map<String, dynamic> json) =>
      User(id: json['id'] as String, firstName: json['firstName'] as String);

  /// Sample data for START_ROUTE and tests (same values as the mocks).
  static const User sample = User(id: 'u_1', firstName: 'Priya');

  final String id;
  final String firstName;

  Map<String, dynamic> toJson() => {'id': id, 'firstName': firstName};

  @override
  bool operator ==(Object other) => other is User && other.id == id && other.firstName == firstName;

  @override
  int get hashCode => Object.hash(id, firstName);
}

User userFromJson(Object? json) => User.fromJson(asJsonMap(json));
```

```dart
// File: lib/data/models/auth_models.dart
import '../../core/network/endpoint.dart';
import 'user.dart';

class LoginRequest {
  const LoginRequest({required this.email, required this.password});

  final String email;
  final String password;

  Map<String, dynamic> toJson() => {'email': email, 'password': password};
}

class LoginResponse {
  const LoginResponse({required this.accessToken, required this.user});

  factory LoginResponse.fromJson(Map<String, dynamic> json) => LoginResponse(
        accessToken: json['accessToken'] as String,
        user: User.fromJson(asJsonMap(json['user'])),
      );

  final String accessToken;
  final User user;
}
```

```dart
// File: lib/data/endpoints/auth_endpoints.dart
import '../../core/network/endpoint.dart';
import '../models/auth_models.dart';

abstract final class AuthEndpoints {
  static Endpoint<LoginResponse> login(LoginRequest body) => Endpoint(
        path: 'auth/login',
        method: HttpMethod.post,
        body: body,
        requiresAuth: false,
        mockFile: 'auth_login',
        decode: (json) => LoginResponse.fromJson(asJsonMap(json)),
      );
}
```

```dart
// File: lib/app/providers.dart
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/config/launch_options.dart';
import '../core/network/api_client.dart';
import '../core/network/app_environment.dart';
import '../core/storage/token_store.dart';
import '../design_system/theme_controller.dart';

final tokenStoreProvider = Provider<TokenStore>(
  (ref) => LaunchOptions.isUiTesting ? InMemoryTokenStore() : SecureTokenStore(),
);

final apiClientProvider = Provider<ApiClient>(
  (ref) => AppEnvironment.current.makeClient(ref.watch(tokenStoreProvider)),
);

/// Loaded asynchronously in main() and injected with overrideWithValue.
final themeControllerProvider = Provider<ThemeController>(
  (ref) => throw UnimplementedError('themeControllerProvider must be overridden in main()'),
);
```

```dart
// File: lib/data/repositories/auth_repository.dart
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/providers.dart';
import '../../core/network/api_client.dart';
import '../../core/storage/token_store.dart';
import '../endpoints/auth_endpoints.dart';
import '../models/auth_models.dart';
import '../models/user.dart';

abstract interface class AuthRepository {
  /// Throws ApiException.
  Future<User> login({required String email, required String password});
}

class ApiAuthRepository implements AuthRepository {
  ApiAuthRepository({required ApiClient client, required TokenStore tokenStore})
      : _client = client,
        _tokenStore = tokenStore;

  final ApiClient _client;
  final TokenStore _tokenStore;

  @override
  Future<User> login({required String email, required String password}) async {
    final response = await _client.send(AuthEndpoints.login(LoginRequest(email: email, password: password)));
    await _tokenStore.writeAccessToken(response.accessToken);
    return response.user;
  }
}

final authRepositoryProvider = Provider<AuthRepository>(
  (ref) => ApiAuthRepository(client: ref.watch(apiClientProvider), tokenStore: ref.watch(tokenStoreProvider)),
);
```

```dart
// File: lib/features/login/providers/login_notifier.dart
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/utils/validators.dart';
import '../../../data/models/user.dart';
import '../../../data/repositories/auth_repository.dart';

enum LoginStatus { idle, loading, success, failure }

@immutable
class LoginState {
  const LoginState({
    this.email = '',
    this.password = '',
    this.emailError,
    this.passwordError,
    this.formError,
    this.status = LoginStatus.idle,
    this.user,
  });

  final String email;
  final String password;
  final String? emailError;
  final String? passwordError;
  final String? formError;
  final LoginStatus status;
  final User? user;

  bool get isLoading => status == LoginStatus.loading;

  LoginState copyWith({
    String? email,
    String? password,
    String? Function()? emailError,
    String? Function()? passwordError,
    String? Function()? formError,
    LoginStatus? status,
    User? Function()? user,
  }) {
    return LoginState(
      email: email ?? this.email,
      password: password ?? this.password,
      emailError: emailError != null ? emailError() : this.emailError,
      passwordError: passwordError != null ? passwordError() : this.passwordError,
      formError: formError != null ? formError() : this.formError,
      status: status ?? this.status,
      user: user != null ? user() : this.user,
    );
  }
}

class LoginNotifier extends AutoDisposeNotifier<LoginState> {
  @override
  LoginState build() => const LoginState();

  void emailChanged(String value) => state = state.copyWith(email: value);

  void passwordChanged(String value) => state = state.copyWith(password: value);

  Future<void> submit() async {
    if (state.isLoading) return;
    final emailError = Validators.email(state.email);
    final passwordError = Validators.password(state.password);
    state = state.copyWith(
      emailError: () => emailError,
      passwordError: () => passwordError,
      formError: () => null,
      status: LoginStatus.idle,
    );
    if (emailError != null || passwordError != null) return;

    // Read dependencies before awaiting: the provider may be disposed while the request runs.
    final repository = ref.read(authRepositoryProvider);
    state = state.copyWith(status: LoginStatus.loading);
    try {
      final user = await repository.login(email: state.email.trim(), password: state.password);
      state = state.copyWith(status: LoginStatus.success, user: () => user);
    } on ApiException catch (error) {
      state = state.copyWith(status: LoginStatus.failure, formError: () => error.message, password: '');
    } catch (_) {
      state = state.copyWith(
        status: LoginStatus.failure,
        formError: () => 'Something went wrong. Please try again.',
        password: '',
      );
    }
  }
}

final loginProvider = AutoDisposeNotifierProvider<LoginNotifier, LoginState>(LoginNotifier.new);
```

```dart
// File: lib/features/login/view/login_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/routes.dart';
import '../../../design_system/components/app_text_field.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../providers/login_notifier.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _passwordController = TextEditingController();

  @override
  void dispose() {
    _passwordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    ref.listen<LoginState>(loginProvider, (previous, next) {
      if (previous?.status == next.status) return;
      final user = next.user;
      if (next.status == LoginStatus.success && user != null) {
        context.go(AppRoutes.home, extra: user);
      } else if (next.status == LoginStatus.failure) {
        _passwordController.clear();
      }
    });

    final state = ref.watch(loginProvider);
    final notifier = ref.read(loginProvider.notifier);
    final colors = context.appColors;
    final formError = state.formError;

    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSpacing.l),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Welcome back', style: AppTextStyles.title1.copyWith(color: colors.textPrimary)),
              const SizedBox(height: AppSpacing.l),
              AppTextField(
                label: 'Email',
                testId: 'login.email',
                errorText: state.emailError,
                keyboardType: TextInputType.emailAddress,
                textInputAction: TextInputAction.next,
                autofillHints: const [AutofillHints.email],
                onChanged: notifier.emailChanged,
              ),
              const SizedBox(height: AppSpacing.l),
              AppTextField(
                label: 'Password',
                testId: 'login.password',
                controller: _passwordController,
                errorText: state.passwordError,
                isSecure: true,
                textInputAction: TextInputAction.done,
                autofillHints: const [AutofillHints.password],
                onChanged: notifier.passwordChanged,
                onSubmitted: (_) => notifier.submit(),
              ),
              if (formError != null) ...[
                const SizedBox(height: AppSpacing.l),
                TestId(
                  'login.formError',
                  child: Text(
                    formError,
                    key: const Key('login.formError'),
                    style: AppTextStyles.caption.copyWith(color: colors.error),
                  ),
                ),
              ],
              const SizedBox(height: AppSpacing.l),
              PrimaryButton(
                label: 'Log in',
                testId: 'login.submit',
                isLoading: state.isLoading,
                onPressed: notifier.submit,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
```

```dart
// File: lib/features/home/view/home_screen.dart
import 'package:flutter/material.dart';

import '../../../data/models/user.dart';
import '../../../design_system/components/app_bottom_sheet.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../widgets/transfer_sheet.dart';

/// Home has no async state yet, so it is a plain widget. When it loads data, add
/// `providers/home_notifier.dart` (an AsyncNotifier) and turn this into a ConsumerWidget.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.user});

  final User user;

  String get greeting => 'Hi, ${user.firstName}';

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.l),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TestId(
                'home.greeting',
                child: Text(
                  greeting,
                  key: const Key('home.greeting'),
                  style: AppTextStyles.title1.copyWith(color: colors.textPrimary),
                ),
              ),
              const SizedBox(height: AppSpacing.m),
              PrimaryButton(
                label: 'Transfer',
                testId: 'home.transfer',
                onPressed: () => showAppBottomSheet<void>(
                  context,
                  testId: 'transfer.sheet',
                  builder: (_) => const TransferSheet(),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
```

```dart
// File: lib/features/home/widgets/transfer_sheet.dart
import 'package:flutter/material.dart';

import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';

/// Replace with the HTML sheet (measured height, content, actions).
class TransferSheet extends StatelessWidget {
  const TransferSheet({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return SizedBox(
      height: 320,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.l),
        child: Text('Transfer', style: AppTextStyles.title1.copyWith(color: colors.textPrimary)),
      ),
    );
  }
}
```

```dart
// File: lib/app/router.dart
import 'package:go_router/go_router.dart';

import '../core/config/launch_options.dart';
import '../data/models/user.dart';
import '../features/home/view/home_screen.dart';
import '../features/login/view/login_screen.dart';
import 'routes.dart';

GoRouter createRouter({String? initialLocation}) {
  return GoRouter(
    initialLocation: initialLocation ?? LaunchOptions.startRoute ?? AppRoutes.login,
    redirect: (context, state) {
      if (state.matchedLocation == AppRoutes.home && state.extra is! User && !LaunchOptions.allowsDebugEntry) {
        return AppRoutes.login;
      }
      return null;
    },
    routes: [
      GoRoute(path: '/', redirect: (context, state) => AppRoutes.login),
      GoRoute(path: AppRoutes.login, builder: (context, state) => const LoginScreen()),
      GoRoute(
        path: AppRoutes.home,
        builder: (context, state) {
          final extra = state.extra;
          return HomeScreen(user: extra is User ? extra : User.sample);
        },
      ),
    ],
  );
}
```

```dart
// File: lib/app/app.dart
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'app_shell.dart';
import 'providers.dart';
import 'router.dart';

/// Must sit below a ProviderScope (main.dart or the test).
class App extends ConsumerStatefulWidget {
  const App({super.key, this.initialLocation});

  final String? initialLocation;

  @override
  ConsumerState<App> createState() => _AppState();
}

class _AppState extends ConsumerState<App> {
  late final GoRouter _router = createRouter(initialLocation: widget.initialLocation);

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AppShell(router: _router, themeController: ref.watch(themeControllerProvider));
  }
}
```

```dart
// File: lib/main.dart
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app/app.dart';
import 'app/providers.dart';
import 'core/config/launch_options.dart';
import 'design_system/theme_controller.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final themeController =
      LaunchOptions.isUiTesting ? ThemeController.inMemory() : await ThemeController.load();
  runApp(
    ProviderScope(
      overrides: [themeControllerProvider.overrideWithValue(themeController)],
      child: const App(),
    ),
  );
}
```

## Tests

```dart
// File: test/doubles/fake_auth_repository.dart
import 'package:shop_app/data/models/user.dart';
import 'package:shop_app/data/repositories/auth_repository.dart';

class FakeAuthRepository implements AuthRepository {
  FakeAuthRepository({this.user = User.sample, this.error});

  User user;
  Object? error;
  final List<({String email, String password})> calls = [];

  @override
  Future<User> login({required String email, required String password}) async {
    calls.add((email: email, password: password));
    final failure = error;
    if (failure != null) throw failure;
    return user;
  }
}
```

```dart
// File: test/features/login/login_notifier_test.dart
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/core/network/api_exception.dart';
import 'package:shop_app/data/models/user.dart';
import 'package:shop_app/data/repositories/auth_repository.dart';
import 'package:shop_app/features/login/providers/login_notifier.dart';

import '../../doubles/fake_auth_repository.dart';

void main() {
  ProviderContainer makeContainer(FakeAuthRepository repository) {
    final container = ProviderContainer(
      overrides: [authRepositoryProvider.overrideWithValue(repository)],
    );
    addTearDown(container.dispose);
    // loginProvider is autoDispose: keep it alive for the whole test.
    container.listen<LoginState>(loginProvider, (previous, next) {});
    return container;
  }

  // US-01 AC2
  test('submit with empty email shows error and skips repository', () async {
    final repository = FakeAuthRepository();
    final container = makeContainer(repository);
    final notifier = container.read(loginProvider.notifier)..passwordChanged('password123');

    await notifier.submit();

    expect(container.read(loginProvider).emailError, 'Please enter your email');
    expect(repository.calls, isEmpty);
  });

  // US-01 AC1
  test('submit with valid credentials succeeds with the user', () async {
    final repository = FakeAuthRepository();
    final container = makeContainer(repository);
    final notifier = container.read(loginProvider.notifier)
      ..emailChanged(' priya@example.com ')
      ..passwordChanged('password123');

    await notifier.submit();

    final state = container.read(loginProvider);
    expect(state.status, LoginStatus.success);
    expect(state.user, User.sample);
    expect(repository.calls.single.email, 'priya@example.com');
  });

  // US-01 AC3
  test('submit with wrong credentials shows server message and clears password', () async {
    final repository = FakeAuthRepository(
      error: const ApiException.http(401, message: 'Email or password is incorrect'),
    );
    final container = makeContainer(repository);
    final notifier = container.read(loginProvider.notifier)
      ..emailChanged('priya@example.com')
      ..passwordChanged('wrongpass1');

    await notifier.submit();

    final state = container.read(loginProvider);
    expect(state.formError, 'Email or password is incorrect');
    expect(state.password, '');
    expect(state.status, LoginStatus.failure);
  });
}
```

```dart
// File: test/features/login/login_flow_widget_test.dart
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/app/app.dart';
import 'package:shop_app/app/providers.dart';
import 'package:shop_app/core/network/mock_api_client.dart';
import 'package:shop_app/core/storage/token_store.dart';
import 'package:shop_app/design_system/theme_controller.dart';

Widget testApp({Map<String, String> scenarios = const {}, String? initialLocation}) {
  return ProviderScope(
    overrides: [
      tokenStoreProvider.overrideWithValue(InMemoryTokenStore()),
      apiClientProvider.overrideWithValue(MockApiClient(latency: Duration.zero, scenarios: scenarios)),
      themeControllerProvider.overrideWithValue(ThemeController.inMemory()),
    ],
    child: App(initialLocation: initialLocation),
  );
}

void main() {
  Future<void> logIn(WidgetTester tester, {required String password}) async {
    await tester.enterText(find.byKey(const Key('login.email')), 'priya@example.com');
    await tester.enterText(find.byKey(const Key('login.password')), password);
    await tester.tap(find.byKey(const Key('login.submit')));
    await tester.pumpAndSettle();
  }

  // US-01 AC1
  testWidgets('valid login shows the Home greeting', (tester) async {
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await logIn(tester, password: 'password123');

    expect(tester.widget<Text>(find.byKey(const Key('home.greeting'))).data, 'Hi, Priya');
  });

  // US-01 AC3
  testWidgets('wrong credentials show the server message', (tester) async {
    await tester.pumpWidget(testApp(scenarios: const {'auth_login': 'invalid_credentials'}));
    await tester.pumpAndSettle();
    await logIn(tester, password: 'wrongpass1');

    expect(tester.widget<Text>(find.byKey(const Key('login.formError'))).data, 'Email or password is incorrect');
  });

  // US-02 AC1
  testWidgets('Transfer opens the bottom sheet', (tester) async {
    await tester.pumpWidget(testApp(initialLocation: '/home'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('home.transfer')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('transfer.sheet')), findsOneWidget);
  });
}
```

As an integration test: copy to `integration_test/login_flow_test.dart`, call
`IntegrationTestWidgetsFlutterBinding.ensureInitialized();` first in `main`, and use
`MockApiClient(latency: const Duration(milliseconds: 400), …)`.

## Common mistakes

- `ref.watch` inside callbacks or `ref.read` in `build` for values the UI shows: callbacks read,
  build watches.
- Using `ref` after an `await` in a notifier: the provider may have been disposed (user left the
  screen). Capture dependencies first, as `submit` does.
- Testing an autoDispose provider with only `container.read`: it is disposed between reads and
  state resets. Keep a `container.listen` subscription open.
- Global mutable singletons next to providers (`final api = HttpApiClient(...)` at top level):
  tests cannot override them. Everything goes through a provider.
- Navigation inside the notifier (passing `BuildContext` in). Expose state; `ref.listen` navigates.
- Forgetting `ProviderScope` above `App` in tests ("No ProviderScope found").
- `StateProvider`/`StateNotifierProvider` in new code: use `Notifier`/`AsyncNotifier`
  (both are legacy in Riverpod 3).

## Riverpod 3 (when the project already uses it, or after an upgrade)

- `AutoDisposeNotifier` and `AutoDisposeNotifierProvider` are gone: write
  `class LoginNotifier extends Notifier<LoginState>` and
  `NotifierProvider.autoDispose<LoginNotifier, LoginState>(LoginNotifier.new)`.
- Setting `state` after the provider is disposed throws: check `if (!ref.mounted) return;` after
  each `await` in notifier methods.
- `StateProvider`, `StateNotifierProvider` and `ChangeNotifierProvider` move to
  `package:flutter_riverpod/legacy.dart`.
- Failing providers are retried automatically; tests that expect an error state should disable
  retry on the `ProviderScope` / `ProviderContainer` (`retry:` parameter; check its signature in
  the installed version).
Run `flutter analyze` after switching and fix what it reports before writing features.
