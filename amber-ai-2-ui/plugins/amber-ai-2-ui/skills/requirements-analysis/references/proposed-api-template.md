# Proposed_API_Specification.md template (no API documents)

```markdown
# Proposed API specification — <App name>

> **Status: PROPOSED.** Derived from the HTML design and user stories on <date>. This is not an
> existing backend. The app currently runs on mock data that follows this contract exactly, so a
> real backend that implements it can be connected by switching the API environment.

## Conventions
- Base URL: `{{baseUrl}}/v1`. JSON over HTTPS, UTF-8, camelCase fields, ISO-8601 dates in UTC.
- Auth: `Authorization: Bearer <accessToken>` on every endpoint except those marked public.
- Money: `{ "amount": "1240.00", "currency": "USD" }` (decimal string, no floats).
- Pagination: `?cursor=&limit=` → `{ "items": [...], "nextCursor": "..." | null }`.
- Error model (all non-2xx):
  `{ "code": "VALIDATION_FAILED", "message": "Readable message", "fieldErrors": [{"field": "email", "message": "…"}], "traceId": "…" }`

## Endpoint summary
| # | Method | Path | Purpose | Screens | Auth |
|---|---|---|---|---|---|
| 1 | POST | /auth/login | Sign in | Login | public |

## 1. POST /auth/login
**Purpose:** … **Used by:** Login (S02) → on success navigate to Home (S05)

**Headers:** `Content-Type: application/json`

**Request body**
| Field | Type | Required | Validation | UI source |
|---|---|---|---|---|
| email | string | yes | email format | Login › Email field |

```json
{ "email": "priya@example.com", "password": "••••••••" }
```

**200 OK**
| Field | Type | Description | UI usage |
```json
{ "accessToken": "…", "refreshToken": "…", "expiresIn": 3600, "user": { "id": "u_123", "firstName": "Priya" } }
```

**Errors:** 400 VALIDATION_FAILED · 401 INVALID_CREDENTIALS ("Email or password is incorrect" shown under the form) · 423 ACCOUNT_LOCKED · 500

**Mock files:** `MockData/auth_login.json`, `auth_login__invalid_credentials.json`

(repeat for every endpoint)

## UI field → API field mapping (dynamic fields only)
| Screen | UI field | Endpoint | Response path | Type | Format |

## Call sequence per flow
| Flow | Sequence |

## Open questions for the backend team
```

`proposed_api.openapi.json` must describe the same endpoints and schemas (OpenAPI 3.0.3, valid JSON,
`components.schemas` for every model, `securitySchemes.bearerAuth`).
