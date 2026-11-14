# Clean Architecture (React Native)

> Templates written without a build; verified on first project build (v2.0.0).
> Presentation uses view-model hooks (as in `mvvm-hooks.md`) over use cases. No state library.

```
ShopApp/
├── App.tsx                          re-exports src/app/App
├── src/
│   ├── app/                         App.tsx, AppProviders.tsx, config.ts, launchOptions.ts
│   ├── di/                          container.ts (composition root), ContainerContext.tsx
│   ├── domain/                      pure TypeScript, no React, no React Native
│   │   ├── entities/                User.ts
│   │   ├── errors/                  DomainError.ts
│   │   ├── repositories/            AuthRepository.ts (interfaces)
│   │   └── usecases/                LoginUseCase.ts (interface + implementation)
│   ├── data/
│   │   ├── dtos/                    authDtos.ts (mirror the API JSON + shape checks)
│   │   ├── mappers/                 userMapper.ts (DTO → entity)
│   │   ├── remote/                  authEndpoints.ts (Endpoint definitions)
│   │   └── repositories/            DefaultAuthRepository.ts
│   ├── presentation/<feature>/      screens/, viewmodels/, components/
│   ├── navigation/                  types.ts, RootNavigator.tsx, startRoute.ts
│   ├── core/network/ core/storage/ core/utils/   infrastructure used by data/
│   ├── design-system/theme/ design-system/components/
│   └── mockdata/
├── __tests__/domain/ __tests__/data/ __tests__/presentation/
└── e2e/                             Maestro flows
```

The shared `src/core/network/services/authService.ts` and `src/app/dependencies.ts` from
`shared-foundation.md` are **not** used here; `data/` and `di/` replace them. Change the `User`
import in `navigation/types.ts` and `navigation/startRoute.ts` to `@/domain/entities/User`, the
screen imports in `RootNavigator.tsx` to `@/presentation/...`, and the endpoint import in
`__tests__/core/mockDataContract.test.ts` to `@/data/remote/authEndpoints`.

## Dependency rule

```
presentation ──▶ domain ◀── data ──▶ core/network, core/storage
        ▲                     ▲
        └──────── di ─────────┘   (di is the only module that imports concrete data classes)
```

- **domain** imports nothing from `react`, `react-native`, `data`, `presentation` or `core`.
  Entities are plain types; use cases and repository interfaces are plain TypeScript.
- **data** implements the repository interfaces. DTOs mirror the API JSON exactly (API report or
  proposed spec); mappers turn DTOs into entities; repositories map `ApiError` into `DomainError`
  so presentation never sees transport types.
- **presentation** view-model hooks depend on **use-case interfaces** only, received as parameters.
- **di/container.ts** builds token store, API client, repositories and use cases once.
- Unit-test seams: use cases (fake repository), view models (fake use case), mappers (fixture JSON
  → entity), repositories (`MockApiClient` with the real mock files).

## Example: Login → Home

```ts
// File: src/domain/entities/User.ts
export interface User {
  id: string;
  firstName: string;
}
```

```ts
// File: src/domain/errors/DomainError.ts
export type DomainErrorCode = 'invalidCredentials' | 'sessionExpired' | 'network' | 'unknown';

/** What presentation can tell apart. `message` is user-facing copy (from the API or the design). */
export class DomainError extends Error {
  readonly code: DomainErrorCode;

  constructor(code: DomainErrorCode, message: string) {
    super(message);
    this.name = 'DomainError';
    this.code = code;
    Object.setPrototypeOf(this, DomainError.prototype);
  }
}

export function isDomainError(error: unknown): error is DomainError {
  return (
    error instanceof DomainError ||
    (typeof error === 'object' && error !== null && (error as { name?: unknown }).name === 'DomainError')
  );
}

export function domainMessage(error: unknown): string {
  return isDomainError(error) ? error.message : 'Something went wrong. Please try again.';
}
```

```ts
// File: src/domain/repositories/AuthRepository.ts
import type { User } from '../entities/User';

export interface AuthRepository {
  login(email: string, password: string): Promise<User>;
}
```

```ts
// File: src/domain/usecases/LoginUseCase.ts
import type { User } from '../entities/User';
import type { AuthRepository } from '../repositories/AuthRepository';

export interface LoginUseCase {
  execute(email: string, password: string): Promise<User>;
}

export class DefaultLoginUseCase implements LoginUseCase {
  private readonly repository: AuthRepository;

  constructor(repository: AuthRepository) {
    this.repository = repository;
  }

  execute(email: string, password: string): Promise<User> {
    return this.repository.login(email.trim(), password);
  }
}
```

```ts
// File: src/data/dtos/authDtos.ts
import { isRecord } from '@/core/network/ApiClient';

export interface LoginRequestDTO {
  email: string;
  password: string;
}

export interface UserDTO {
  id: string;
  firstName: string;
}

export interface LoginResponseDTO {
  accessToken: string;
  user: UserDTO;
}

export function parseLoginResponseDTO(json: unknown): LoginResponseDTO {
  if (
    isRecord(json) &&
    typeof json.accessToken === 'string' &&
    isRecord(json.user) &&
    typeof json.user.id === 'string' &&
    typeof json.user.firstName === 'string'
  ) {
    return { accessToken: json.accessToken, user: { id: json.user.id, firstName: json.user.firstName } };
  }
  throw new Error('LoginResponseDTO has an unexpected shape');
}
```

```ts
// File: src/data/mappers/userMapper.ts
import type { User } from '@/domain/entities/User';
import type { UserDTO } from '../dtos/authDtos';

export function toUser(dto: UserDTO): User {
  return { id: dto.id, firstName: dto.firstName };
}
```

```ts
// File: src/data/remote/authEndpoints.ts
import type { Endpoint } from '@/core/network/Endpoint';
import { parseLoginResponseDTO, type LoginRequestDTO, type LoginResponseDTO } from '../dtos/authDtos';

export const AuthEndpoints = {
  login: (body: LoginRequestDTO): Endpoint<LoginResponseDTO> => ({
    path: 'auth/login',
    method: 'POST',
    body,
    requiresAuth: false,
    mockFile: 'auth_login',
    parse: parseLoginResponseDTO,
  }),
};
```

```ts
// File: src/data/repositories/DefaultAuthRepository.ts
import type { ApiClient } from '@/core/network/ApiClient';
import { isApiError } from '@/core/network/ApiError';
import type { TokenStore } from '@/core/storage/TokenStore';
import type { User } from '@/domain/entities/User';
import { DomainError } from '@/domain/errors/DomainError';
import type { AuthRepository } from '@/domain/repositories/AuthRepository';
import { toUser } from '../mappers/userMapper';
import { AuthEndpoints } from '../remote/authEndpoints';

export class DefaultAuthRepository implements AuthRepository {
  private readonly client: ApiClient;
  private readonly tokenStore: TokenStore;

  constructor(client: ApiClient, tokenStore: TokenStore) {
    this.client = client;
    this.tokenStore = tokenStore;
  }

  async login(email: string, password: string): Promise<User> {
    try {
      const response = await this.client.send(AuthEndpoints.login({ email, password }));
      await this.tokenStore.setAccessToken(response.accessToken);
      return toUser(response.user);
    } catch (error) {
      throw toDomainError(error);
    }
  }
}

function toDomainError(error: unknown): DomainError {
  if (!isApiError(error)) return new DomainError('unknown', 'Something went wrong. Please try again.');
  switch (error.kind) {
    case 'http':
      return new DomainError(error.status === 401 ? 'invalidCredentials' : 'unknown', error.message);
    case 'unauthorized':
      return new DomainError('sessionExpired', error.message);
    case 'transport':
      return new DomainError('network', error.message);
    default:
      return new DomainError('unknown', error.message);
  }
}
```

```ts
// File: src/di/container.ts
import type { LaunchOptions } from '@/app/launchOptions';
import type { ApiClient } from '@/core/network/ApiClient';
import { makeApiClient, resolveEnvironment } from '@/core/network/AppEnvironment';
import { InMemoryTokenStore, KeychainTokenStore, type TokenStore } from '@/core/storage/TokenStore';
import { DefaultAuthRepository } from '@/data/repositories/DefaultAuthRepository';
import type { AuthRepository } from '@/domain/repositories/AuthRepository';
import { DefaultLoginUseCase, type LoginUseCase } from '@/domain/usecases/LoginUseCase';

/** Composition root. The only module that knows concrete data classes. */
export interface Container {
  launch: LaunchOptions;
  loginUseCase: LoginUseCase;
}

export interface ContainerOverrides {
  tokenStore?: TokenStore;
  apiClient?: ApiClient;
  authRepository?: AuthRepository;
}

export function createContainer(launch: LaunchOptions, overrides: ContainerOverrides = {}): Container {
  const tokenStore = overrides.tokenStore ?? (launch.uiTesting ? new InMemoryTokenStore() : new KeychainTokenStore());
  const apiClient = overrides.apiClient ?? makeApiClient(resolveEnvironment(launch), tokenStore, launch);

  // Repositories
  const authRepository = overrides.authRepository ?? new DefaultAuthRepository(apiClient, tokenStore);

  // Use cases
  return {
    launch,
    loginUseCase: new DefaultLoginUseCase(authRepository),
  };
}
```

```tsx
// File: src/di/ContainerContext.tsx
import React, { createContext, useContext, type PropsWithChildren } from 'react';
import type { Container } from './container';

const ContainerContext = createContext<Container | null>(null);

export function ContainerProvider({ value, children }: PropsWithChildren<{ value: Container }>) {
  return <ContainerContext.Provider value={value}>{children}</ContainerContext.Provider>;
}

export function useContainer(): Container {
  const container = useContext(ContainerContext);
  if (!container) throw new Error('useContainer must be used inside ContainerProvider');
  return container;
}
```

```tsx
// File: src/app/AppProviders.tsx
import React, { useState, type PropsWithChildren } from 'react';
import { createContainer } from '@/di/container';
import { ContainerProvider } from '@/di/ContainerContext';
import type { LaunchOptions } from './launchOptions';

export function AppProviders({ launch, children }: PropsWithChildren<{ launch: LaunchOptions }>) {
  const [container] = useState(() => createContainer(launch));
  return <ContainerProvider value={container}>{children}</ContainerProvider>;
}
```

```ts
// File: src/presentation/login/viewmodels/useLoginViewModel.ts
import { useCallback, useRef, useState } from 'react';
import { validateEmail, validatePassword } from '@/core/utils/validators';
import type { User } from '@/domain/entities/User';
import { domainMessage } from '@/domain/errors/DomainError';
import type { LoginUseCase } from '@/domain/usecases/LoginUseCase';

export interface LoginViewModelDeps {
  loginUseCase: LoginUseCase;
  onLoggedIn: (user: User) => void;
}

export interface LoginViewModel {
  email: string;
  password: string;
  emailError: string | null;
  passwordError: string | null;
  formError: string | null;
  isLoading: boolean;
  setEmail: (email: string) => void;
  setPassword: (password: string) => void;
  submit: () => Promise<void>;
}

export function useLoginViewModel({ loginUseCase, onLoggedIn }: LoginViewModelDeps): LoginViewModel {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const inFlight = useRef(false);

  const submit = useCallback(async () => {
    if (inFlight.current) return;
    const nextEmailError = validateEmail(email);
    const nextPasswordError = validatePassword(password);
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    setFormError(null);
    if (nextEmailError || nextPasswordError) return;

    inFlight.current = true;
    setIsLoading(true);
    try {
      onLoggedIn(await loginUseCase.execute(email, password));
    } catch (error) {
      setFormError(domainMessage(error));
      setPassword('');
    } finally {
      inFlight.current = false;
      setIsLoading(false);
    }
  }, [loginUseCase, email, password, onLoggedIn]);

  return { email, password, emailError, passwordError, formError, isLoading, setEmail, setPassword, submit };
}
```

```tsx
// File: src/presentation/login/screens/LoginScreen.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText } from '@/design-system/components/AppText';
import { AppTextField } from '@/design-system/components/AppTextField';
import { PrimaryButton } from '@/design-system/components/PrimaryButton';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';
import { useContainer } from '@/di/ContainerContext';
import type { User } from '@/domain/entities/User';
import type { RootStackParamList } from '@/navigation/types';
import { useLoginViewModel } from '../viewmodels/useLoginViewModel';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

export function LoginScreen({ navigation }: Props) {
  const { loginUseCase } = useContainer();
  const onLoggedIn = useCallback((user: User) => navigation.replace('Home', { user }), [navigation]);
  const viewModel = useLoginViewModel({ loginUseCase, onLoggedIn });
  const styles = useThemedStyles(makeStyles);

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <AppText variant="title1" accessibilityRole="header">
            Welcome back
          </AppText>
          <AppTextField
            label="Email"
            value={viewModel.email}
            onChangeText={viewModel.setEmail}
            error={viewModel.emailError}
            keyboardType="email-address"
            textContentType="emailAddress"
            autoComplete="email"
            testID="login.email"
          />
          <AppTextField
            label="Password"
            value={viewModel.password}
            onChangeText={viewModel.setPassword}
            error={viewModel.passwordError}
            secure
            textContentType="password"
            testID="login.password"
          />
          {viewModel.formError ? (
            <AppText variant="caption" color="error" testID="login.formError">
              {viewModel.formError}
            </AppText>
          ) : null}
          <PrimaryButton
            title="Log in"
            loading={viewModel.isLoading}
            onPress={() => {
              void viewModel.submit();
            }}
            testID="login.submit"
          />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const makeStyles = (theme: AppTheme) =>
  StyleSheet.create({
    safe: { flex: 1, backgroundColor: theme.colors.background },
    flex: { flex: 1 },
    content: { padding: theme.spacing.l, gap: theme.spacing.l },
  });
```

```ts
// File: src/presentation/home/viewmodels/useHomeViewModel.ts
import { useMemo } from 'react';
import type { User } from '@/domain/entities/User';

export function useHomeViewModel(user: User): { greeting: string } {
  return useMemo(() => ({ greeting: `Hi, ${user.firstName}` }), [user.firstName]);
}
```

```tsx
// File: src/presentation/home/screens/HomeScreen.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import React from 'react';
import { StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText } from '@/design-system/components/AppText';
import { PrimaryButton } from '@/design-system/components/PrimaryButton';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';
import type { RootStackParamList } from '@/navigation/types';
import { useHomeViewModel } from '../viewmodels/useHomeViewModel';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

export function HomeScreen({ route, navigation }: Props) {
  const { greeting } = useHomeViewModel(route.params.user);
  const styles = useThemedStyles(makeStyles);
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <AppText variant="title1" testID="home.greeting" accessibilityRole="header">
        {greeting}
      </AppText>
      <PrimaryButton title="Transfer" onPress={() => navigation.navigate('Transfer')} testID="home.transfer" />
    </SafeAreaView>
  );
}

const makeStyles = (theme: AppTheme) =>
  StyleSheet.create({
    safe: { flex: 1, padding: theme.spacing.l, gap: theme.spacing.m, backgroundColor: theme.colors.background },
  });
```

`TransferSheet.tsx` (from `shared-foundation.md`) lives in `src/presentation/home/screens/`.

## Unit tests (jest + RNTL, fakes)

```ts
// File: __tests__/doubles/FakeAuthRepository.ts
import type { User } from '@/domain/entities/User';
import type { AuthRepository } from '@/domain/repositories/AuthRepository';
import type { LoginUseCase } from '@/domain/usecases/LoginUseCase';

export const PRIYA: User = { id: 'u_1', firstName: 'Priya' };

export class FakeAuthRepository implements AuthRepository {
  readonly calls: Array<{ email: string; password: string }> = [];
  constructor(private readonly outcome: () => Promise<User> = async () => PRIYA) {}
  async login(email: string, password: string): Promise<User> {
    this.calls.push({ email, password });
    return this.outcome();
  }
}

export class FakeLoginUseCase implements LoginUseCase {
  readonly calls: Array<{ email: string; password: string }> = [];
  constructor(private readonly outcome: () => Promise<User> = async () => PRIYA) {}
  async execute(email: string, password: string): Promise<User> {
    this.calls.push({ email, password });
    return this.outcome();
  }
}
```

```ts
// File: __tests__/domain/LoginUseCase.test.ts
import { DefaultLoginUseCase } from '@/domain/usecases/LoginUseCase';
import { FakeAuthRepository, PRIYA } from '../doubles/FakeAuthRepository';

it('trims the email before calling the repository', async () => {
  const repository = new FakeAuthRepository();
  const useCase = new DefaultLoginUseCase(repository);

  await expect(useCase.execute('  priya@example.com ', 'password123')).resolves.toEqual(PRIYA);
  expect(repository.calls).toEqual([{ email: 'priya@example.com', password: 'password123' }]);
});
```

```ts
// File: __tests__/data/DefaultAuthRepository.test.ts
import { MockApiClient } from '@/core/network/MockApiClient';
import { InMemoryTokenStore } from '@/core/storage/TokenStore';
import { DefaultAuthRepository } from '@/data/repositories/DefaultAuthRepository';

describe('DefaultAuthRepository with the real mock files', () => {
  it('maps the DTO and stores the token', async () => {
    const tokens = new InMemoryTokenStore();
    const repository = new DefaultAuthRepository(new MockApiClient({ latencyMs: 0 }), tokens);

    await expect(repository.login('priya@example.com', 'password123')).resolves.toEqual({ id: 'u_1', firstName: 'Priya' });
    await expect(tokens.getAccessToken()).resolves.toBe('mock-token');
  });

  it('turns the invalid_credentials scenario into a domain error with the server copy', async () => {
    const client = new MockApiClient({ latencyMs: 0, scenarios: { auth_login: 'invalid_credentials' } });
    const repository = new DefaultAuthRepository(client, new InMemoryTokenStore());

    await expect(repository.login('priya@example.com', 'wrongpass1')).rejects.toMatchObject({
      name: 'DomainError',
      code: 'invalidCredentials',
      message: 'Email or password is incorrect',
    });
  });
});
```

```ts
// File: __tests__/presentation/login/useLoginViewModel.test.ts
import { act, renderHook } from '@testing-library/react-native';
import { DomainError } from '@/domain/errors/DomainError';
import { useLoginViewModel } from '@/presentation/login/viewmodels/useLoginViewModel';
import { FakeLoginUseCase, PRIYA } from '../../doubles/FakeAuthRepository';

function setup(useCase: FakeLoginUseCase) {
  const onLoggedIn = jest.fn();
  const hook = renderHook(() => useLoginViewModel({ loginUseCase: useCase, onLoggedIn }));
  return { ...hook, onLoggedIn };
}

describe('useLoginViewModel', () => {
  // US-01 AC2
  it('rejects an empty email without calling the use case', async () => {
    const useCase = new FakeLoginUseCase();
    const { result } = setup(useCase);
    act(() => result.current.setPassword('password123'));

    await act(() => result.current.submit());

    expect(result.current.emailError).toBe('Please enter your email');
    expect(useCase.calls).toHaveLength(0);
  });

  // US-01 AC3
  it('shows the domain error message and clears the password', async () => {
    const { result } = setup(
      new FakeLoginUseCase(async () => {
        throw new DomainError('invalidCredentials', 'Email or password is incorrect');
      }),
    );
    act(() => {
      result.current.setEmail('priya@example.com');
      result.current.setPassword('wrongpass1');
    });

    await act(() => result.current.submit());

    expect(result.current.formError).toBe('Email or password is incorrect');
    expect(result.current.password).toBe('');
  });

  // US-01 AC1
  it('reports the signed-in user', async () => {
    const { result, onLoggedIn } = setup(new FakeLoginUseCase());
    act(() => {
      result.current.setEmail('priya@example.com');
      result.current.setPassword('password123');
    });

    await act(() => result.current.submit());

    expect(onLoggedIn).toHaveBeenCalledWith(PRIYA);
  });
});
```

## E2E (Maestro, testIDs)

```yaml
# File: e2e/login_valid.yaml
# US-01 AC1: valid login shows the Home greeting
appId: com.example.shop
---
- launchApp:
    clearState: true
    arguments:
      use-mock-api: "true"
      ui-testing: "true"
- tapOn:
    id: "login.email"
- inputText: "priya@example.com"
- tapOn:
    id: "login.password"
- inputText: "password123"
- tapOn:
    id: "login.submit"
- assertVisible:
    id: "home.greeting"
    text: "Hi, Priya"
```

```yaml
# File: e2e/login_invalid_credentials.yaml
# US-01 AC3: wrong credentials show the server message (mock scenario)
appId: com.example.shop
---
- launchApp:
    clearState: true
    arguments:
      use-mock-api: "true"
      ui-testing: "true"
      mock-scenario: "auth_login=invalid_credentials"
- tapOn:
    id: "login.email"
- inputText: "priya@example.com"
- tapOn:
    id: "login.password"
- inputText: "wrongpass1"
- tapOn:
    id: "login.submit"
- assertVisible:
    id: "login.formError"
    text: "Email or password is incorrect"
```

## Common mistakes

- Returning DTOs from repositories "to save time". DTOs and entities diverge as soon as the API
  changes; map in `data/mappers`.
- View models importing repositories or `DefaultLoginUseCase`. Depend on the use-case interface,
  receive it as a parameter.
- Domain importing `ApiError`, `Endpoint`, `react` or `react-native`. Map transport errors to
  `DomainError` in the repository; keep domain runnable in plain Node.
- Creating repositories inside screens or hooks. Only `di/container.ts` constructs data classes.
- Skipping the use case for "simple" calls. Keep the layer, even when it only forwards.
