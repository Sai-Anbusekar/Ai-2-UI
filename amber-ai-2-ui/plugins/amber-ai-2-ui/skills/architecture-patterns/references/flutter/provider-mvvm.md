# MVVM with provider (Flutter)

> Templates written without a build; verified on first project build (v2.0.0).
> `provider 6.1.5+1` source checked in the local pub cache.

Packages: `provider`, `go_router`; dev: `mocktail` (pins in `PLATFORM.md`).
Read `shared-foundation.md` first. This is the Flutter counterpart of the SwiftUI MVVM reference.

```
lib/
├── main.dart                         composition root
├── app/                              app.dart, app_dependencies.dart, router.dart, routes.dart, app_shell.dart
├── core/  design_system/             shared foundation
├── data/
│   ├── models/                       user.dart, auth_models.dart
│   ├── endpoints/                    auth_endpoints.dart
│   └── services/                     auth_service.dart (abstract + Api implementation)
└── features/<feature>/
    ├── view_models/                  <screen>_view_model.dart (ChangeNotifier)
    ├── views/                        <screen>_screen.dart (provides the VM) + private view widget
    └── widgets/
test/features/<feature>/  test/doubles/  integration_test/
```

## Rules

- **View**: layout and bindings only. It watches the view model (`context.watch` /
  `context.select`), forwards intents (`vm.submit()`), and navigates when the intent's result
  says so. Text controllers and focus nodes live in the view's `State`.
- **ViewModel**: `ChangeNotifier`, one per screen, created by `ChangeNotifierProvider(create: …)`
  in the screen so it is disposed with the screen. Public getters, private setters, every
  mutation ends with `notifyListeners()`. Services are injected through the constructor. No
  `BuildContext`, no navigation, no `http`.
- **Outcome**: async intents return their outcome (`Future<User?> submit()`), so the view routes
  without a listener; state the UI shows (`isLoading`, errors) still comes from getters.
- **Services** (`data/services`): abstract class + API implementation, provided once at the root
  with `Provider<AuthService>`; screens read them with `context.read`.
- **Disposal**: view models guard `notifyListeners()` after `await` with a `_disposed` flag
  (the user can leave while a request runs).
- **Unit-test seams**: view models with hand-written fake services; services with
  `MockApiClient(latency: Duration.zero)`.

## Example: Login → Home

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
// File: lib/data/services/auth_service.dart
import '../../core/network/api_client.dart';
import '../../core/storage/token_store.dart';
import '../endpoints/auth_endpoints.dart';
import '../models/auth_models.dart';
import '../models/user.dart';

abstract interface class AuthService {
  /// Throws ApiException.
  Future<User> login({required String email, required String password});
}

class ApiAuthService implements AuthService {
  ApiAuthService({required ApiClient client, required TokenStore tokenStore})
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
```

```dart
// File: lib/features/login/view_models/login_view_model.dart
import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/utils/validators.dart';
import '../../../data/models/user.dart';
import '../../../data/services/auth_service.dart';

class LoginViewModel extends ChangeNotifier {
  LoginViewModel({required AuthService authService}) : _authService = authService;

  final AuthService _authService;
  bool _disposed = false;

  /// Raw input. Typing does not notify: nothing visible depends on the raw text.
  String email = '';
  String password = '';

  String? _emailError;
  String? _passwordError;
  String? _formError;
  bool _isLoading = false;

  String? get emailError => _emailError;
  String? get passwordError => _passwordError;
  String? get formError => _formError;
  bool get isLoading => _isLoading;

  /// Returns the user on success (the view navigates), null otherwise (state shows why).
  Future<User?> submit() async {
    if (_isLoading) return null;
    _emailError = Validators.email(email);
    _passwordError = Validators.password(password);
    _formError = null;
    if (_emailError != null || _passwordError != null) {
      _notify();
      return null;
    }

    _isLoading = true;
    _notify();
    try {
      return await _authService.login(email: email.trim(), password: password);
    } on ApiException catch (error) {
      _formError = error.message;
      password = '';
      return null;
    } catch (_) {
      _formError = 'Something went wrong. Please try again.';
      password = '';
      return null;
    } finally {
      _isLoading = false;
      _notify();
    }
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
```

```dart
// File: lib/features/login/views/login_screen.dart
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../../app/routes.dart';
import '../../../data/services/auth_service.dart';
import '../../../design_system/components/app_text_field.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../view_models/login_view_model.dart';

class LoginScreen extends StatelessWidget {
  const LoginScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (context) => LoginViewModel(authService: context.read<AuthService>()),
      child: const _LoginView(),
    );
  }
}

class _LoginView extends StatefulWidget {
  const _LoginView();

  @override
  State<_LoginView> createState() => _LoginViewState();
}

class _LoginViewState extends State<_LoginView> {
  final _passwordController = TextEditingController();

  @override
  void dispose() {
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final viewModel = context.read<LoginViewModel>();
    final user = await viewModel.submit();
    if (!mounted) return;
    if (user != null) {
      context.go(AppRoutes.home, extra: user);
    } else if (viewModel.formError != null) {
      _passwordController.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    final viewModel = context.watch<LoginViewModel>();
    final colors = context.appColors;
    final formError = viewModel.formError;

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
                errorText: viewModel.emailError,
                keyboardType: TextInputType.emailAddress,
                textInputAction: TextInputAction.next,
                autofillHints: const [AutofillHints.email],
                onChanged: (value) => viewModel.email = value,
              ),
              const SizedBox(height: AppSpacing.l),
              AppTextField(
                label: 'Password',
                testId: 'login.password',
                controller: _passwordController,
                errorText: viewModel.passwordError,
                isSecure: true,
                textInputAction: TextInputAction.done,
                autofillHints: const [AutofillHints.password],
                onChanged: (value) => viewModel.password = value,
                onSubmitted: (_) => _submit(),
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
                isLoading: viewModel.isLoading,
                onPressed: _submit,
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
// File: lib/features/home/view_models/home_view_model.dart
import 'package:flutter/foundation.dart';

import '../../../data/models/user.dart';

class HomeViewModel extends ChangeNotifier {
  HomeViewModel({required this.user});

  final User user;

  String get greeting => 'Hi, ${user.firstName}';
}
```

```dart
// File: lib/features/home/views/home_screen.dart
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../data/models/user.dart';
import '../../../design_system/components/app_bottom_sheet.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../view_models/home_view_model.dart';
import '../widgets/transfer_sheet.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.user});

  final User user;

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(create: (_) => HomeViewModel(user: user), child: const _HomeView());
  }
}

class _HomeView extends StatelessWidget {
  const _HomeView();

  @override
  Widget build(BuildContext context) {
    final greeting = context.select((HomeViewModel vm) => vm.greeting);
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
import '../features/home/views/home_screen.dart';
import '../features/login/views/login_screen.dart';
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
// File: lib/app/app_dependencies.dart
import 'package:flutter/foundation.dart';

import '../core/config/launch_options.dart';
import '../core/network/api_client.dart';
import '../core/network/app_environment.dart';
import '../core/network/mock_api_client.dart';
import '../core/storage/token_store.dart';
import '../data/services/auth_service.dart';
import '../design_system/theme_controller.dart';

class AppDependencies {
  AppDependencies({required this.tokenStore, required this.apiClient, required this.themeController})
      : authService = ApiAuthService(client: apiClient, tokenStore: tokenStore);

  static Future<AppDependencies> create({AppEnvironment? environment}) async {
    final tokenStore = LaunchOptions.isUiTesting ? InMemoryTokenStore() : SecureTokenStore();
    final themeController =
        LaunchOptions.isUiTesting ? ThemeController.inMemory() : await ThemeController.load();
    return AppDependencies(
      tokenStore: tokenStore,
      apiClient: (environment ?? AppEnvironment.current).makeClient(tokenStore),
      themeController: themeController,
    );
  }

  @visibleForTesting
  factory AppDependencies.test({
    Map<String, String> scenarios = const {},
    Duration latency = Duration.zero,
  }) {
    return AppDependencies(
      tokenStore: InMemoryTokenStore(),
      apiClient: MockApiClient(latency: latency, scenarios: scenarios),
      themeController: ThemeController.inMemory(),
    );
  }

  final TokenStore tokenStore;
  final ApiClient apiClient;
  final ThemeController themeController;
  final AuthService authService;
}
```

```dart
// File: lib/app/app.dart
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../data/services/auth_service.dart';
import '../design_system/theme_controller.dart';
import 'app_dependencies.dart';
import 'app_shell.dart';
import 'router.dart';

class App extends StatefulWidget {
  const App({super.key, required this.dependencies, this.initialLocation});

  final AppDependencies dependencies;
  final String? initialLocation;

  @override
  State<App> createState() => _AppState();
}

class _AppState extends State<App> {
  late final GoRouter _router = createRouter(initialLocation: widget.initialLocation);

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final deps = widget.dependencies;
    return MultiProvider(
      providers: [
        Provider<AuthService>.value(value: deps.authService),
        // Settings screens toggle the theme with context.read<ThemeController>().setMode(…).
        ChangeNotifierProvider<ThemeController>.value(value: deps.themeController),
      ],
      child: AppShell(router: _router, themeController: deps.themeController),
    );
  }
}
```

```dart
// File: lib/main.dart
import 'package:flutter/widgets.dart';

import 'app/app.dart';
import 'app/app_dependencies.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final dependencies = await AppDependencies.create();
  runApp(App(dependencies: dependencies));
}
```

## Tests

```dart
// File: test/doubles/fake_auth_service.dart
import 'package:shop_app/data/models/user.dart';
import 'package:shop_app/data/services/auth_service.dart';

class FakeAuthService implements AuthService {
  FakeAuthService({this.user = User.sample, this.error});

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
// File: test/features/login/login_view_model_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/core/network/api_exception.dart';
import 'package:shop_app/data/models/user.dart';
import 'package:shop_app/features/login/view_models/login_view_model.dart';

import '../../doubles/fake_auth_service.dart';

void main() {
  // US-01 AC2
  test('submit with empty email shows error and skips service', () async {
    final service = FakeAuthService();
    final sut = LoginViewModel(authService: service)..password = 'password123';

    final user = await sut.submit();

    expect(user, isNull);
    expect(sut.emailError, 'Please enter your email');
    expect(service.calls, isEmpty);
  });

  // US-01 AC1: loading is shown while the request runs, then cleared
  test('submit with valid credentials returns the user and toggles loading', () async {
    final service = FakeAuthService();
    final sut = LoginViewModel(authService: service)
      ..email = 'priya@example.com'
      ..password = 'password123';
    final loadingStates = <bool>[];
    sut.addListener(() => loadingStates.add(sut.isLoading));

    final user = await sut.submit();

    expect(user, User.sample);
    expect(loadingStates, [true, false]);
    expect(service.calls.single.email, 'priya@example.com');
  });

  // US-01 AC3
  test('submit with wrong credentials shows server message and clears password', () async {
    final service = FakeAuthService(
      error: const ApiException.http(401, message: 'Email or password is incorrect'),
    );
    final sut = LoginViewModel(authService: service)
      ..email = 'priya@example.com'
      ..password = 'wrongpass1';

    final user = await sut.submit();

    expect(user, isNull);
    expect(sut.formError, 'Email or password is incorrect');
    expect(sut.password, '');
    expect(sut.isLoading, isFalse);
  });

  test('a disposed view model does not notify after the request finishes', () async {
    final sut = LoginViewModel(authService: FakeAuthService())
      ..email = 'priya@example.com'
      ..password = 'password123';
    final pending = sut.submit();
    sut.dispose();
    await expectLater(pending, completes);
  });
}
```

```dart
// File: test/features/login/login_flow_widget_test.dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/app/app.dart';
import 'package:shop_app/app/app_dependencies.dart';

void main() {
  Future<void> logIn(WidgetTester tester, {required String password}) async {
    await tester.enterText(find.byKey(const Key('login.email')), 'priya@example.com');
    await tester.enterText(find.byKey(const Key('login.password')), password);
    await tester.tap(find.byKey(const Key('login.submit')));
    await tester.pumpAndSettle();
  }

  // US-01 AC1
  testWidgets('valid login shows the Home greeting', (tester) async {
    await tester.pumpWidget(App(dependencies: AppDependencies.test()));
    await tester.pumpAndSettle();
    await logIn(tester, password: 'password123');

    expect(tester.widget<Text>(find.byKey(const Key('home.greeting'))).data, 'Hi, Priya');
  });

  // US-01 AC3
  testWidgets('wrong credentials show the server message', (tester) async {
    await tester.pumpWidget(
      App(dependencies: AppDependencies.test(scenarios: const {'auth_login': 'invalid_credentials'})),
    );
    await tester.pumpAndSettle();
    await logIn(tester, password: 'wrongpass1');

    expect(tester.widget<Text>(find.byKey(const Key('login.formError'))).data, 'Email or password is incorrect');
  });

  // US-02 AC1
  testWidgets('Transfer opens the bottom sheet', (tester) async {
    await tester.pumpWidget(App(dependencies: AppDependencies.test(), initialLocation: '/home'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('home.transfer')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('transfer.sheet')), findsOneWidget);
  });
}
```

As an integration test: copy to `integration_test/login_flow_test.dart`, call
`IntegrationTestWidgetsFlutterBinding.ensureInitialized();` first in `main`, and use
`AppDependencies.test(latency: const Duration(milliseconds: 400))`.

## Common mistakes

- `ChangeNotifierProvider.value(value: LoginViewModel(...))` in `build`: a new view model on every
  rebuild and it is never disposed. Use `create:`.
- `context.watch` outside `build` (in callbacks or `initState`): use `context.read` there.
- `notifyListeners()` after `await` without the `_disposed` guard: "A LoginViewModel was used
  after being disposed" when the user leaves mid-request.
- Calling `notifyListeners()` on every keystroke when nothing visible changes: the whole screen
  rebuilds per character. Notify only when a watched getter changes.
- Using `BuildContext` after `await` without `if (!mounted) return;` (lint
  `use_build_context_synchronously`).
- One app-wide view model holding every screen's state. One view model per screen; share data
  through services.
