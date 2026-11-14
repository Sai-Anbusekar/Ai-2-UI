# MVVM with view-model hooks (React Native)

> Templates written without a build; verified on first project build (v2.0.0).
> No state library: React state + custom hooks. The closest match to the SwiftUI MVVM reference.

```
ShopApp/
├── App.tsx                          re-exports src/app/App
├── src/
│   ├── app/                         App.tsx, AppProviders.tsx, DependenciesContext.tsx,
│   │                                dependencies.ts, config.ts, launchOptions.ts
│   ├── core/network/ core/network/services/ core/storage/ core/utils/
│   ├── design-system/theme/ design-system/components/
│   ├── navigation/                  types.ts, RootNavigator.tsx, startRoute.ts
│   ├── features/<feature>/
│   │   ├── screens/                 <Feature>Screen.tsx (view)
│   │   ├── components/              feature-only components
│   │   ├── viewmodels/              use<Feature>ViewModel.ts
│   │   └── models/                  feature value types
│   └── mockdata/
├── __tests__/features/<feature>/    view-model hook tests (renderHook) + screen tests
└── e2e/                             Maestro flows
```

## Rules

- **View** (`<Feature>Screen.tsx`): layout, bindings, `testID`s. It gets its dependencies from
  `useDependencies()`, calls `use<Feature>ViewModel(deps)`, and navigates when the view model
  reports an outcome (callback). No validation, no service calls, no `fetch`.
- **View model** (`use<Feature>ViewModel`): a custom hook that owns screen state (inputs, errors,
  loading, loaded data) and exposes intents (`submit`, `retry`, `select`). Dependencies are
  **parameters**, typed as interfaces (`AuthService`), so tests pass fakes. It never imports
  React Navigation, never reads context itself (the screen passes deps in), never renders JSX.
- **Returned object**: plain state fields plus stable callbacks (`useCallback`). Derived values
  computed inline or with `useMemo`.
- **Async safety**: guard double submits with a ref; `try/catch/finally` around every await; no
  state left in `isLoading: true` after an error.
- **Shared state** across screens lives in a service or a small context (`SessionContext`), not in
  a giant `useAppViewModel`.
- Unit-test seams: view-model hooks with `renderHook` from `@testing-library/react-native` and fake
  services; screens with RNTL and a `DependenciesProvider` holding fakes.

## Example: Login → Home

Shared files (`ApiClient`, `AuthService`, `createAppDependencies`, tokens, components,
`RootNavigator`, `App.tsx`, `TransferSheet`) are in `shared-foundation.md`.

```tsx
// File: src/app/DependenciesContext.tsx
import React, { createContext, useContext, type PropsWithChildren } from 'react';
import type { AppDependencies } from './dependencies';

const DependenciesContext = createContext<AppDependencies | null>(null);

export function DependenciesProvider({ value, children }: PropsWithChildren<{ value: AppDependencies }>) {
  return <DependenciesContext.Provider value={value}>{children}</DependenciesContext.Provider>;
}

export function useDependencies(): AppDependencies {
  const dependencies = useContext(DependenciesContext);
  if (!dependencies) throw new Error('useDependencies must be used inside DependenciesProvider');
  return dependencies;
}
```

```tsx
// File: src/app/AppProviders.tsx
import React, { useState, type PropsWithChildren } from 'react';
import { createAppDependencies } from './dependencies';
import { DependenciesProvider } from './DependenciesContext';
import type { LaunchOptions } from './launchOptions';

export function AppProviders({ launch, children }: PropsWithChildren<{ launch: LaunchOptions }>) {
  const [dependencies] = useState(() => createAppDependencies(launch));
  return <DependenciesProvider value={dependencies}>{children}</DependenciesProvider>;
}
```

```ts
// File: src/features/login/viewmodels/useLoginViewModel.ts
import { useCallback, useRef, useState } from 'react';
import { userMessage } from '@/core/network/ApiError';
import type { AuthService, User } from '@/core/network/services/authService';
import { validateEmail, validatePassword } from '@/core/utils/validators';

export interface LoginViewModelDeps {
  authService: AuthService;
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

export function useLoginViewModel({ authService, onLoggedIn }: LoginViewModelDeps): LoginViewModel {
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
      const user = await authService.login(email, password);
      onLoggedIn(user);
    } catch (error) {
      setFormError(userMessage(error));
      setPassword('');
    } finally {
      inFlight.current = false;
      setIsLoading(false);
    }
  }, [authService, email, password, onLoggedIn]);

  return { email, password, emailError, passwordError, formError, isLoading, setEmail, setPassword, submit };
}
```

```tsx
// File: src/features/login/screens/LoginScreen.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useCallback } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useDependencies } from '@/app/DependenciesContext';
import type { User } from '@/core/network/services/authService';
import { AppText } from '@/design-system/components/AppText';
import { AppTextField } from '@/design-system/components/AppTextField';
import { PrimaryButton } from '@/design-system/components/PrimaryButton';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';
import type { RootStackParamList } from '@/navigation/types';
import { useLoginViewModel } from '../viewmodels/useLoginViewModel';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

export function LoginScreen({ navigation }: Props) {
  const { authService } = useDependencies();
  const onLoggedIn = useCallback((user: User) => navigation.replace('Home', { user }), [navigation]);
  const viewModel = useLoginViewModel({ authService, onLoggedIn });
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
// File: src/features/home/viewmodels/useHomeViewModel.ts
import { useMemo } from 'react';
import type { User } from '@/core/network/services/authService';

export interface HomeViewModel {
  greeting: string;
}

export function useHomeViewModel(user: User): HomeViewModel {
  return useMemo(() => ({ greeting: `Hi, ${user.firstName}` }), [user.firstName]);
}
```

```tsx
// File: src/features/home/screens/HomeScreen.tsx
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
  const viewModel = useHomeViewModel(route.params.user);
  const styles = useThemedStyles(makeStyles);
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <AppText variant="title1" testID="home.greeting" accessibilityRole="header">
        {viewModel.greeting}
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

## Unit tests (jest + RNTL, fake service)

`__tests__/doubles/FakeAuthService.ts` is the same as in `redux-toolkit.md`;
`__tests__/doubles/testDependencies.ts` the same as in `zustand.md`.

```ts
// File: __tests__/features/login/useLoginViewModel.test.ts
import { act, renderHook } from '@testing-library/react-native';
import { ApiError } from '@/core/network/ApiError';
import { useLoginViewModel } from '@/features/login/viewmodels/useLoginViewModel';
import { FakeAuthService, PRIYA } from '../../doubles/FakeAuthService';

function setup(service: FakeAuthService) {
  const onLoggedIn = jest.fn();
  const hook = renderHook(() => useLoginViewModel({ authService: service, onLoggedIn }));
  return { ...hook, onLoggedIn };
}

describe('useLoginViewModel', () => {
  // US-01 AC2: empty email shows an error and does not call the API
  it('rejects an empty email without calling the service', async () => {
    const service = FakeAuthService.succeeding();
    const { result, onLoggedIn } = setup(service);
    act(() => result.current.setPassword('password123'));

    await act(() => result.current.submit());

    expect(result.current.emailError).toBe('Please enter your email');
    expect(service.calls).toHaveLength(0);
    expect(onLoggedIn).not.toHaveBeenCalled();
  });

  // US-01 AC3: wrong credentials show the server message and clear the password
  it('shows the server message and clears the password', async () => {
    const { result } = setup(
      FakeAuthService.failing(new ApiError('http', { status: 401, message: 'Email or password is incorrect' })),
    );
    act(() => {
      result.current.setEmail('priya@example.com');
      result.current.setPassword('wrongpass1');
    });

    await act(() => result.current.submit());

    expect(result.current.formError).toBe('Email or password is incorrect');
    expect(result.current.password).toBe('');
    expect(result.current.isLoading).toBe(false);
  });

  // US-01 AC1
  it('reports the signed-in user', async () => {
    const { result, onLoggedIn } = setup(FakeAuthService.succeeding());
    act(() => {
      result.current.setEmail('priya@example.com');
      result.current.setPassword('password123');
    });

    await act(() => result.current.submit());

    expect(onLoggedIn).toHaveBeenCalledWith(PRIYA);
  });
});
```

```tsx
// File: __tests__/features/home/HomeScreen.test.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { fireEvent, screen } from '@testing-library/react-native';
import React from 'react';
import { HomeScreen } from '@/features/home/screens/HomeScreen';
import type { RootStackParamList } from '@/navigation/types';
import { PRIYA } from '../../doubles/FakeAuthService';
import { renderWithProviders } from '../../doubles/renderWithProviders';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

it('greets the user and opens the Transfer sheet', () => {
  const navigation = { navigate: jest.fn() } as unknown as Props['navigation'];
  const route = { key: 'Home-test', name: 'Home', params: { user: PRIYA } } as Props['route'];
  renderWithProviders(<HomeScreen navigation={navigation} route={route} />);

  expect(screen.getByTestId('home.greeting').props.children).toBe('Hi, Priya');
  fireEvent.press(screen.getByTestId('home.transfer'));
  expect(navigation.navigate).toHaveBeenCalledWith('Transfer');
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

- The view model calling `useDependencies()` or `useNavigation()` itself: it can no longer be
  tested with plain fakes. Pass dependencies and outcome callbacks in.
- An inline `onLoggedIn={user => …}` without `useCallback`: `submit` changes on every render and
  effects depending on it re-run. Memoise callbacks passed into view models.
- Effects that fetch without cancellation: guard with an `active` flag (or `AbortController`)
  in the effect cleanup so a fast back-navigation does not set state for the wrong item.
- One hook returning 30 fields for several screens. One view model per screen; share data through
  services or a small context.
- Reading state right after setting it inside `submit` (`setEmailError(x); if (emailError) …`):
  React state updates are not synchronous. Use local variables as above.
