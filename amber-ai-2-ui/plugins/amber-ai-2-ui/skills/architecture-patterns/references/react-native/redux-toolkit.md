# Redux Toolkit (React Native)

> Templates written without a build; verified on first project build (v2.0.0).
> Requires `@reduxjs/toolkit@2.8.2` and `react-redux@9.2.0` (added by `create_project.py --arch redux-toolkit`).

```
ShopApp/
├── App.tsx                          re-exports src/app/App
├── src/
│   ├── app/                         App.tsx, AppProviders.tsx, store.ts, hooks.ts, thunkTypes.ts,
│   │                                dependencies.ts, config.ts, launchOptions.ts
│   ├── core/network/ core/network/services/ core/storage/ core/utils/
│   ├── design-system/theme/ design-system/components/
│   ├── navigation/                  types.ts, RootNavigator.tsx, startRoute.ts
│   ├── features/session/            sessionSlice.ts (signed-in user, app-wide)
│   ├── features/<feature>/
│   │   ├── screens/                 <Feature>Screen.tsx (view: layout, local form input, dispatch)
│   │   ├── components/              feature-only components
│   │   └── state/                   <feature>Slice.ts, <feature>Thunks.ts, <feature>Selectors.ts
│   └── mockdata/
├── __tests__/features/<feature>/    slice/thunk tests + screen tests
└── e2e/                             Maestro flows
```

## Rules

- **Store**: one store from `makeStore(extra)`; `extra` is the service bag (`ThunkExtra`) taken
  from `createAppDependencies(launch)`. Tests call `makeStore({ authService: fake })`.
- **Slices** own server/async state and cross-screen state (`status`, errors, loaded data, the
  session). Raw text-field input stays in the screen's `useState` (Redux style guide: form input
  is local UI state) and is passed to the thunk on submit.
- **Thunks** (`createAsyncThunk`) do validation + service calls and return a typed
  `rejectWithValue` payload. They never touch navigation, never import screens, never call `fetch`.
- **Screens** read with `useAppSelector`, dispatch with `useAppDispatch`, and navigate on the
  thunk result (`submitLogin.fulfilled.match(result)`). No business rules in screens.
- **Selectors** for derived values (`selectGreeting`), memoised with `createSelector` only when
  they build new objects/arrays.
- **Immutability**: write "mutating" code only inside `createSlice` reducers (Immer). State is
  serialisable: no class instances, Dates as ISO strings, no functions.
- Typed hooks only (`useAppDispatch`, `useAppSelector`); never the untyped `useDispatch`.
- Unit-test seams: thunks + slices with a fake service through `makeStore`, selectors as pure
  functions, screens with RNTL + a real store built on a fake service.

## Example: Login → Home

Shared files (`ApiClient`, `AuthService`, tokens, components, `RootNavigator`, `App.tsx`,
`TransferSheet`) are in `shared-foundation.md`.

```ts
// File: src/app/thunkTypes.ts
import type { AppDependencies } from './dependencies';

/** Services available to thunks as `extra`. Add a service here when a thunk needs it. */
export type ThunkExtra = Pick<AppDependencies, 'authService'>;

export interface AppThunkConfig<RejectValue> {
  extra: ThunkExtra;
  rejectValue: RejectValue;
}
```

```ts
// File: src/features/login/state/loginThunks.ts
import { createAsyncThunk } from '@reduxjs/toolkit';
import type { AppThunkConfig } from '@/app/thunkTypes';
import { userMessage } from '@/core/network/ApiError';
import type { User } from '@/core/network/services/authService';
import { validateEmail, validatePassword } from '@/core/utils/validators';

export interface Credentials {
  email: string;
  password: string;
}

export interface LoginFailure {
  emailError: string | null;
  passwordError: string | null;
  formError: string | null;
}

export const submitLogin = createAsyncThunk<User, Credentials, AppThunkConfig<LoginFailure>>(
  'login/submit',
  async ({ email, password }, { extra, rejectWithValue }) => {
    const emailError = validateEmail(email);
    const passwordError = validatePassword(password);
    if (emailError || passwordError) {
      return rejectWithValue({ emailError, passwordError, formError: null }); // service not called
    }
    try {
      return await extra.authService.login(email, password);
    } catch (error) {
      return rejectWithValue({ emailError: null, passwordError: null, formError: userMessage(error) });
    }
  },
);
```

```ts
// File: src/features/login/state/loginSlice.ts
import { createSlice } from '@reduxjs/toolkit';
import { submitLogin } from './loginThunks';

export interface LoginState {
  status: 'idle' | 'loading' | 'succeeded' | 'failed';
  emailError: string | null;
  passwordError: string | null;
  formError: string | null;
}

const initialState: LoginState = { status: 'idle', emailError: null, passwordError: null, formError: null };

const loginSlice = createSlice({
  name: 'login',
  initialState,
  reducers: {
    loginReset: () => initialState,
  },
  extraReducers: builder => {
    builder
      .addCase(submitLogin.pending, state => {
        state.status = 'loading';
        state.formError = null;
      })
      .addCase(submitLogin.fulfilled, () => ({ ...initialState, status: 'succeeded' }))
      .addCase(submitLogin.rejected, (state, action) => {
        state.status = 'failed';
        state.emailError = action.payload?.emailError ?? null;
        state.passwordError = action.payload?.passwordError ?? null;
        state.formError = action.payload ? action.payload.formError : 'Something went wrong. Please try again.';
      });
  },
});

export const { loginReset } = loginSlice.actions;
export const loginReducer = loginSlice.reducer;
```

```ts
// File: src/features/session/sessionSlice.ts
import { createSlice } from '@reduxjs/toolkit';
import type { User } from '@/core/network/services/authService';
import { submitLogin } from '@/features/login/state/loginThunks';

export interface SessionState {
  user: User | null;
}

const initialState: SessionState = { user: null };

const sessionSlice = createSlice({
  name: 'session',
  initialState,
  reducers: {
    signedOut: () => initialState,
  },
  extraReducers: builder => {
    builder.addCase(submitLogin.fulfilled, (state, action) => {
      state.user = action.payload;
    });
  },
});

export const { signedOut } = sessionSlice.actions;
export const sessionReducer = sessionSlice.reducer;
```

```ts
// File: src/app/store.ts
import { combineReducers, configureStore } from '@reduxjs/toolkit';
import { loginReducer } from '@/features/login/state/loginSlice';
import { sessionReducer } from '@/features/session/sessionSlice';
import type { ThunkExtra } from './thunkTypes';

export const rootReducer = combineReducers({
  session: sessionReducer,
  login: loginReducer,
});

export type RootState = ReturnType<typeof rootReducer>;

export function makeStore(extra: ThunkExtra, preloadedState?: Partial<RootState>) {
  return configureStore({
    reducer: rootReducer,
    preloadedState,
    middleware: getDefaultMiddleware => getDefaultMiddleware({ thunk: { extraArgument: extra } }),
  });
}

export type AppStore = ReturnType<typeof makeStore>;
export type AppDispatch = AppStore['dispatch'];
```

```ts
// File: src/app/hooks.ts
import { useDispatch, useSelector } from 'react-redux';
import type { AppDispatch, RootState } from './store';

export const useAppDispatch = useDispatch.withTypes<AppDispatch>();
export const useAppSelector = useSelector.withTypes<RootState>();
```

```tsx
// File: src/app/AppProviders.tsx
import React, { useState, type PropsWithChildren } from 'react';
import { Provider } from 'react-redux';
import { createAppDependencies } from './dependencies';
import type { LaunchOptions } from './launchOptions';
import { makeStore } from './store';

export function AppProviders({ launch, children }: PropsWithChildren<{ launch: LaunchOptions }>) {
  const [store] = useState(() => makeStore(createAppDependencies(launch)));
  return <Provider store={store}>{children}</Provider>;
}
```

```tsx
// File: src/features/login/screens/LoginScreen.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import React, { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAppDispatch, useAppSelector } from '@/app/hooks';
import { AppText } from '@/design-system/components/AppText';
import { AppTextField } from '@/design-system/components/AppTextField';
import { PrimaryButton } from '@/design-system/components/PrimaryButton';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';
import type { RootStackParamList } from '@/navigation/types';
import { loginReset } from '../state/loginSlice';
import { submitLogin } from '../state/loginThunks';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

export function LoginScreen({ navigation }: Props) {
  const dispatch = useAppDispatch();
  const { status, emailError, passwordError, formError } = useAppSelector(state => state.login);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const styles = useThemedStyles(makeStyles);

  const submit = async () => {
    const result = await dispatch(submitLogin({ email, password }));
    if (submitLogin.fulfilled.match(result)) {
      navigation.replace('Home', { user: result.payload });
      dispatch(loginReset());
    } else if (result.payload?.formError) {
      setPassword('');
    }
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
            value={email}
            onChangeText={setEmail}
            error={emailError}
            keyboardType="email-address"
            textContentType="emailAddress"
            autoComplete="email"
            testID="login.email"
          />
          <AppTextField
            label="Password"
            value={password}
            onChangeText={setPassword}
            error={passwordError}
            secure
            textContentType="password"
            testID="login.password"
          />
          {formError ? (
            <AppText variant="caption" color="error" testID="login.formError">
              {formError}
            </AppText>
          ) : null}
          <PrimaryButton
            title="Log in"
            loading={status === 'loading'}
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
// File: src/features/home/state/homeSelectors.ts
import type { User } from '@/core/network/services/authService';

export const selectGreeting = (user: User): string => `Hi, ${user.firstName}`;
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
import { selectGreeting } from '../state/homeSelectors';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

export function HomeScreen({ route, navigation }: Props) {
  const styles = useThemedStyles(makeStyles);
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <AppText variant="title1" testID="home.greeting" accessibilityRole="header">
        {selectGreeting(route.params.user)}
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

```ts
// File: __tests__/doubles/FakeAuthService.ts
import type { AuthService, User } from '@/core/network/services/authService';

export const PRIYA: User = { id: 'u_1', firstName: 'Priya' };

export class FakeAuthService implements AuthService {
  readonly calls: Array<{ email: string; password: string }> = [];
  private readonly outcome: () => Promise<User>;

  private constructor(outcome: () => Promise<User>) {
    this.outcome = outcome;
  }

  static succeeding(user: User = PRIYA): FakeAuthService {
    return new FakeAuthService(async () => user);
  }

  static failing(error: unknown): FakeAuthService {
    return new FakeAuthService(async () => {
      throw error;
    });
  }

  async login(email: string, password: string): Promise<User> {
    this.calls.push({ email, password });
    return this.outcome();
  }
}
```

```ts
// File: __tests__/features/login/loginThunks.test.ts
import { makeStore } from '@/app/store';
import { ApiError } from '@/core/network/ApiError';
import { submitLogin } from '@/features/login/state/loginThunks';
import { FakeAuthService, PRIYA } from '../../doubles/FakeAuthService';

describe('submitLogin', () => {
  // US-01 AC2: empty email shows an error and does not call the API
  it('rejects an empty email without calling the service', async () => {
    const service = FakeAuthService.succeeding();
    const store = makeStore({ authService: service });

    await store.dispatch(submitLogin({ email: '', password: 'password123' }));

    expect(store.getState().login.emailError).toBe('Please enter your email');
    expect(service.calls).toHaveLength(0);
    expect(store.getState().session.user).toBeNull();
  });

  // US-01 AC3: wrong credentials show the server message
  it('shows the server message for wrong credentials', async () => {
    const service = FakeAuthService.failing(new ApiError('http', { status: 401, message: 'Email or password is incorrect' }));
    const store = makeStore({ authService: service });

    await store.dispatch(submitLogin({ email: 'priya@example.com', password: 'wrongpass1' }));

    expect(store.getState().login.formError).toBe('Email or password is incorrect');
    expect(store.getState().login.status).toBe('failed');
  });

  // US-01 AC1: valid credentials sign the user in
  it('stores the signed-in user in the session', async () => {
    const store = makeStore({ authService: FakeAuthService.succeeding() });

    const result = await store.dispatch(submitLogin({ email: 'priya@example.com', password: 'password123' }));

    expect(submitLogin.fulfilled.match(result)).toBe(true);
    expect(store.getState().session.user).toEqual(PRIYA);
  });
});
```

```tsx
// File: __tests__/features/login/LoginScreen.test.tsx
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { fireEvent, screen, waitFor } from '@testing-library/react-native';
import React from 'react';
import { Provider } from 'react-redux';
import { makeStore } from '@/app/store';
import { ApiError } from '@/core/network/ApiError';
import { LoginScreen } from '@/features/login/screens/LoginScreen';
import type { RootStackParamList } from '@/navigation/types';
import { FakeAuthService, PRIYA } from '../../doubles/FakeAuthService';
import { renderWithProviders } from '../../doubles/renderWithProviders';

type Props = NativeStackScreenProps<RootStackParamList, 'Login'>;

function setup(service: FakeAuthService) {
  const navigation = { replace: jest.fn() } as unknown as Props['navigation'];
  const route = { key: 'Login-test', name: 'Login' } as Props['route'];
  renderWithProviders(
    <Provider store={makeStore({ authService: service })}>
      <LoginScreen navigation={navigation} route={route} />
    </Provider>,
  );
  return navigation;
}

describe('LoginScreen', () => {
  // US-01 AC1
  it('navigates to Home with the user after a valid login', async () => {
    const navigation = setup(FakeAuthService.succeeding());
    fireEvent.changeText(screen.getByTestId('login.email'), 'priya@example.com');
    fireEvent.changeText(screen.getByTestId('login.password'), 'password123');
    fireEvent.press(screen.getByTestId('login.submit'));

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith('Home', { user: PRIYA }));
  });

  // US-01 AC3
  it('shows the server message and clears the password', async () => {
    setup(FakeAuthService.failing(new ApiError('http', { status: 401, message: 'Email or password is incorrect' })));
    fireEvent.changeText(screen.getByTestId('login.email'), 'priya@example.com');
    fireEvent.changeText(screen.getByTestId('login.password'), 'wrongpass1');
    fireEvent.press(screen.getByTestId('login.submit'));

    expect(await screen.findByText('Email or password is incorrect')).toBeTruthy();
    expect(screen.getByTestId('login.password').props.value).toBe('');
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
- tapOn:
    id: "home.transfer"
- assertVisible:
    id: "transfer.title"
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

- Putting every keystroke into Redux. Keep raw input local; dispatch the submit.
- Navigating inside a thunk (passing `navigation` as an argument). Return a result; the screen routes.
- Calling `new AuthApiService(...)` inside a thunk. Services come from `extra`, so tests can fake them.
- Using `state.login` objects from several screens for unrelated forms. One slice per feature;
  shared data (user, cart) goes in its own slice.
- Typing `RootState` into `createAsyncThunk` config when the thunk does not need `getState`: it
  creates a circular type between the slice and the store. Add `state` only when you read it.
- Non-serialisable values (Error objects, Dates, class instances) in actions or state: the
  serializability middleware warns in dev. Convert to strings first (`userMessage(error)`).
