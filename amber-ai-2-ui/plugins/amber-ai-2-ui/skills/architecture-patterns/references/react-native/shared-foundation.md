# Shared foundation (React Native, all architectures)

> Templates written without a build; verified on first project build (v2.0.0).

These files are the same for every architecture. `create_project.py` writes the config files and
placeholders; the feature builders and the foundation owner write the rest from here. Replace every
sample value with the measured value from `Design_System.md`. Each block starts with its file path.

Conventions:
- TypeScript strict, function components, hooks. Imports through the `@/` alias (`src/`) and
  `@assets/` alias (`assets/`), configured in `babel.config.js`, `jest.config.js` and `tsconfig.json`.
- `testID="<screen>.<element>"` on every interactive element and asserted text
  (`login.email`, `login.submit`, `home.greeting`) plus an `accessibilityLabel`.
- Launch options (debug and test builds): `use-mock-api`, `api-base-url <url>`,
  `mock-scenario <mockFile>=<scenario>`, `ui-testing`, `start-route <route>`. How they reach JS is in
  `PLATFORM.md` → *Debug and test options*.
- Sample domain: Login → Home. `auth_login.json` returns Priya; scenario `invalid_credentials`
  returns 401 "Email or password is incorrect"; Home greets "Hi, Priya" and opens the Transfer sheet.

## Networking

```ts
// File: src/core/network/Endpoint.ts
export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export type QueryValue = string | number | boolean | undefined;

/** One API call. `mockFile` names the JSON file in src/mockdata that MockApiClient serves. */
export interface Endpoint<T> {
  path: string;
  method?: HttpMethod; // default GET
  query?: Readonly<Record<string, QueryValue>>;
  headers?: Readonly<Record<string, string>>;
  body?: unknown;
  /** Default true. A 401 from a public endpoint (login) is a normal error, not "session expired". */
  requiresAuth?: boolean;
  mockFile: string;
  /** Runtime check of the JSON shape. Throw on mismatch; the client turns it into a decoding error. */
  parse?: (json: unknown) => T;
}

/** For 204 or ignored bodies: `Endpoint<EmptyResponse>`. */
export type EmptyResponse = void;
```

```ts
// File: src/core/network/ApiError.ts
export type ApiErrorKind = 'invalidUrl' | 'unauthorized' | 'http' | 'decoding' | 'transport' | 'mockNotFound';

interface ApiErrorOptions {
  status?: number;
  code?: string;
  /** Server-provided user message (wins over the default copy). */
  message?: string;
  /** Developer detail (logged, never shown). */
  detail?: string;
}

/** Use the design's own error copy wherever the HTML shows one. */
function defaultMessage(kind: ApiErrorKind, detail?: string): string {
  switch (kind) {
    case 'invalidUrl':
      return 'Invalid request.';
    case 'unauthorized':
      return 'Your session has expired. Please sign in again.';
    case 'http':
      return 'Something went wrong. Please try again.';
    case 'decoding':
      return 'We received an unexpected response.';
    case 'transport':
      return 'Check your internet connection and try again.';
    case 'mockNotFound':
      return `Mock data ${detail ?? '?'}.json not found.`;
  }
}

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;
  readonly code?: string;
  readonly detail?: string;

  constructor(kind: ApiErrorKind, options: ApiErrorOptions = {}) {
    super(options.message ?? defaultMessage(kind, options.detail));
    this.name = 'ApiError';
    this.kind = kind;
    this.status = options.status;
    this.code = options.code;
    this.detail = options.detail;
    // Keeps `instanceof` working when Babel down-levels classes that extend Error.
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

export function isApiError(error: unknown): error is ApiError {
  return (
    error instanceof ApiError ||
    (typeof error === 'object' && error !== null && (error as { name?: unknown }).name === 'ApiError')
  );
}

/** The message a screen shows for any thrown value. */
export function userMessage(error: unknown): string {
  return isApiError(error) ? error.message : 'Something went wrong. Please try again.';
}
```

```ts
// File: src/core/network/ApiClient.ts
import { ApiError } from './ApiError';
import type { Endpoint } from './Endpoint';

export interface ApiClient {
  send<T>(endpoint: Endpoint<T>): Promise<T>;
}

/**
 * Unwraps a response envelope. Identity unless the API report shows one,
 * e.g. `{ "success": true, "data": {...} }` → `json => (json as { data: unknown }).data`.
 * Mock files store the exact server JSON (envelope included), so both clients use the same function.
 */
export type EnvelopeUnwrapper = (json: unknown) => unknown;
export const identityEnvelope: EnvelopeUnwrapper = json => json;

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Server error body: `{ code, message }` or `{ error: { code, message } }` (match the API report). */
export function serverError(json: unknown): { code?: string; message?: string } {
  const source = isRecord(json) && isRecord(json.error) ? json.error : json;
  if (!isRecord(source)) return {};
  return {
    code: typeof source.code === 'string' ? source.code : undefined,
    message: typeof source.message === 'string' ? source.message : undefined,
  };
}

export function decode<T>(endpoint: Endpoint<T>, json: unknown): T {
  if (!endpoint.parse) return json as T;
  try {
    return endpoint.parse(json);
  } catch (error) {
    throw new ApiError('decoding', { detail: `${endpoint.mockFile}: ${String(error)}` });
  }
}
```

```ts
// File: src/core/network/FetchApiClient.ts
import type { TokenStore } from '@/core/storage/TokenStore';
import { decode, identityEnvelope, serverError, type ApiClient, type EnvelopeUnwrapper } from './ApiClient';
import { ApiError } from './ApiError';
import type { Endpoint, QueryValue } from './Endpoint';

export interface FetchApiClientOptions {
  baseUrl: string;
  tokenStore: TokenStore;
  timeoutMs?: number;
  unwrap?: EnvelopeUnwrapper;
  fetchFn?: (input: string, init: RequestInit) => Promise<Response>;
}

/** RN's URL polyfill is incomplete, so URLs are built by hand. */
export function buildUrl(baseUrl: string, path: string, query?: Readonly<Record<string, QueryValue>>): string | null {
  const base = baseUrl.trim().replace(/\/+$/, '');
  if (!/^https?:\/\/[^/]+/i.test(base)) return null;
  const queryString = Object.entries(query ?? {})
    .filter((entry): entry is [string, string | number | boolean] => entry[1] !== undefined)
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return `${base}/${path.replace(/^\/+/, '')}${queryString ? `?${queryString}` : ''}`;
}

export class FetchApiClient implements ApiClient {
  private readonly baseUrl: string;
  private readonly tokenStore: TokenStore;
  private readonly timeoutMs: number;
  private readonly unwrap: EnvelopeUnwrapper;
  private readonly fetchFn: (input: string, init: RequestInit) => Promise<Response>;

  constructor(options: FetchApiClientOptions) {
    this.baseUrl = options.baseUrl;
    this.tokenStore = options.tokenStore;
    this.timeoutMs = options.timeoutMs ?? 30000;
    this.unwrap = options.unwrap ?? identityEnvelope;
    this.fetchFn = options.fetchFn ?? ((input, init) => fetch(input, init));
  }

  async send<T>(endpoint: Endpoint<T>): Promise<T> {
    const url = buildUrl(this.baseUrl, endpoint.path, endpoint.query);
    if (!url) throw new ApiError('invalidUrl', { detail: this.baseUrl });

    const requiresAuth = endpoint.requiresAuth ?? true;
    const headers: Record<string, string> = { Accept: 'application/json', ...endpoint.headers };
    if (requiresAuth) {
      const token = await this.tokenStore.getAccessToken();
      if (token) headers.Authorization = `Bearer ${token}`;
    }
    let body: string | undefined;
    if (endpoint.body !== undefined) {
      body = JSON.stringify(endpoint.body);
      headers['Content-Type'] = 'application/json';
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    let response: Response;
    let text: string;
    try {
      response = await this.fetchFn(url, { method: endpoint.method ?? 'GET', headers, body, signal: controller.signal });
      text = await response.text();
    } catch (error) {
      throw new ApiError('transport', { detail: String(error) });
    } finally {
      clearTimeout(timer);
    }

    let json: unknown;
    if (text.length > 0) {
      try {
        json = JSON.parse(text);
      } catch {
        if (response.ok) throw new ApiError('decoding', { detail: `Invalid JSON from ${endpoint.path}` });
      }
    }

    if (response.status === 401 && requiresAuth) {
      throw new ApiError('unauthorized', { status: 401 }); // expired session; a failed login falls through
    }
    if (!response.ok) {
      const { code, message } = serverError(json);
      throw new ApiError('http', { status: response.status, code, message });
    }
    return decode(endpoint, this.unwrap(json));
  }
}
```

```ts
// File: src/core/network/MockApiClient.ts
import { mockFiles } from '@/mockdata';
import { decode, identityEnvelope, isRecord, serverError, type ApiClient, type EnvelopeUnwrapper } from './ApiClient';
import { ApiError } from './ApiError';
import type { Endpoint } from './Endpoint';

export interface MockApiClientOptions {
  /** Defaults to the generated static map in src/mockdata/index.ts. */
  files?: Readonly<Record<string, unknown>>;
  latencyMs?: number;
  /** `{ auth_login: 'invalid_credentials' }` serves auth_login__invalid_credentials.json. */
  scenarios?: Readonly<Record<string, string>>;
  unwrap?: EnvelopeUnwrapper;
}

const delay = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));

/**
 * Serves src/mockdata/<mockFile>.json with a small delay so loading states are visible.
 * A mock file containing "__httpStatus": 401 (or any non-2xx) simulates that error.
 */
export class MockApiClient implements ApiClient {
  private readonly files: Readonly<Record<string, unknown>>;
  private readonly latencyMs: number;
  private readonly scenarios: Readonly<Record<string, string>>;
  private readonly unwrap: EnvelopeUnwrapper;

  constructor(options: MockApiClientOptions = {}) {
    this.files = options.files ?? mockFiles;
    this.latencyMs = options.latencyMs ?? 400;
    this.scenarios = options.scenarios ?? {};
    this.unwrap = options.unwrap ?? identityEnvelope;
  }

  async send<T>(endpoint: Endpoint<T>): Promise<T> {
    if (this.latencyMs > 0) await delay(this.latencyMs);
    const scenario = this.scenarios[endpoint.mockFile];
    const name = scenario ? `${endpoint.mockFile}__${scenario}` : endpoint.mockFile;
    if (!Object.prototype.hasOwnProperty.call(this.files, name)) {
      throw new ApiError('mockNotFound', { detail: name });
    }
    const json = this.files[name];
    if (isRecord(json) && typeof json.__httpStatus === 'number') {
      const status = json.__httpStatus;
      if (status < 200 || status >= 300) {
        if (status === 401 && (endpoint.requiresAuth ?? true)) throw new ApiError('unauthorized', { status });
        const { code, message } = serverError(json);
        throw new ApiError('http', { status, code, message });
      }
    }
    return decode(endpoint, this.unwrap(json));
  }
}
```

Metro cannot `require(\`./${name}.json\`)`: only literal paths are bundled. So `src/mockdata/index.ts`
is **generated** by `python3 <plugin_root>/scripts/platforms/react-native/gen_mock_index.py src/mockdata`
(run it after adding, renaming or deleting any JSON file; `create_project.py` runs it once).

```ts
// File: src/mockdata/index.ts
// AUTO-GENERATED by gen_mock_index.py. Do not edit by hand; re-run after changing src/mockdata.
// Metro bundles only static imports, so every mock file is listed explicitly.
import mock_auth_login from './auth_login.json';
import mock_auth_login__invalid_credentials from './auth_login__invalid_credentials.json';

export const mockFiles: Readonly<Record<string, unknown>> = {
  'auth_login': mock_auth_login,
  'auth_login__invalid_credentials': mock_auth_login__invalid_credentials,
};
```

`src/mockdata/auth_login.json` (the file name is the endpoint's `mockFile`):

```json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

`src/mockdata/auth_login__invalid_credentials.json`:

```json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

```ts
// File: src/app/config.ts
import type { EnvelopeUnwrapper } from '@/core/network/ApiClient';
import type { AppEnvironment } from '@/core/network/AppEnvironment';

/** Phase 3 sets this: mock without API docs, otherwise { kind: 'live', baseUrl } from the docs. */
export const DEFAULT_ENVIRONMENT: AppEnvironment = { kind: 'mock' };

/** Keychain service for the access token (create_project.py writes <bundle-id>.auth). */
export const KEYCHAIN_SERVICE = 'com.example.shop.auth';

export const MOCK_LATENCY_MS = 400;

/** Identity unless the API wraps every response (see ApiClient.ts). */
export const API_ENVELOPE: EnvelopeUnwrapper = json => json;
```

```ts
// File: src/core/network/AppEnvironment.ts
import { API_ENVELOPE, DEFAULT_ENVIRONMENT, MOCK_LATENCY_MS } from '@/app/config';
import type { LaunchOptions } from '@/app/launchOptions';
import type { TokenStore } from '@/core/storage/TokenStore';
import type { ApiClient } from './ApiClient';
import { FetchApiClient } from './FetchApiClient';
import { MockApiClient } from './MockApiClient';

export type AppEnvironment = { kind: 'mock' } | { kind: 'live'; baseUrl: string };

/** Launch options win (`use-mock-api`, `api-base-url`); otherwise DEFAULT_ENVIRONMENT. */
export function resolveEnvironment(launch: LaunchOptions, fallback: AppEnvironment = DEFAULT_ENVIRONMENT): AppEnvironment {
  if (launch.useMockApi) return { kind: 'mock' };
  if (launch.apiBaseUrl) return { kind: 'live', baseUrl: launch.apiBaseUrl };
  return fallback;
}

export function makeApiClient(environment: AppEnvironment, tokenStore: TokenStore, launch: LaunchOptions): ApiClient {
  switch (environment.kind) {
    case 'mock':
      return new MockApiClient({ latencyMs: MOCK_LATENCY_MS, scenarios: launch.mockScenarios, unwrap: API_ENVELOPE });
    case 'live':
      return new FetchApiClient({ baseUrl: environment.baseUrl, tokenStore, unwrap: API_ENVELOPE });
  }
}
```

```ts
// File: src/core/storage/TokenStore.ts
import * as Keychain from 'react-native-keychain';
import { KEYCHAIN_SERVICE } from '@/app/config';

export interface TokenStore {
  getAccessToken(): Promise<string | null>;
  setAccessToken(token: string | null): Promise<void>;
}

/** Tests and UI tests (`ui-testing`). */
export class InMemoryTokenStore implements TokenStore {
  private token: string | null;
  constructor(token: string | null = null) {
    this.token = token;
  }
  async getAccessToken(): Promise<string | null> {
    return this.token;
  }
  async setAccessToken(token: string | null): Promise<void> {
    this.token = token;
  }
}

/** Production: iOS Keychain / Android Keystore. Tokens never go to AsyncStorage. */
export class KeychainTokenStore implements TokenStore {
  private readonly service: string;
  private cache: string | null | undefined; // undefined = not read yet

  constructor(service: string = KEYCHAIN_SERVICE) {
    this.service = service;
  }

  async getAccessToken(): Promise<string | null> {
    if (this.cache !== undefined) return this.cache;
    let token: string | null = null;
    try {
      const credentials = await Keychain.getGenericPassword({ service: this.service });
      token = credentials ? credentials.password : null;
    } catch {
      token = null;
    }
    this.cache = token;
    return token;
  }

  async setAccessToken(token: string | null): Promise<void> {
    this.cache = token;
    if (token === null) {
      await Keychain.resetGenericPassword({ service: this.service });
      return;
    }
    await Keychain.setGenericPassword('accessToken', token, {
      service: this.service,
      accessible: Keychain.ACCESSIBLE.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
    });
  }
}
```

```ts
// File: src/app/launchOptions.ts
/**
 * Debug/test switches. They arrive as the root component's `launchArgs` initial property
 * (iOS launch arguments / Android intent extras, see PLATFORM.md). Parsed once in App.tsx.
 */
export interface LaunchOptions {
  readonly useMockApi: boolean;
  readonly apiBaseUrl?: string;
  readonly mockScenarios: Readonly<Record<string, string>>;
  readonly uiTesting: boolean;
  /** Honoured only when __DEV__ or uiTesting (see navigation/startRoute.ts). */
  readonly startRoute?: string;
}

export const EMPTY_LAUNCH_OPTIONS: LaunchOptions = { useMockApi: false, mockScenarios: {}, uiTesting: false };

function readString(raw: Record<string, unknown>, key: string): string | undefined {
  const value = raw[key];
  if (typeof value === 'string') return value.trim();
  if (typeof value === 'boolean' || typeof value === 'number') return String(value);
  return undefined;
}

function readFlag(raw: Record<string, unknown>, key: string): boolean {
  const value = readString(raw, key);
  if (value === undefined) return false;
  return !['false', '0', 'no'].includes(value.toLowerCase());
}

/** "auth_login=invalid_credentials,accounts=empty" → { auth_login: 'invalid_credentials', accounts: 'empty' } */
export function parseMockScenarios(value?: string): Record<string, string> {
  const result: Record<string, string> = {};
  for (const pair of (value ?? '').split(',')) {
    const index = pair.indexOf('=');
    if (index > 0) result[pair.slice(0, index).trim()] = pair.slice(index + 1).trim();
  }
  return result;
}

export function parseLaunchOptions(raw: unknown): LaunchOptions {
  if (typeof raw !== 'object' || raw === null) return EMPTY_LAUNCH_OPTIONS;
  const args = raw as Record<string, unknown>;
  const apiBaseUrl = readString(args, 'api-base-url');
  const startRoute = readString(args, 'start-route');
  return {
    useMockApi: readFlag(args, 'use-mock-api'),
    apiBaseUrl: apiBaseUrl || undefined,
    mockScenarios: parseMockScenarios(readString(args, 'mock-scenario')),
    uiTesting: readFlag(args, 'ui-testing'),
    startRoute: startRoute || undefined,
  };
}
```

```ts
// File: src/core/utils/validators.ts
/** Messages are copied verbatim from the HTML validation states (Screen_Specifications.md). */
const EMAIL_PATTERN = /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i;

export function validateEmail(value: string): string | null {
  const trimmed = value.trim();
  if (trimmed.length === 0) return 'Please enter your email';
  return EMAIL_PATTERN.test(trimmed) ? null : 'Please enter a valid email';
}

export function validatePassword(value: string): string | null {
  return value.length < 8 ? 'Password must be at least 8 characters' : null;
}
```

## Services (redux-toolkit, zustand, mvvm-hooks)

Clean architecture replaces this file with a repository (see `clean.md`).

```ts
// File: src/core/network/services/authService.ts
import { isRecord, type ApiClient } from '@/core/network/ApiClient';
import type { Endpoint } from '@/core/network/Endpoint';
import type { TokenStore } from '@/core/storage/TokenStore';

export interface User {
  id: string;
  firstName: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  accessToken: string;
  user: User;
}

/** Shape check for the JSON in the API report (and the mock files). */
export function parseLoginResponse(json: unknown): LoginResponse {
  if (
    isRecord(json) &&
    typeof json.accessToken === 'string' &&
    isRecord(json.user) &&
    typeof json.user.id === 'string' &&
    typeof json.user.firstName === 'string'
  ) {
    return { accessToken: json.accessToken, user: { id: json.user.id, firstName: json.user.firstName } };
  }
  throw new Error('LoginResponse has an unexpected shape');
}

export const AuthEndpoints = {
  login: (body: LoginRequest): Endpoint<LoginResponse> => ({
    path: 'auth/login',
    method: 'POST',
    body,
    requiresAuth: false,
    mockFile: 'auth_login',
    parse: parseLoginResponse,
  }),
};

export interface AuthService {
  login(email: string, password: string): Promise<User>;
}

export class AuthApiService implements AuthService {
  private readonly client: ApiClient;
  private readonly tokenStore: TokenStore;

  constructor(client: ApiClient, tokenStore: TokenStore) {
    this.client = client;
    this.tokenStore = tokenStore;
  }

  async login(email: string, password: string): Promise<User> {
    const response = await this.client.send(AuthEndpoints.login({ email: email.trim(), password }));
    await this.tokenStore.setAccessToken(response.accessToken);
    return response.user;
  }
}
```

```ts
// File: src/app/dependencies.ts
import type { LaunchOptions } from '@/app/launchOptions';
import type { ApiClient } from '@/core/network/ApiClient';
import { makeApiClient, resolveEnvironment } from '@/core/network/AppEnvironment';
import { AuthApiService, type AuthService } from '@/core/network/services/authService';
import { InMemoryTokenStore, KeychainTokenStore, type TokenStore } from '@/core/storage/TokenStore';

/** Composition root: built once in AppProviders. Tests pass overrides. */
export interface AppDependencies {
  launch: LaunchOptions;
  tokenStore: TokenStore;
  apiClient: ApiClient;
  authService: AuthService;
}

export function createAppDependencies(launch: LaunchOptions, overrides: Partial<AppDependencies> = {}): AppDependencies {
  const tokenStore = overrides.tokenStore ?? (launch.uiTesting ? new InMemoryTokenStore() : new KeychainTokenStore());
  const apiClient = overrides.apiClient ?? makeApiClient(resolveEnvironment(launch), tokenStore, launch);
  const authService = overrides.authService ?? new AuthApiService(apiClient, tokenStore);
  return { launch, tokenStore, apiClient, authService };
}
```

## Design system

```ts
// File: src/design-system/theme/colors.ts
/** Values from Documentation/Design_System.md (measured in the browser). Never approximate. */
export interface ColorTokens {
  primary: string;
  onPrimary: string;
  background: string;
  surface: string;
  textPrimary: string;
  textSecondary: string;
  border: string;
  error: string;
  overlay: string;
}

export const lightColors: ColorTokens = {
  primary: '#1A73E8',
  onPrimary: '#FFFFFF',
  background: '#F7F8FA',
  surface: '#FFFFFF',
  textPrimary: '#1F2937',
  textSecondary: '#6B7280',
  border: '#E5E7EB',
  error: '#D93025',
  overlay: 'rgba(0, 0, 0, 0.4)',
};

/** From the HTML's dark theme. If the design has none, export `darkColors = lightColors`. */
export const darkColors: ColorTokens = {
  primary: '#8AB4F8',
  onPrimary: '#0B1220',
  background: '#0F1115',
  surface: '#1A1D23',
  textPrimary: '#F3F4F6',
  textSecondary: '#9CA3AF',
  border: '#2D3139',
  error: '#F28B82',
  overlay: 'rgba(0, 0, 0, 0.6)',
};

export interface GradientToken {
  /** CSS angle: 0deg points up, 90deg points right. */
  angle: number;
  stops: ReadonlyArray<{ color: string; offset: number }>;
}

export const gradients = {
  /** CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%) */
  balanceCard: { angle: 135, stops: [{ color: '#1A73E8', offset: 0 }, { color: '#6C5CE7', offset: 1 }] },
} satisfies Record<string, GradientToken>;
```

```ts
// File: src/design-system/theme/spacing.ts
export const spacing = { xs: 4, s: 8, m: 16, l: 24 } as const;
export const radius = { button: 8, card: 12, sheet: 20 } as const;
```

```ts
// File: src/design-system/theme/typography.ts
import { Platform, type TextStyle } from 'react-native';

/**
 * PostScript names of the linked fonts (= file names in assets/fonts). Keep `undefined` until the
 * file is in assets/fonts and `npx react-native-asset` has run: an unknown family logs an error on
 * iOS and silently falls back on Android.
 */
export const fontFamilies: { regular?: string; semiBold?: string } = {
  regular: undefined, // e.g. 'Inter-Regular'
  semiBold: undefined, // e.g. 'Inter-SemiBold'
};

/** With a custom font the weight comes from the file; fontWeight is only used for the system font. */
function face(family: string | undefined, weight: TextStyle['fontWeight']): TextStyle {
  return family ? { fontFamily: family } : { fontWeight: weight };
}

const platformBase: TextStyle =
  Platform.OS === 'android' ? { includeFontPadding: false, textAlignVertical: 'center' } : {};

export type TextVariant = 'title1' | 'body' | 'caption' | 'button';

/** CSS px → pt/dp 1:1. lineHeight is absolute; letterSpacing in px (0.02em × 14px = 0.28). */
export const textStyles: Record<TextVariant, TextStyle> = {
  title1: { ...platformBase, ...face(fontFamilies.semiBold, '600'), fontSize: 28, lineHeight: 34, letterSpacing: -0.2 },
  body: { ...platformBase, ...face(fontFamilies.regular, '400'), fontSize: 16, lineHeight: 24 },
  caption: { ...platformBase, ...face(fontFamilies.regular, '400'), fontSize: 13, lineHeight: 18 },
  button: { ...platformBase, ...face(fontFamilies.semiBold, '600'), fontSize: 16, lineHeight: 20 },
};
```

```tsx
// File: src/design-system/theme/ThemeProvider.tsx
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState, type PropsWithChildren } from 'react';
import { useColorScheme } from 'react-native';
import { darkColors, lightColors, type ColorTokens } from './colors';
import { radius, spacing } from './spacing';
import { textStyles } from './typography';

export type ThemeOverride = 'system' | 'light' | 'dark';
export type ColorScheme = 'light' | 'dark';

export interface AppTheme {
  scheme: ColorScheme;
  colors: ColorTokens;
  text: typeof textStyles;
  spacing: typeof spacing;
  radius: typeof radius;
  override: ThemeOverride;
  setOverride: (override: ThemeOverride) => void;
}

const STORAGE_KEY = 'theme.override';
const ThemeContext = createContext<AppTheme | null>(null);

function isOverride(value: unknown): value is ThemeOverride {
  return value === 'system' || value === 'light' || value === 'dark';
}

interface ThemeProviderProps {
  initialOverride?: ThemeOverride;
  /** false in unit tests: no AsyncStorage reads/writes. */
  persist?: boolean;
}

export function ThemeProvider({ children, initialOverride = 'system', persist = true }: PropsWithChildren<ThemeProviderProps>) {
  const systemScheme = useColorScheme();
  const [override, setOverrideState] = useState<ThemeOverride>(initialOverride);

  useEffect(() => {
    if (!persist) return;
    let active = true;
    AsyncStorage.getItem(STORAGE_KEY)
      .then(value => {
        if (active && isOverride(value)) setOverrideState(value);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [persist]);

  const setOverride = useCallback(
    (next: ThemeOverride) => {
      setOverrideState(next);
      if (persist) AsyncStorage.setItem(STORAGE_KEY, next).catch(() => undefined);
    },
    [persist],
  );

  const scheme: ColorScheme = override === 'system' ? (systemScheme === 'dark' ? 'dark' : 'light') : override;
  const value = useMemo<AppTheme>(
    () => ({
      scheme,
      colors: scheme === 'dark' ? darkColors : lightColors,
      text: textStyles,
      spacing,
      radius,
      override,
      setOverride,
    }),
    [scheme, override, setOverride],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useAppTheme(): AppTheme {
  const theme = useContext(ThemeContext);
  if (!theme) throw new Error('useAppTheme must be used inside ThemeProvider');
  return theme;
}

/** `const styles = useThemedStyles(makeStyles)` with `makeStyles` declared at module level. */
export function useThemedStyles<T>(factory: (theme: AppTheme) => T): T {
  const theme = useAppTheme();
  return useMemo(() => factory(theme), [factory, theme]);
}
```

```tsx
// File: src/design-system/components/GradientBackground.tsx
import React, { useId, type PropsWithChildren } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import type { GradientToken } from '../theme/colors';

/** CSS linear-gradient angle → objectBoundingBox points (exact for square boxes; check wide boxes visually). */
export function cssAngleToPoints(degrees: number) {
  const radians = (degrees * Math.PI) / 180;
  const dx = Math.sin(radians) / 2;
  const dy = Math.cos(radians) / 2;
  return { x1: 0.5 - dx, y1: 0.5 + dy, x2: 0.5 + dx, y2: 0.5 - dy };
}

interface Props {
  gradient: GradientToken;
  borderRadius?: number;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}

export function GradientBackground({ gradient, borderRadius = 0, style, testID, children }: PropsWithChildren<Props>) {
  const id = `g${useId().replace(/[^A-Za-z0-9_-]/g, '')}`;
  const points = cssAngleToPoints(gradient.angle);
  return (
    <View testID={testID} style={[styles.container, { borderRadius }, style]}>
      <Svg style={StyleSheet.absoluteFill} width="100%" height="100%">
        <Defs>
          <LinearGradient id={id} {...points}>
            {gradient.stops.map(stop => (
              <Stop key={`${stop.offset}-${stop.color}`} offset={stop.offset} stopColor={stop.color} />
            ))}
          </LinearGradient>
        </Defs>
        <Rect x={0} y={0} width="100%" height="100%" fill={`url(#${id})`} />
      </Svg>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({ container: { overflow: 'hidden' } });
```

```tsx
// File: src/design-system/components/AppText.tsx
import React from 'react';
import { Text, type TextProps } from 'react-native';
import type { ColorTokens } from '../theme/colors';
import { useAppTheme } from '../theme/ThemeProvider';
import type { TextVariant } from '../theme/typography';

export interface AppTextProps extends TextProps {
  variant?: TextVariant;
  color?: keyof ColorTokens;
}

export function AppText({ variant = 'body', color = 'textPrimary', style, ...rest }: AppTextProps) {
  const { colors, text } = useAppTheme();
  return <Text {...rest} style={[text[variant], { color: colors[color] }, style]} />;
}
```

```tsx
// File: src/design-system/components/PrimaryButton.tsx
import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, type StyleProp, type ViewStyle } from 'react-native';
import { useAppTheme, useThemedStyles, type AppTheme } from '../theme/ThemeProvider';
import { AppText } from './AppText';

interface Props {
  title: string;
  onPress: () => void;
  testID: string;
  loading?: boolean;
  disabled?: boolean;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
}

export function PrimaryButton({ title, onPress, testID, loading = false, disabled = false, accessibilityLabel, style }: Props) {
  const styles = useThemedStyles(makeStyles);
  const { colors } = useAppTheme();
  const inactive = disabled || loading;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? title}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [styles.button, pressed && styles.pressed, disabled && styles.disabled, style]}>
      <AppText variant="button" color="onPrimary" style={loading ? styles.hidden : undefined}>
        {title}
      </AppText>
      {loading ? <ActivityIndicator testID={`${testID}.loading`} color={colors.onPrimary} style={StyleSheet.absoluteFill} /> : null}
    </Pressable>
  );
}

const makeStyles = (theme: AppTheme) =>
  StyleSheet.create({
    button: {
      minHeight: 48,
      paddingHorizontal: theme.spacing.m,
      borderRadius: theme.radius.button,
      backgroundColor: theme.colors.primary,
      alignItems: 'center',
      justifyContent: 'center',
    },
    pressed: { opacity: 0.85 },
    disabled: { opacity: 0.4 },
    hidden: { opacity: 0 },
  });
```

```tsx
// File: src/design-system/components/AppTextField.tsx
import EyeIcon from '@assets/icons/eye.svg';
import React, { useState } from 'react';
import { Pressable, StyleSheet, TextInput, View, type TextInputProps } from 'react-native';
import { useAppTheme, useThemedStyles, type AppTheme } from '../theme/ThemeProvider';
import { AppText } from './AppText';

interface Props extends Omit<TextInputProps, 'style' | 'secureTextEntry' | 'testID' | 'value' | 'onChangeText'> {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  testID: string;
  error?: string | null;
  secure?: boolean;
}

export function AppTextField({ label, value, onChangeText, testID, error, secure = false, ...inputProps }: Props) {
  const [revealed, setRevealed] = useState(false);
  const styles = useThemedStyles(makeStyles);
  const { colors } = useAppTheme();
  return (
    <View style={styles.container}>
      <View style={[styles.field, error ? styles.fieldError : null]}>
        <TextInput
          autoCapitalize="none"
          autoCorrect={false}
          placeholder={label}
          placeholderTextColor={colors.textSecondary}
          {...inputProps}
          testID={testID}
          accessibilityLabel={label}
          value={value}
          onChangeText={onChangeText}
          secureTextEntry={secure && !revealed}
          style={styles.input}
        />
        {secure ? (
          <Pressable
            testID={`${testID}.reveal`}
            accessibilityRole="button"
            accessibilityLabel={revealed ? 'Hide password' : 'Show password'}
            hitSlop={8}
            onPress={() => setRevealed(current => !current)}>
            <EyeIcon width={20} height={20} color={colors.textSecondary} />
          </Pressable>
        ) : null}
      </View>
      {error ? (
        <AppText variant="caption" color="error" testID={`${testID}.error`}>
          {error}
        </AppText>
      ) : null}
    </View>
  );
}

const makeStyles = (theme: AppTheme) =>
  StyleSheet.create({
    container: { gap: 6 },
    field: {
      height: 48,
      flexDirection: 'row',
      alignItems: 'center',
      gap: theme.spacing.s,
      paddingHorizontal: theme.spacing.m,
      borderRadius: theme.radius.button,
      borderWidth: 1,
      borderColor: theme.colors.border,
      backgroundColor: theme.colors.surface,
    },
    fieldError: { borderColor: theme.colors.error },
    // Single-line TextInput: a lineHeight shifts the text on iOS, so it is removed here.
    input: { ...theme.text.body, lineHeight: undefined, flex: 1, paddingVertical: 0, color: theme.colors.textPrimary },
  });
```

`assets/icons/eye.svg` (placeholder written by the overlay; replace with the extracted icon, keep
`currentColor` so the `color` prop tints it):

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
```

```ts
// File: src/types/svg.d.ts
declare module '*.svg' {
  import type React from 'react';
  import type { SvgProps } from 'react-native-svg';
  const content: React.FC<SvgProps>;
  export default content;
}
```

```tsx
// File: src/design-system/components/Toast.tsx
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type PropsWithChildren } from 'react';
import { Animated, StyleSheet } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useThemedStyles, type AppTheme } from '../theme/ThemeProvider';
import { AppText } from './AppText';

export type ToastKind = 'info' | 'error';
interface ToastState {
  id: number;
  message: string;
  kind: ToastKind;
}
interface ToastApi {
  show: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastApi | null>(null);
const VISIBLE_MS = 2500;

/** In-app toast above the navigator. Native formSheet screens are presented above it. */
export function ToastProvider({ children }: PropsWithChildren) {
  const [toast, setToast] = useState<ToastState | null>(null);
  const opacity = useRef(new Animated.Value(0)).current;
  const insets = useSafeAreaInsets();
  const styles = useThemedStyles(makeStyles);

  useEffect(() => {
    if (!toast) return;
    Animated.timing(opacity, { toValue: 1, duration: 150, useNativeDriver: true }).start();
    const timer = setTimeout(() => {
      Animated.timing(opacity, { toValue: 0, duration: 150, useNativeDriver: true }).start(() =>
        setToast(current => (current?.id === toast.id ? null : current)),
      );
    }, VISIBLE_MS);
    return () => clearTimeout(timer);
  }, [toast, opacity]);

  const show = useCallback((message: string, kind: ToastKind = 'info') => {
    setToast({ id: Date.now(), message, kind });
  }, []);
  const api = useMemo(() => ({ show }), [show]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      {toast ? (
        <Animated.View
          accessibilityLiveRegion="polite"
          style={[styles.toast, toast.kind === 'error' && styles.error, { bottom: insets.bottom + 24, opacity }]}>
          <AppText testID="toast.message" variant="caption" color="onPrimary">
            {toast.message}
          </AppText>
        </Animated.View>
      ) : null}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error('useToast must be used inside ToastProvider');
  return api;
}

const makeStyles = (theme: AppTheme) =>
  StyleSheet.create({
    toast: {
      position: 'absolute',
      left: theme.spacing.m,
      right: theme.spacing.m,
      padding: theme.spacing.m,
      borderRadius: theme.radius.card,
      backgroundColor: theme.colors.textPrimary,
      pointerEvents: 'none',
    },
    error: { backgroundColor: theme.colors.error },
  });
```

## Navigation and app root

```ts
// File: src/navigation/types.ts
import type { User } from '@/core/network/services/authService'; // clean: '@/domain/entities/User'

/** One entry per screen in Navigation_Flow.md; sheets are stack screens with presentation 'formSheet'. */
export type RootStackParamList = {
  Login: undefined;
  Home: { user: User };
  Transfer: undefined;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace ReactNavigation {
    // eslint-disable-next-line @typescript-eslint/no-empty-object-type
    interface RootParamList extends RootStackParamList {}
  }
}
```

```ts
// File: src/navigation/startRoute.ts
import type { InitialState } from '@react-navigation/native';
import type { LaunchOptions } from '@/app/launchOptions';
import type { User } from '@/core/network/services/authService'; // clean: '@/domain/entities/User'

/** Same sample data as the mocks, so a screen opened directly looks like the real flow. */
export const SAMPLE_USER: User = { id: 'u_1', firstName: 'Priya' };

/**
 * `start-route <value>` for visual QA: every screen and sheet in the inventory gets an entry,
 * including the routes underneath it (a sheet opens over its presenting screen).
 */
export function startRouteState(launch: LaunchOptions): InitialState | undefined {
  if (!launch.startRoute || !(__DEV__ || launch.uiTesting)) return undefined;
  switch (launch.startRoute) {
    case 'login':
      return { routes: [{ name: 'Login' }] };
    case 'home':
      return { routes: [{ name: 'Home', params: { user: SAMPLE_USER } }] };
    case 'transfer':
      return { routes: [{ name: 'Home', params: { user: SAMPLE_USER } }, { name: 'Transfer' }] };
    default:
      return undefined;
  }
}
```

```tsx
// File: src/navigation/RootNavigator.tsx
import { DarkTheme, DefaultTheme, NavigationContainer, type InitialState, type Theme } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import React, { useMemo } from 'react';
import { StatusBar } from 'react-native';
import { useAppTheme, type AppTheme } from '@/design-system/theme/ThemeProvider';
// clean: import from '@/presentation/<feature>/screens/...'
import { HomeScreen } from '@/features/home/screens/HomeScreen';
import { TransferSheet } from '@/features/home/screens/TransferSheet';
import { LoginScreen } from '@/features/login/screens/LoginScreen';
import type { RootStackParamList } from './types';

const Stack = createNativeStackNavigator<RootStackParamList>();

function navigationTheme(theme: AppTheme): Theme {
  const base = theme.scheme === 'dark' ? DarkTheme : DefaultTheme;
  return {
    ...base,
    colors: {
      ...base.colors,
      primary: theme.colors.primary,
      background: theme.colors.background,
      card: theme.colors.surface,
      text: theme.colors.textPrimary,
      border: theme.colors.border,
      notification: theme.colors.error,
    },
  };
}

export function RootNavigator({ initialState }: { initialState?: InitialState }) {
  const theme = useAppTheme();
  const navTheme = useMemo(() => navigationTheme(theme), [theme]);
  return (
    <NavigationContainer theme={navTheme} initialState={initialState}>
      <StatusBar barStyle={theme.scheme === 'dark' ? 'light-content' : 'dark-content'} />
      <Stack.Navigator
        initialRouteName="Login"
        screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.colors.background } }}>
        <Stack.Screen name="Login" component={LoginScreen} />
        <Stack.Screen name="Home" component={HomeScreen} options={{ gestureEnabled: false }} />
        <Stack.Screen
          name="Transfer"
          component={TransferSheet}
          options={{
            presentation: 'formSheet',
            sheetAllowedDetents: [0.5], // HTML sheet height / screen height
            sheetCornerRadius: theme.radius.sheet,
            sheetGrabberVisible: true,
            contentStyle: { backgroundColor: theme.colors.surface },
          }}
        />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
```

```tsx
// File: src/features/home/screens/TransferSheet.tsx   (clean: src/presentation/home/screens/)
import React from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText } from '@/design-system/components/AppText';
import { useThemedStyles, type AppTheme } from '@/design-system/theme/ThemeProvider';

/** Placeholder: replace with the sheet's real content from Screen_Specifications.md. */
export function TransferSheet() {
  const styles = useThemedStyles(makeStyles);
  return (
    <View style={styles.container}>
      <AppText variant="title1" testID="transfer.title" accessibilityRole="header">
        Transfer
      </AppText>
    </View>
  );
}

const makeStyles = (theme: AppTheme) => StyleSheet.create({ container: { padding: theme.spacing.l } });
```

```tsx
// File: src/app/App.tsx
import React, { useState } from 'react';
import { LogBox } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { ToastProvider } from '@/design-system/components/Toast';
import { ThemeProvider } from '@/design-system/theme/ThemeProvider';
import { RootNavigator } from '@/navigation/RootNavigator';
import { startRouteState } from '@/navigation/startRoute';
import { AppProviders } from './AppProviders';
import { parseLaunchOptions } from './launchOptions';

export interface AppProps {
  /** Initial property set by AppDelegate.swift / MainActivity.kt (AmberLaunchArgs). */
  launchArgs?: Record<string, string>;
}

export default function App({ launchArgs }: AppProps) {
  const [launch] = useState(() => {
    const options = parseLaunchOptions(launchArgs);
    if (options.uiTesting) LogBox.ignoreAllLogs(true); // no yellow boxes in tests or screenshots
    return options;
  });
  const [initialState] = useState(() => startRouteState(launch));

  return (
    <SafeAreaProvider>
      <ThemeProvider>
        <ToastProvider>
          <AppProviders launch={launch}>
            <RootNavigator initialState={initialState} />
          </AppProviders>
        </ToastProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
```

```tsx
// File: App.tsx   (project root; replaces the template file, index.js keeps importing './App')
export { default } from './src/app/App';
```

`src/app/AppProviders.tsx` is architecture-specific (Redux `Provider`, dependencies context, or
DI container). Each architecture file shows it.

## Test configuration (written by create_project.py)

```js
// File: jest.config.js
module.exports = {
  preset: 'react-native',
  setupFiles: ['<rootDir>/jest.setup.js'],
  testMatch: ['<rootDir>/__tests__/**/*.test.[jt]s?(x)'],
  moduleNameMapper: {
    '\\.svg$': '<rootDir>/__mocks__/svgMock.js',
    '^@/(.*)$': '<rootDir>/src/$1',
    '^@assets/(.*)$': '<rootDir>/assets/$1',
  },
  transformIgnorePatterns: [
    'node_modules/(?!((jest-)?react-native|@react-native(-community)?|@react-native-async-storage|@react-navigation|@reduxjs|react-redux|redux|reselect|immer|zustand)/?)',
  ],
};
```

```js
// File: jest.setup.js
jest.mock('react-native-keychain', () => {
  const store = new Map();
  return {
    ACCESSIBLE: { AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 'AccessibleAfterFirstUnlockThisDeviceOnly' },
    setGenericPassword: jest.fn(async (username, password, options) => {
      store.set((options && options.service) || 'default', { username, password, service: options && options.service });
      return { service: options && options.service, storage: 'mock' };
    }),
    getGenericPassword: jest.fn(async options => store.get((options && options.service) || 'default') || false),
    resetGenericPassword: jest.fn(async options => store.delete((options && options.service) || 'default')),
  };
});
jest.mock('@react-native-async-storage/async-storage', () =>
  require('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
```

```js
// File: __mocks__/svgMock.js
const React = require('react');
const { View } = require('react-native');
module.exports = function SvgMock(props) {
  return React.createElement(View, { testID: props.testID });
};
```

```tsx
// File: __tests__/doubles/renderWithProviders.tsx   (not a test: jest only runs *.test.ts(x))
import { render } from '@testing-library/react-native';
import React, { type ReactElement } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { ToastProvider } from '@/design-system/components/Toast';
import { ThemeProvider } from '@/design-system/theme/ThemeProvider';

export function renderWithProviders(ui: ReactElement) {
  return render(
    <SafeAreaProvider>
      <ThemeProvider persist={false} initialOverride="light">
        <ToastProvider>{ui}</ToastProvider>
      </ThemeProvider>
    </SafeAreaProvider>,
  );
}
```

```ts
// File: __tests__/core/mockDataContract.test.ts
import { ApiError } from '@/core/network/ApiError';
import { MockApiClient } from '@/core/network/MockApiClient';
import { validateEmail, validatePassword } from '@/core/utils/validators';
import { parseLaunchOptions } from '@/app/launchOptions';
// clean: import the DTO endpoint from '@/data/remote/authEndpoints'
import { AuthEndpoints } from '@/core/network/services/authService';

describe('mock data contract', () => {
  it('serves auth_login and decodes it', async () => {
    const client = new MockApiClient({ latencyMs: 0 });
    const response = await client.send(AuthEndpoints.login({ email: 'a@b.co', password: 'x' }));
    expect(response.user.firstName).toBe('Priya');
  });

  it('turns the invalid_credentials scenario into an http error, not unauthorized (public endpoint)', async () => {
    const client = new MockApiClient({ latencyMs: 0, scenarios: { auth_login: 'invalid_credentials' } });
    await expect(client.send(AuthEndpoints.login({ email: 'a@b.co', password: 'x' }))).rejects.toMatchObject({
      kind: 'http',
      status: 401,
      message: 'Email or password is incorrect',
    });
  });

  it('reports a missing mock file by name', async () => {
    const client = new MockApiClient({ latencyMs: 0, files: {} });
    await expect(client.send(AuthEndpoints.login({ email: 'a@b.co', password: 'x' }))).rejects.toBeInstanceOf(ApiError);
  });
});

describe('validators', () => {
  it('uses the HTML copy', () => {
    expect(validateEmail('')).toBe('Please enter your email');
    expect(validateEmail('priya@')).toBe('Please enter a valid email');
    expect(validateEmail(' priya@example.com ')).toBeNull();
    expect(validatePassword('short')).toBe('Password must be at least 8 characters');
    expect(validatePassword('password123')).toBeNull();
  });
});

describe('launch options', () => {
  it('parses flags, scenarios and routes', () => {
    const options = parseLaunchOptions({
      'use-mock-api': 'true',
      'mock-scenario': 'auth_login=invalid_credentials,accounts=empty',
      'start-route': 'home',
    });
    expect(options.useMockApi).toBe(true);
    expect(options.uiTesting).toBe(false);
    expect(options.mockScenarios).toEqual({ auth_login: 'invalid_credentials', accounts: 'empty' });
    expect(options.startRoute).toBe('home');
  });
});
```

App-level smoke test: the real `App` with launch arguments, `MockApiClient` and the native stack
(jest renders `react-native-screens` as plain host views). Runs in a second, catches broken wiring
(providers, navigator, mock index, launch-option parsing) before any simulator is involved.

```tsx
// File: __tests__/app/appFlow.test.tsx
import { fireEvent, render, screen } from '@testing-library/react-native';
import React from 'react';
import App from '../../App';

const MOCK = { 'use-mock-api': 'true', 'ui-testing': 'true' };

it('logs in with the mock API and greets the user', async () => {
  render(<App launchArgs={MOCK} />);
  fireEvent.changeText(await screen.findByTestId('login.email'), 'priya@example.com');
  fireEvent.changeText(screen.getByTestId('login.password'), 'password123');
  fireEvent.press(screen.getByTestId('login.submit'));
  expect((await screen.findByTestId('home.greeting', {}, { timeout: 3000 })).props.children).toBe('Hi, Priya');
});

it('shows the server message for the invalid_credentials scenario', async () => {
  render(<App launchArgs={{ ...MOCK, 'mock-scenario': 'auth_login=invalid_credentials' }} />);
  fireEvent.changeText(await screen.findByTestId('login.email'), 'priya@example.com');
  fireEvent.changeText(screen.getByTestId('login.password'), 'wrongpass1');
  fireEvent.press(screen.getByTestId('login.submit'));
  expect((await screen.findByTestId('login.formError', {}, { timeout: 3000 })).props.children).toBe(
    'Email or password is incorrect',
  );
});

it('opens a sheet directly with start-route', async () => {
  render(<App launchArgs={{ ...MOCK, 'start-route': 'transfer' }} />);
  expect(await screen.findByTestId('transfer.title')).toBeTruthy();
  // Screens covered by another screen are aria-hidden; RNTL skips them unless asked.
  expect(screen.getByTestId('home.greeting', { includeHiddenElements: true })).toBeTruthy();
});
```

E2E flows (`e2e/*.yaml`, Maestro) are identical for every architecture because they only use
`testID`s; each architecture file repeats the Login flows for completeness.
