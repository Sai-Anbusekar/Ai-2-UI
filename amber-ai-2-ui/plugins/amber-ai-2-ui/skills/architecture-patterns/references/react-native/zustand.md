# Zustand (React Native)

> Templates written without a build; verified on first project build (v2.0.0).
> Requires `zustand@5.0.14` (added by `create_project.py --arch zustand`).

```
ShopApp/
├── App.tsx                          re-exports src/app/App
├── src/
│   ├── app/                         App.tsx, AppProviders.tsx, DependenciesContext.tsx,
│   │                                dependencies.ts, config.ts, launchOptions.ts
│   ├── core/network/ core/network/services/ core/storage/ core/utils/
│   ├── design-system/theme/ design-system/components/
│   ├── navigation/                  types.ts, RootNavigator.tsx, startRoute.ts
│   ├── features/session/            useSessionStore.ts (global: signed-in user)
│   ├── features/<feature>/
│   │   ├── screens/                 <Feature>Screen.tsx (view)
│   │   ├── components/              feature-only components
│   │   └── store/                   <feature>Store.ts (create<Feature>Store(deps) → vanilla store)
│   └── mockdata/
├── __tests__/features/<feature>/    store tests + screen tests
└── e2e/                             Maestro flows
```

## Rules

- **Screen stores**: one vanilla store per screen instance, built by a factory that receives
  its dependencies: `createLoginStore({ authService, onLoggedIn })`. The screen creates it once
  (`useState(() => create…)`) and reads it with `useStore(store, selector)`. No module-level
  screen store, so two instances never share state and tests need no reset.
- **Global stores** (`create()` hook at module level) only for app-wide state: session, cart,
  feature flags. Keep them tiny; reset them in `beforeEach` in tests.
- **Actions live in the store** next to the state they change. Async actions validate, call the
  injected service, and set loading/error/success state. They never navigate; they return a
  result or call an injected callback (`onLoggedIn`).
- **Screens** render state, forward intents (`store.getState().submit()` via the selected
  action), and navigate on the result.
- **Selectors**: select the smallest slice you render (`useStore(store, s => s.isLoading)`) or use
  `useShallow` for several fields; selecting a new object without `useShallow` re-renders forever.
- Services come from `useDependencies()` (React context filled in `AppProviders`), never imported
  as singletons.
- Unit-test seams: store factories with fake services (no React needed), screens with RNTL and
  a `DependenciesProvider` holding fakes.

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
// File: src/features/session/useSessionStore.ts
import { create } from 'zustand';
import type { User } from '@/core/network/services/authService';

export interface SessionState {
  user: User | null;
  setUser: (user: User) => void;
  signOut: () => void;
}

/** App-wide. Tests: `useSessionStore.setState({ user: null })` in beforeEach. */
export const useSessionStore = create<SessionState>()(set => ({
  user: null,
  setUser: user => set({ user }),
  signOut: () => set({ user: null }),
}));
```

```ts
// File: src/features/login/store/loginStore.ts
import { createStore, type StoreApi } from 'zustand/vanilla';
import { userMessage } from '@/core/network/ApiError';
import type { AuthService, User } from '@/core/network/services/authService';
import { validateEmail, validatePassword } from '@/core/utils/validators';

export interface LoginState {
  email: string;
  password: string;
  emailError: string | null;
  passwordError: string | null;
  formError: string | null;
  isLoading: boolean;
}

export interface LoginActions {
  setEmail: (email: string) => void;
  setPassword: (password: string) => void;
  /** Resolves with the user on success, null otherwise (errors are in state). */
  submit: () => Promise<User | null>;
}

export type LoginStore = LoginState & LoginActions;

export interface LoginStoreDeps {
  authService: AuthService;
  onLoggedIn: (user: User) => void;
}

export function createLoginStore({ authService, onLoggedIn }: LoginStoreDeps): StoreApi<LoginStore> {
  return createStore<LoginStore>()((set, get) => ({
    email: '',
    password: '',
    emailError: null,
    passwordError: null,
    formError: null,
    isLoading: false,

    setEmail: email => set({ email }),
    setPassword: password => set({ password }),

    submit: async () => {
      if (get().isLoading) return null;
      const { email, password } = get();
      const emailError = validateEmail(email);
      const passwordError = validatePassword(password);
      set({ emailError, passwordError, formError: null });
      if (emailError || passwordError) return null;

      set({ isLoading: true });
      try {
        const user = await authService.login(email, password);
        set({ isLoading: false });
        onLoggedIn(user);
        return user;
      } catch (error) {
        set({ isLoading: false, formError: userMessage(error), password: '' });
        return null;
      }
    },
  }));
}
```

```tsx
// File: src/features/login/screens/LoginScreen.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useStore } from 'zustand';
import { useDependencies } from '@/app/DependenciesContext';
import { AppText } from '@/design-system/components/AppText';
import { AppTextField } from '@/design-system/components/AppTextField';
import { PrimaryButton } from '@/design-system/components/PrimaryButton';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';
import { useSessionStore } from '@/features/session/useSessionStore';
import type { RootStackParamList } from '@/navigation/types';
import { createLoginStore } from '../store/loginStore';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

export function LoginScreen({ navigation }: Props) {
  const { authService } = useDependencies();
  const setSessionUser = useSessionStore(state => state.setUser);
  const [store] = useState(() => createLoginStore({ authService, onLoggedIn: setSessionUser }));
  const login = useStore(store); // screen-scoped store: re-rendering on any change is fine
  const styles = useThemedStyles(makeStyles);

  const submit = async () => {
    const user = await login.submit();
    if (user) navigation.replace('Home', { user });
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <AppText variant="title1" accessibilityRole="header">
            Welcome back
          </AppText>
          <AppTextField
            label="Email"
            value={login.email}
            onChangeText={login.setEmail}
            error={login.emailError}
            keyboardType="email-address"
            textContentType="emailAddress"
            autoComplete="email"
            testID="login.email"
          />
          <AppTextField
            label="Password"
            value={login.password}
            onChangeText={login.setPassword}
            error={login.passwordError}
            secure
            textContentType="password"
            testID="login.password"
          />
          {login.formError ? (
            <AppText variant="caption" color="error" testID="login.formError">
              {login.formError}
            </AppText>
          ) : null}
          <PrimaryButton
            title="Log in"
            loading={login.isLoading}
            onPress={() => {
              void submit();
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
// File: src/features/home/store/homeFormat.ts
import type { User } from '@/core/network/services/authService';

/** Home has no async state, so no store: a pure function is enough. */
export const greeting = (user: User): string => `Hi, ${user.firstName}`;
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
import { greeting } from '../store/homeFormat';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

export function HomeScreen({ route, navigation }: Props) {
  const styles = useThemedStyles(makeStyles);
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <AppText variant="title1" testID="home.greeting" accessibilityRole="header">
        {greeting(route.params.user)}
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

`__tests__/doubles/FakeAuthService.ts` is the same as in `redux-toolkit.md` (`FakeAuthService.succeeding()`,
`FakeAuthService.failing(error)`, `calls`, `PRIYA`).

```ts
// File: __tests__/doubles/testDependencies.ts
import { EMPTY_LAUNCH_OPTIONS } from '@/app/launchOptions';
import { createAppDependencies, type AppDependencies } from '@/app/dependencies';
import { MockApiClient } from '@/core/network/MockApiClient';
import { InMemoryTokenStore } from '@/core/storage/TokenStore';

export function testDependencies(overrides: Partial<AppDependencies> = {}): AppDependencies {
  return createAppDependencies(EMPTY_LAUNCH_OPTIONS, {
    tokenStore: new InMemoryTokenStore(),
    apiClient: new MockApiClient({ latencyMs: 0 }),
    ...overrides,
  });
}
```

```ts
// File: __tests__/features/login/loginStore.test.ts
import { ApiError } from '@/core/network/ApiError';
import { createLoginStore } from '@/features/login/store/loginStore';
import { FakeAuthService, PRIYA } from '../../doubles/FakeAuthService';

describe('loginStore', () => {
  // US-01 AC2: empty email shows an error and does not call the API
  it('rejects an empty email without calling the service', async () => {
    const service = FakeAuthService.succeeding();
    const store = createLoginStore({ authService: service, onLoggedIn: jest.fn() });
    store.getState().setPassword('password123');

    const user = await store.getState().submit();

    expect(user).toBeNull();
    expect(store.getState().emailError).toBe('Please enter your email');
    expect(service.calls).toHaveLength(0);
  });

  // US-01 AC3: wrong credentials show the server message and clear the password
  it('shows the server message and clears the password', async () => {
    const service = FakeAuthService.failing(new ApiError('http', { status: 401, message: 'Email or password is incorrect' }));
    const store = createLoginStore({ authService: service, onLoggedIn: jest.fn() });
    store.getState().setEmail('priya@example.com');
    store.getState().setPassword('wrongpass1');

    await store.getState().submit();

    expect(store.getState().formError).toBe('Email or password is incorrect');
    expect(store.getState().password).toBe('');
    expect(store.getState().isLoading).toBe(false);
  });

  // US-01 AC1
  it('reports the signed-in user', async () => {
    const onLoggedIn = jest.fn();
    const store = createLoginStore({ authService: FakeAuthService.succeeding(), onLoggedIn });
    store.getState().setEmail('priya@example.com');
    store.getState().setPassword('password123');

    await expect(store.getState().submit()).resolves.toEqual(PRIYA);
    expect(onLoggedIn).toHaveBeenCalledWith(PRIYA);
  });
});
```

```tsx
// File: __tests__/features/login/LoginScreen.test.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { fireEvent, screen, waitFor } from '@testing-library/react-native';
import React from 'react';
import { DependenciesProvider } from '@/app/DependenciesContext';
import { LoginScreen } from '@/features/login/screens/LoginScreen';
import { useSessionStore } from '@/features/session/useSessionStore';
import type { RootStackParamList } from '@/navigation/types';
import { FakeAuthService, PRIYA } from '../../doubles/FakeAuthService';
import { renderWithProviders } from '../../doubles/renderWithProviders';
import { testDependencies } from '../../doubles/testDependencies';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

beforeEach(() => useSessionStore.setState({ user: null }));

it('signs in, stores the session user and navigates to Home', async () => {
  const navigation = { replace: jest.fn() } as unknown as Props['navigation'];
  const route = { key: 'Login-test', name: 'Login' } as Props['route'];
  renderWithProviders(
    <DependenciesProvider value={testDependencies({ authService: FakeAuthService.succeeding() })}>
      <LoginScreen navigation={navigation} route={route} />
    </DependenciesProvider>,
  );

  fireEvent.changeText(screen.getByTestId('login.email'), 'priya@example.com');
  fireEvent.changeText(screen.getByTestId('login.password'), 'password123');
  fireEvent.press(screen.getByTestId('login.submit'));

  await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith('Home', { user: PRIYA }));
  expect(useSessionStore.getState().user).toEqual(PRIYA);
});
```

## E2E (Maestro, testIDs)

Identical to `redux-toolkit.md` (the flows only use testIDs):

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
# File: e2e/login_empty_email.yaml
# US-01 AC2: empty email shows the validation message
appId: com.example.shop
---
- launchApp:
    clearState: true
    arguments:
      use-mock-api: "true"
      ui-testing: "true"
- tapOn:
    id: "login.submit"
- assertVisible:
    id: "login.email.error"
    text: "Please enter your email"
```

## Common mistakes

- `const s = useStore(store, s => ({ a: s.a, b: s.b }))` without `useShallow`: a new object on every
  call → "Maximum update depth exceeded". Select primitives or wrap the selector in `useShallow`.
- One global store per screen created with `create()` at module level: state leaks between
  visits and between tests. Use the vanilla factory per screen instance.
- Creating the store in the render body (`const store = createLoginStore(...)`): a new store on
  every render. Create it once with `useState(() => …)`.
- Importing `AuthApiService` into the store file to construct it. Inject it through the factory.
- Calling `navigation` from inside the store. Return the result or call an injected callback.
- Zustand `persist` middleware for tokens. Tokens go to the Keychain `TokenStore`; `persist` with
  AsyncStorage is only for non-secret preferences.
