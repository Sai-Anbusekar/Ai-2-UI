# BLoC (Flutter, flutter_bloc)

> Templates written without a build; verified on first project build (v2.0.0).

Packages: `flutter_bloc`, `equatable`, `go_router`; dev: `bloc_test`, `mocktail` (pins in `PLATFORM.md`).
Read `shared-foundation.md` first; this file adds the data layer, blocs, screens, router and DI.

```
lib/
├── main.dart                         composition root
├── app/                              app.dart, app_dependencies.dart, router.dart, routes.dart, app_shell.dart
├── core/                             config/, network/, storage/, utils/   (shared foundation)
├── design_system/                    tokens/, components/, theme_controller.dart
├── data/
│   ├── models/                       user.dart, auth_models.dart (JSON ↔ Dart, hand-written fromJson)
│   ├── endpoints/                    auth_endpoints.dart (Endpoint<T> per call)
│   └── repositories/                 auth_repository.dart (abstract + Api implementation)
└── features/<feature>/
    ├── bloc/                         <feature>_bloc.dart, <feature>_event.dart, <feature>_state.dart (or cubit)
    ├── view/                         <feature>_screen.dart (provides the bloc) + <feature>_view.dart
    └── widgets/                      feature-only widgets
test/features/<feature>/  test/doubles/  integration_test/
```

## Rules

- **Bloc** (events → states) for screens with several inputs or async flows; **Cubit** (methods →
  states) for simple screens. Never both for one screen. Blocs import no Flutter widgets and
  never navigate.
- **State**: one immutable `Equatable` class per screen with `copyWith`; a `status` enum
  (`idle/loading/success/failure`) plus field errors. Nullable fields are cleared through
  `copyWith(field: () => null)`.
- **Repository**: abstract class in `data/repositories`, injected into blocs through the
  constructor. It hides `ApiClient`, endpoints and token storage. Blocs catch `ApiException`
  and put `error.message` in state.
- **Screen / View split**: `LoginScreen` creates the bloc with `BlocProvider(create: …)` reading
  repositories from `RepositoryProvider`; `LoginView` renders with `BlocBuilder`/`select` and
  reacts with `BlocListener` (navigation, toasts, clearing text controllers).
- **Navigation**: go_router, decided in the view's `BlocListener` from state (`status == success`).
- **DI**: `AppDependencies` builds clients once; `MultiRepositoryProvider` at the root.
- **Unit-test seams**: blocs with `bloc_test` + mocktail repositories; repositories with
  `MockApiClient(latency: Duration.zero)` and the real mock files.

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
// File: lib/data/repositories/auth_repository.dart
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
```

```dart
// File: lib/features/login/bloc/login_event.dart
part of 'login_bloc.dart';

sealed class LoginEvent extends Equatable {
  const LoginEvent();

  @override
  List<Object?> get props => const [];
}

final class LoginEmailChanged extends LoginEvent {
  const LoginEmailChanged(this.email);
  final String email;

  @override
  List<Object?> get props => [email];
}

final class LoginPasswordChanged extends LoginEvent {
  const LoginPasswordChanged(this.password);
  final String password;

  @override
  List<Object?> get props => [password];
}

final class LoginSubmitted extends LoginEvent {
  const LoginSubmitted();
}
```

```dart
// File: lib/features/login/bloc/login_state.dart
part of 'login_bloc.dart';

enum LoginStatus { idle, loading, success, failure }

final class LoginState extends Equatable {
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

  @override
  List<Object?> get props => [email, password, emailError, passwordError, formError, status, user];
}
```

```dart
// File: lib/features/login/bloc/login_bloc.dart
import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/utils/validators.dart';
import '../../../data/models/user.dart';
import '../../../data/repositories/auth_repository.dart';

part 'login_event.dart';
part 'login_state.dart';

class LoginBloc extends Bloc<LoginEvent, LoginState> {
  LoginBloc({required AuthRepository authRepository})
      : _authRepository = authRepository,
        super(const LoginState()) {
    on<LoginEmailChanged>((event, emit) => emit(state.copyWith(email: event.email)));
    on<LoginPasswordChanged>((event, emit) => emit(state.copyWith(password: event.password)));
    on<LoginSubmitted>(_onSubmitted);
  }

  final AuthRepository _authRepository;

  Future<void> _onSubmitted(LoginSubmitted event, Emitter<LoginState> emit) async {
    if (state.isLoading) return;
    final emailError = Validators.email(state.email);
    final passwordError = Validators.password(state.password);
    emit(state.copyWith(
      emailError: () => emailError,
      passwordError: () => passwordError,
      formError: () => null,
      status: LoginStatus.idle,
    ));
    if (emailError != null || passwordError != null) return;

    emit(state.copyWith(status: LoginStatus.loading));
    try {
      final user = await _authRepository.login(email: state.email.trim(), password: state.password);
      emit(state.copyWith(status: LoginStatus.success, user: () => user));
    } on ApiException catch (error) {
      emit(state.copyWith(status: LoginStatus.failure, formError: () => error.message, password: ''));
    } catch (_) {
      emit(state.copyWith(
        status: LoginStatus.failure,
        formError: () => 'Something went wrong. Please try again.',
        password: '',
      ));
    }
  }
}
```

```dart
// File: lib/features/login/view/login_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';

import '../../../app/routes.dart';
import '../../../data/repositories/auth_repository.dart';
import '../../../design_system/components/app_text_field.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../bloc/login_bloc.dart';

class LoginScreen extends StatelessWidget {
  const LoginScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => LoginBloc(authRepository: context.read<AuthRepository>()),
      child: const LoginView(),
    );
  }
}

class LoginView extends StatefulWidget {
  const LoginView({super.key});

  @override
  State<LoginView> createState() => _LoginViewState();
}

class _LoginViewState extends State<LoginView> {
  final _passwordController = TextEditingController();

  @override
  void dispose() {
    _passwordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return BlocListener<LoginBloc, LoginState>(
      listenWhen: (previous, current) => previous.status != current.status,
      listener: (context, state) {
        final user = state.user;
        if (state.status == LoginStatus.success && user != null) {
          context.go(AppRoutes.home, extra: user);
        } else if (state.status == LoginStatus.failure) {
          _passwordController.clear();
        }
      },
      child: Scaffold(
        body: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AppSpacing.l),
            child: BlocBuilder<LoginBloc, LoginState>(
              builder: (context, state) {
                final bloc = context.read<LoginBloc>();
                final formError = state.formError;
                return Column(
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
                      onChanged: (value) => bloc.add(LoginEmailChanged(value)),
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
                      onChanged: (value) => bloc.add(LoginPasswordChanged(value)),
                      onSubmitted: (_) => bloc.add(const LoginSubmitted()),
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
                      onPressed: () => bloc.add(const LoginSubmitted()),
                    ),
                  ],
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}
```

```dart
// File: lib/features/home/bloc/home_cubit.dart
import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../data/models/user.dart';

final class HomeState extends Equatable {
  const HomeState({required this.user});

  final User user;

  String get greeting => 'Hi, ${user.firstName}';

  @override
  List<Object?> get props => [user];
}

/// Grows load/refresh methods when Home fetches data (accounts, transactions…).
class HomeCubit extends Cubit<HomeState> {
  HomeCubit({required User user}) : super(HomeState(user: user));
}
```

```dart
// File: lib/features/home/view/home_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../data/models/user.dart';
import '../../../design_system/components/app_bottom_sheet.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../bloc/home_cubit.dart';
import '../widgets/transfer_sheet.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.user});

  final User user;

  @override
  Widget build(BuildContext context) {
    return BlocProvider(create: (_) => HomeCubit(user: user), child: const HomeView());
  }
}

class HomeView extends StatelessWidget {
  const HomeView({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final greeting = context.select((HomeCubit cubit) => cubit.state.greeting);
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
      // Home needs a user. Without one (deep link, START_ROUTE in release) go to Login,
      // except in debug/UI-testing builds where sample data opens the screen directly.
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
import '../data/repositories/auth_repository.dart';
import '../design_system/theme_controller.dart';

/// Composition root: builds clients and repositories once.
class AppDependencies {
  AppDependencies({required this.tokenStore, required this.apiClient, required this.themeController})
      : authRepository = ApiAuthRepository(client: apiClient, tokenStore: tokenStore);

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

  /// Widget and integration tests: real mock files, no latency, nothing persisted.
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
  final AuthRepository authRepository;
}
```

```dart
// File: lib/app/app.dart
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';

import '../data/repositories/auth_repository.dart';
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
    return MultiRepositoryProvider(
      providers: [
        RepositoryProvider<AuthRepository>.value(value: deps.authRepository),
      ],
      child: AppShell(router: _router, themeController: deps.themeController),
    );
  }
}
```

(`late final` initialised from `widget` is the one accepted use of `late` in State classes.)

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
// File: test/features/login/login_bloc_test.dart
import 'package:bloc_test/bloc_test.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shop_app/core/network/api_exception.dart';
import 'package:shop_app/data/models/user.dart';
import 'package:shop_app/data/repositories/auth_repository.dart';
import 'package:shop_app/features/login/bloc/login_bloc.dart';

class MockAuthRepository extends Mock implements AuthRepository {}

void main() {
  late MockAuthRepository repository;

  setUp(() => repository = MockAuthRepository());

  void stubLogin(Future<User> Function() answer) {
    when(() => repository.login(email: any(named: 'email'), password: any(named: 'password')))
        .thenAnswer((_) => answer());
  }

  // US-01 AC2: empty email shows an error and does not call the API
  blocTest<LoginBloc, LoginState>(
    'submit with empty email shows error and skips repository',
    build: () => LoginBloc(authRepository: repository),
    seed: () => const LoginState(password: 'password123'),
    act: (bloc) => bloc.add(const LoginSubmitted()),
    expect: () => [const LoginState(password: 'password123', emailError: 'Please enter your email')],
    verify: (_) => verifyNever(
      () => repository.login(email: any(named: 'email'), password: any(named: 'password')),
    ),
  );

  // US-01 AC1: valid credentials → loading → success with the user
  blocTest<LoginBloc, LoginState>(
    'submit with valid credentials emits loading then success',
    setUp: () => stubLogin(() async => User.sample),
    build: () => LoginBloc(authRepository: repository),
    seed: () => const LoginState(email: 'priya@example.com', password: 'password123'),
    act: (bloc) => bloc.add(const LoginSubmitted()),
    expect: () => [
      const LoginState(email: 'priya@example.com', password: 'password123', status: LoginStatus.loading),
      const LoginState(
        email: 'priya@example.com',
        password: 'password123',
        status: LoginStatus.success,
        user: User.sample,
      ),
    ],
  );

  // US-01 AC3: wrong credentials show the server message and clear the password
  blocTest<LoginBloc, LoginState>(
    'submit with wrong credentials shows server message',
    setUp: () => stubLogin(
      () async => throw const ApiException.http(401, message: 'Email or password is incorrect'),
    ),
    build: () => LoginBloc(authRepository: repository),
    seed: () => const LoginState(email: 'priya@example.com', password: 'wrongpass1'),
    act: (bloc) => bloc.add(const LoginSubmitted()),
    skip: 1, // loading
    expect: () => [
      const LoginState(
        email: 'priya@example.com',
        status: LoginStatus.failure,
        formError: 'Email or password is incorrect',
      ),
    ],
  );
}
```

The first emit in `_onSubmitted` (errors cleared, status idle) equals the seed and is dropped by
Bloc, which is why the expectations start at `loading`.

```dart
// File: test/data/auth_repository_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/core/network/api_exception.dart';
import 'package:shop_app/core/network/mock_api_client.dart';
import 'package:shop_app/core/storage/token_store.dart';
import 'package:shop_app/data/repositories/auth_repository.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized(); // rootBundle

  test('login mock decodes, stores the token; error scenario throws the server message', () async {
    final tokens = InMemoryTokenStore();
    final repository = ApiAuthRepository(
      client: MockApiClient(latency: Duration.zero, scenarios: const {}),
      tokenStore: tokens,
    );
    final user = await repository.login(email: 'a@b.co', password: 'x');
    expect(user.firstName, 'Priya');
    expect(await tokens.readAccessToken(), 'mock-token');

    final failing = ApiAuthRepository(
      client: MockApiClient(latency: Duration.zero, scenarios: const {'auth_login': 'invalid_credentials'}),
      tokenStore: InMemoryTokenStore(),
    );
    await expectLater(
      failing.login(email: 'a@b.co', password: 'x'),
      throwsA(const ApiException.http(401, message: 'Email or password is incorrect', code: 'INVALID_CREDENTIALS')),
    );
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

The same file runs on a device as an integration test: copy it to
`integration_test/login_flow_test.dart`, add
`IntegrationTestWidgetsFlutterBinding.ensureInitialized();` as the first line of `main`, and use
`AppDependencies.test(latency: const Duration(milliseconds: 400))` so loading states are exercised.

## Common mistakes

- Creating the bloc in `build` of a widget that rebuilds (`LoginBloc(...)` inline). Create it in
  `BlocProvider(create: …)` so it is built once and closed automatically.
- `BlocProvider.value(value: LoginBloc(...))`: `.value` never closes the bloc. Use `.value` only
  to pass an existing bloc to a new route or sheet.
- Navigating or showing toasts inside `BlocBuilder`. Side effects go in `BlocListener` with a
  `listenWhen` so they fire once per transition.
- Mutable state or `List` fields without `List.unmodifiable`: Equatable compares by value, and
  mutating a list in place emits nothing.
- `copyWith(formError: null)` meaning "clear": with plain nullable params it means "keep". Use the
  `() => null` form shown above.
- Forgetting that identical consecutive states are dropped: `expect` in `bloc_test` must not list
  a state equal to the previous one.
- Reading `context.read<LoginBloc>()` from the `BuildContext` of the widget that creates the
  `BlocProvider`. Read it below the provider (the separate `LoginView` widget exists for this).
