# Clean Architecture + BLoC (Flutter)

> Templates written without a build; verified on first project build (v2.0.0).

Packages: `flutter_bloc`, `equatable`, `go_router`; dev: `bloc_test`, `mocktail` (pins in
`PLATFORM.md`). Read `shared-foundation.md` first. The Flutter counterpart of the SwiftUI
Clean Architecture + MVVM reference, with blocs as the presentation layer.

```
lib/
├── main.dart                         composition root
├── app/                              app.dart, router.dart, routes.dart, app_shell.dart
├── di/                               app_container.dart (the only place that knows concrete types)
├── domain/                           pure Dart: no Flutter, no http, no JSON
│   ├── entities/                     user.dart
│   ├── errors/                       domain_exception.dart
│   ├── repositories/                 auth_repository.dart (abstract)
│   └── usecases/                     login_use_case.dart
├── data/
│   ├── dtos/                         auth_dtos.dart (mirror the API JSON exactly)
│   ├── mappers/                      user_mapper.dart (DTO → entity)
│   ├── datasources/remote/           auth_remote_data_source.dart (endpoints + ApiClient)
│   └── repositories/                 auth_repository_impl.dart (maps ApiException → DomainException)
├── presentation/<feature>/
│   ├── bloc/                         <feature>_bloc.dart, _event.dart, _state.dart
│   ├── view/                         <feature>_screen.dart, <feature>_view.dart
│   └── widgets/
├── core/                             config/, network/, storage/, utils/ (infrastructure for data/)
└── design_system/
test/domain/  test/data/  test/presentation/<feature>/  test/doubles/  integration_test/
```

## Dependency rule

```
presentation ──▶ domain ◀── data ──▶ core/network
        ▲                     ▲
        └──────── di ─────────┘
```

- **domain** imports nothing from the app except other domain files (and `equatable` if you use
  it for entities). Entities have no `fromJson`.
- **data** implements domain repositories. DTOs mirror the JSON from the API report or proposed
  spec; mappers convert DTO → entity; `ApiException` becomes `DomainException` here, so
  presentation never imports `core/network`.
- **presentation** blocs depend on **use cases** only, injected through the constructor.
- **di/AppContainer** builds everything; route builders get blocs from the container.
- Unit-test seams: use cases (fake repository), blocs (mocktail use case), mappers (fixture JSON →
  entity), repositories (`MockApiClient(latency: Duration.zero)` with the real mock files).

## Example: Login → Home

```dart
// File: lib/domain/entities/user.dart
class User {
  const User({required this.id, required this.firstName});

  /// Sample data for START_ROUTE and tests (same values as the mocks).
  static const User sample = User(id: 'u_1', firstName: 'Priya');

  final String id;
  final String firstName;

  @override
  bool operator ==(Object other) => other is User && other.id == id && other.firstName == firstName;

  @override
  int get hashCode => Object.hash(id, firstName);
}
```

```dart
// File: lib/domain/errors/domain_exception.dart
/// What presentation can show or branch on. `message` is user-facing copy.
class DomainException implements Exception {
  const DomainException(this.message, {this.code, this.isUnauthorized = false});

  final String message;
  final String? code;
  final bool isUnauthorized;

  @override
  bool operator ==(Object other) =>
      other is DomainException &&
      other.message == message &&
      other.code == code &&
      other.isUnauthorized == isUnauthorized;

  @override
  int get hashCode => Object.hash(message, code, isUnauthorized);

  @override
  String toString() => 'DomainException($message, code: $code)';
}
```

```dart
// File: lib/domain/repositories/auth_repository.dart
import '../entities/user.dart';

abstract interface class AuthRepository {
  /// Throws DomainException.
  Future<User> login({required String email, required String password});
}
```

```dart
// File: lib/domain/usecases/login_use_case.dart
import '../entities/user.dart';
import '../repositories/auth_repository.dart';

/// Business rules for signing in live here (trimming, policies), not in the bloc.
class LoginUseCase {
  const LoginUseCase(this._repository);

  final AuthRepository _repository;

  Future<User> call({required String email, required String password}) =>
      _repository.login(email: email.trim(), password: password);
}
```

```dart
// File: lib/data/dtos/auth_dtos.dart
import '../../core/network/endpoint.dart';

class LoginRequestDto {
  const LoginRequestDto({required this.email, required this.password});

  final String email;
  final String password;

  Map<String, dynamic> toJson() => {'email': email, 'password': password};
}

class UserDto {
  const UserDto({required this.id, required this.firstName});

  factory UserDto.fromJson(Map<String, dynamic> json) =>
      UserDto(id: json['id'] as String, firstName: json['firstName'] as String);

  final String id;
  final String firstName;
}

class LoginResponseDto {
  const LoginResponseDto({required this.accessToken, required this.user});

  factory LoginResponseDto.fromJson(Map<String, dynamic> json) => LoginResponseDto(
        accessToken: json['accessToken'] as String,
        user: UserDto.fromJson(asJsonMap(json['user'])),
      );

  final String accessToken;
  final UserDto user;
}
```

```dart
// File: lib/data/mappers/user_mapper.dart
import '../../domain/entities/user.dart';
import '../dtos/auth_dtos.dart';

extension UserDtoMapper on UserDto {
  User toDomain() => User(id: id, firstName: firstName);
}
```

```dart
// File: lib/data/datasources/remote/auth_remote_data_source.dart
import '../../../core/network/api_client.dart';
import '../../../core/network/endpoint.dart';
import '../../dtos/auth_dtos.dart';

abstract final class AuthEndpoints {
  static Endpoint<LoginResponseDto> login(LoginRequestDto body) => Endpoint(
        path: 'auth/login',
        method: HttpMethod.post,
        body: body,
        requiresAuth: false,
        mockFile: 'auth_login',
        decode: (json) => LoginResponseDto.fromJson(asJsonMap(json)),
      );
}

class AuthRemoteDataSource {
  const AuthRemoteDataSource(this._client);

  final ApiClient _client;

  /// Throws ApiException.
  Future<LoginResponseDto> login(LoginRequestDto body) => _client.send(AuthEndpoints.login(body));
}
```

```dart
// File: lib/data/repositories/auth_repository_impl.dart
import '../../core/network/api_exception.dart';
import '../../core/storage/token_store.dart';
import '../../domain/entities/user.dart';
import '../../domain/errors/domain_exception.dart';
import '../../domain/repositories/auth_repository.dart';
import '../datasources/remote/auth_remote_data_source.dart';
import '../dtos/auth_dtos.dart';
import '../mappers/user_mapper.dart';

class AuthRepositoryImpl implements AuthRepository {
  AuthRepositoryImpl({required AuthRemoteDataSource remote, required TokenStore tokenStore})
      : _remote = remote,
        _tokenStore = tokenStore;

  final AuthRemoteDataSource _remote;
  final TokenStore _tokenStore;

  @override
  Future<User> login({required String email, required String password}) async {
    try {
      final response = await _remote.login(LoginRequestDto(email: email, password: password));
      await _tokenStore.writeAccessToken(response.accessToken);
      return response.user.toDomain();
    } on ApiException catch (error) {
      throw DomainException(
        error.message,
        code: error.code,
        isUnauthorized: error.kind == ApiErrorKind.unauthorized,
      );
    }
  }
}
```

```dart
// File: lib/di/app_container.dart
import 'package:flutter/foundation.dart';

import '../core/config/launch_options.dart';
import '../core/network/api_client.dart';
import '../core/network/app_environment.dart';
import '../core/network/mock_api_client.dart';
import '../core/storage/token_store.dart';
import '../data/datasources/remote/auth_remote_data_source.dart';
import '../data/repositories/auth_repository_impl.dart';
import '../design_system/theme_controller.dart';
import '../domain/entities/user.dart';
import '../domain/repositories/auth_repository.dart';
import '../domain/usecases/login_use_case.dart';
import '../presentation/home/bloc/home_cubit.dart';
import '../presentation/login/bloc/login_bloc.dart';

class AppContainer {
  AppContainer({required TokenStore tokenStore, required ApiClient apiClient, required this.themeController})
      : _authRepository = AuthRepositoryImpl(
          remote: AuthRemoteDataSource(apiClient),
          tokenStore: tokenStore,
        );

  static Future<AppContainer> create({AppEnvironment? environment}) async {
    final tokenStore = LaunchOptions.isUiTesting ? InMemoryTokenStore() : SecureTokenStore();
    final themeController =
        LaunchOptions.isUiTesting ? ThemeController.inMemory() : await ThemeController.load();
    return AppContainer(
      tokenStore: tokenStore,
      apiClient: (environment ?? AppEnvironment.current).makeClient(tokenStore),
      themeController: themeController,
    );
  }

  @visibleForTesting
  factory AppContainer.test({Map<String, String> scenarios = const {}, Duration latency = Duration.zero}) {
    return AppContainer(
      tokenStore: InMemoryTokenStore(),
      apiClient: MockApiClient(latency: latency, scenarios: scenarios),
      themeController: ThemeController.inMemory(),
    );
  }

  final ThemeController themeController;

  // Repositories (one instance each)
  final AuthRepository _authRepository;

  // Use cases
  LoginUseCase get loginUseCase => LoginUseCase(_authRepository);

  // Presentation (a new bloc per screen instance)
  LoginBloc makeLoginBloc() => LoginBloc(loginUseCase: loginUseCase);
  HomeCubit makeHomeCubit(User user) => HomeCubit(user: user);
}
```

```dart
// File: lib/presentation/login/bloc/login_event.dart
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
// File: lib/presentation/login/bloc/login_state.dart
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
// File: lib/presentation/login/bloc/login_bloc.dart
import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../core/utils/validators.dart';
import '../../../domain/entities/user.dart';
import '../../../domain/errors/domain_exception.dart';
import '../../../domain/usecases/login_use_case.dart';

part 'login_event.dart';
part 'login_state.dart';

class LoginBloc extends Bloc<LoginEvent, LoginState> {
  LoginBloc({required LoginUseCase loginUseCase})
      : _loginUseCase = loginUseCase,
        super(const LoginState()) {
    on<LoginEmailChanged>((event, emit) => emit(state.copyWith(email: event.email)));
    on<LoginPasswordChanged>((event, emit) => emit(state.copyWith(password: event.password)));
    on<LoginSubmitted>(_onSubmitted);
  }

  final LoginUseCase _loginUseCase;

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
      final user = await _loginUseCase(email: state.email, password: state.password);
      emit(state.copyWith(status: LoginStatus.success, user: () => user));
    } on DomainException catch (error) {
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

(`Validators` lives in `core/utils` and is pure Dart, so presentation may use it; move it to
`domain/` if validation rules are business rules in your project.)

```dart
// File: lib/presentation/login/view/login_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';

import '../../../app/routes.dart';
import '../../../design_system/components/app_text_field.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../bloc/login_bloc.dart';

/// The router passes a bloc made by AppContainer; this widget owns and closes it.
class LoginScreen extends StatelessWidget {
  const LoginScreen({super.key, required this.createBloc});

  final LoginBloc Function() createBloc;

  @override
  Widget build(BuildContext context) {
    return BlocProvider(create: (_) => createBloc(), child: const LoginView());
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
// File: lib/presentation/home/bloc/home_cubit.dart
import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../domain/entities/user.dart';

final class HomeState extends Equatable {
  const HomeState({required this.user});

  final User user;

  String get greeting => 'Hi, ${user.firstName}';

  @override
  List<Object?> get props => [user];
}

class HomeCubit extends Cubit<HomeState> {
  HomeCubit({required User user}) : super(HomeState(user: user));
}
```

```dart
// File: lib/presentation/home/view/home_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../design_system/components/app_bottom_sheet.dart';
import '../../../design_system/components/primary_button.dart';
import '../../../design_system/components/test_id.dart';
import '../../../design_system/tokens/app_colors.dart';
import '../../../design_system/tokens/app_dimensions.dart';
import '../../../design_system/tokens/app_text_styles.dart';
import '../bloc/home_cubit.dart';
import '../widgets/transfer_sheet.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.createCubit});

  final HomeCubit Function() createCubit;

  @override
  Widget build(BuildContext context) {
    return BlocProvider(create: (_) => createCubit(), child: const HomeView());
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
// File: lib/presentation/home/widgets/transfer_sheet.dart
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
import '../di/app_container.dart';
import '../domain/entities/user.dart';
import '../presentation/home/view/home_screen.dart';
import '../presentation/login/view/login_screen.dart';
import 'routes.dart';

GoRouter createRouter(AppContainer container, {String? initialLocation}) {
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
      GoRoute(
        path: AppRoutes.login,
        builder: (context, state) => LoginScreen(createBloc: container.makeLoginBloc),
      ),
      GoRoute(
        path: AppRoutes.home,
        builder: (context, state) {
          final extra = state.extra;
          final user = extra is User ? extra : User.sample;
          return HomeScreen(createCubit: () => container.makeHomeCubit(user));
        },
      ),
    ],
  );
}
```

```dart
// File: lib/app/app.dart
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../di/app_container.dart';
import 'app_shell.dart';
import 'router.dart';

class App extends StatefulWidget {
  const App({super.key, required this.container, this.initialLocation});

  final AppContainer container;
  final String? initialLocation;

  @override
  State<App> createState() => _AppState();
}

class _AppState extends State<App> {
  late final GoRouter _router = createRouter(widget.container, initialLocation: widget.initialLocation);

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) =>
      AppShell(router: _router, themeController: widget.container.themeController);
}
```

```dart
// File: lib/main.dart
import 'package:flutter/widgets.dart';

import 'app/app.dart';
import 'di/app_container.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final container = await AppContainer.create();
  runApp(App(container: container));
}
```

## Tests

```dart
// File: test/domain/login_use_case_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/domain/entities/user.dart';
import 'package:shop_app/domain/repositories/auth_repository.dart';
import 'package:shop_app/domain/usecases/login_use_case.dart';

class FakeAuthRepository implements AuthRepository {
  final List<({String email, String password})> calls = [];

  @override
  Future<User> login({required String email, required String password}) async {
    calls.add((email: email, password: password));
    return User.sample;
  }
}

void main() {
  test('login use case trims the email before calling the repository', () async {
    final repository = FakeAuthRepository();
    final user = await LoginUseCase(repository)(email: '  priya@example.com ', password: 'password123');

    expect(user, User.sample);
    expect(repository.calls.single.email, 'priya@example.com');
  });
}
```

```dart
// File: test/data/user_mapper_test.dart
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/core/network/endpoint.dart';
import 'package:shop_app/data/dtos/auth_dtos.dart';
import 'package:shop_app/data/mappers/user_mapper.dart';
import 'package:shop_app/domain/entities/user.dart';

void main() {
  test('login response JSON maps to the domain user', () {
    final json = jsonDecode('{"accessToken":"t","user":{"id":"u_1","firstName":"Priya"}}');
    final dto = LoginResponseDto.fromJson(asJsonMap(json));

    expect(dto.user.toDomain(), User.sample);
  });
}
```

```dart
// File: test/data/auth_repository_impl_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/core/network/mock_api_client.dart';
import 'package:shop_app/core/storage/token_store.dart';
import 'package:shop_app/data/datasources/remote/auth_remote_data_source.dart';
import 'package:shop_app/data/repositories/auth_repository_impl.dart';
import 'package:shop_app/domain/errors/domain_exception.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized(); // rootBundle

  AuthRepositoryImpl repository(Map<String, String> scenarios, TokenStore tokens) => AuthRepositoryImpl(
        remote: AuthRemoteDataSource(MockApiClient(latency: Duration.zero, scenarios: scenarios)),
        tokenStore: tokens,
      );

  test('mock login returns Priya and stores the token', () async {
    final tokens = InMemoryTokenStore();
    final user = await repository(const {}, tokens).login(email: 'a@b.co', password: 'x');

    expect(user.firstName, 'Priya');
    expect(await tokens.readAccessToken(), 'mock-token');
  });

  test('invalid_credentials scenario becomes a DomainException with the server message', () async {
    await expectLater(
      repository(const {'auth_login': 'invalid_credentials'}, InMemoryTokenStore())
          .login(email: 'a@b.co', password: 'x'),
      throwsA(const DomainException('Email or password is incorrect', code: 'INVALID_CREDENTIALS')),
    );
  });
}
```

```dart
// File: test/presentation/login/login_bloc_test.dart
import 'package:bloc_test/bloc_test.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shop_app/domain/entities/user.dart';
import 'package:shop_app/domain/errors/domain_exception.dart';
import 'package:shop_app/domain/usecases/login_use_case.dart';
import 'package:shop_app/presentation/login/bloc/login_bloc.dart';

class MockLoginUseCase extends Mock implements LoginUseCase {}

void main() {
  late MockLoginUseCase useCase;

  setUp(() => useCase = MockLoginUseCase());

  void stub(Future<User> Function() answer) {
    when(() => useCase(email: any(named: 'email'), password: any(named: 'password')))
        .thenAnswer((_) => answer());
  }

  // US-01 AC2
  blocTest<LoginBloc, LoginState>(
    'empty email shows an error and skips the use case',
    build: () => LoginBloc(loginUseCase: useCase),
    seed: () => const LoginState(password: 'password123'),
    act: (bloc) => bloc.add(const LoginSubmitted()),
    expect: () => [const LoginState(password: 'password123', emailError: 'Please enter your email')],
    verify: (_) => verifyNever(() => useCase(email: any(named: 'email'), password: any(named: 'password'))),
  );

  // US-01 AC1
  blocTest<LoginBloc, LoginState>(
    'valid credentials emit loading then success',
    setUp: () => stub(() async => User.sample),
    build: () => LoginBloc(loginUseCase: useCase),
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

  // US-01 AC3
  blocTest<LoginBloc, LoginState>(
    'wrong credentials show the server message and clear the password',
    setUp: () => stub(() async => throw const DomainException('Email or password is incorrect')),
    build: () => LoginBloc(loginUseCase: useCase),
    seed: () => const LoginState(email: 'priya@example.com', password: 'wrongpass1'),
    act: (bloc) => bloc.add(const LoginSubmitted()),
    skip: 1,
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

Mocking a class with `call` works with mocktail: `useCase(...)` is `useCase.call(...)`.

```dart
// File: test/presentation/login/login_flow_widget_test.dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shop_app/app/app.dart';
import 'package:shop_app/di/app_container.dart';

void main() {
  Future<void> logIn(WidgetTester tester, {required String password}) async {
    await tester.enterText(find.byKey(const Key('login.email')), 'priya@example.com');
    await tester.enterText(find.byKey(const Key('login.password')), password);
    await tester.tap(find.byKey(const Key('login.submit')));
    await tester.pumpAndSettle();
  }

  // US-01 AC1
  testWidgets('valid login shows the Home greeting', (tester) async {
    await tester.pumpWidget(App(container: AppContainer.test()));
    await tester.pumpAndSettle();
    await logIn(tester, password: 'password123');

    expect(tester.widget<Text>(find.byKey(const Key('home.greeting'))).data, 'Hi, Priya');
  });

  // US-01 AC3
  testWidgets('wrong credentials show the server message', (tester) async {
    await tester.pumpWidget(
      App(container: AppContainer.test(scenarios: const {'auth_login': 'invalid_credentials'})),
    );
    await tester.pumpAndSettle();
    await logIn(tester, password: 'wrongpass1');

    expect(tester.widget<Text>(find.byKey(const Key('login.formError'))).data, 'Email or password is incorrect');
  });

  // US-02 AC1
  testWidgets('Transfer opens the bottom sheet', (tester) async {
    await tester.pumpWidget(App(container: AppContainer.test(), initialLocation: '/home'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('home.transfer')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('transfer.sheet')), findsOneWidget);
  });
}
```

As an integration test: copy to `integration_test/login_flow_test.dart`, call
`IntegrationTestWidgetsFlutterBinding.ensureInitialized();` first in `main`, and use
`AppContainer.test(latency: const Duration(milliseconds: 400))`.

## Common mistakes

- `fromJson` on domain entities "to save time". DTOs and entities diverge as soon as the API
  changes; keep both and a mapper.
- Blocs calling repositories directly. Go through a use case, even a thin one.
- Domain or presentation importing `core/network` (`ApiException`, `Endpoint`). Map errors to
  `DomainException` in the repository.
- Building repositories inside route builders (a new instance per navigation, state lost). The
  container creates them once; only blocs are created per screen.
- A service locator (`get_it`) called from widgets and blocs: hidden dependencies, harder tests.
  If the existing project uses one, keep it, but resolve only in `di/` and route builders.
- `BlocProvider(create: (_) => container.makeLoginBloc())` placed above `MaterialApp`: the
  bloc outlives the screen. Create screen blocs in the screen.
