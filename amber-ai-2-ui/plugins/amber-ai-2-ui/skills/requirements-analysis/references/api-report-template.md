# API_Analysis_Report.md template (API documents uploaded)

```markdown
# API analysis and integration report — <App name>

Documents analysed: <file names, format, version>
Live testing: <Not performed: documents analysed only | Read-only (GET) against <base URL> on <date> | Full against <staging URL> on <date>>
Credentials: supplied via environment variable <NAME> (value not recorded) | none

## 1. Summary
| Endpoints documented | Used by the UI | Tested live | Working | Not working | Not verified | Mapping issues |
|---|---|---|---|---|---|---|

## 2. Non-working APIs
Only endpoints that were actually called and failed are listed. Endpoints that were not called are in section 3.
| ID | Method | Endpoint | Screen(s) | Result | HTTP | Observed problem | Expected (per docs) | Severity |
|---|---|---|---|---|---|---|---|---|
| API-01 | GET | /v1/statements | Statements (S12) | SERVER_ERROR | 500 | Returns {"error":"boom"} for a valid account | 200 with statement list | Blocker |
| API-02 | GET | /v1/accounts/{id} | Home (S05) | SCHEMA_MISMATCH | 200 | `balance` is a string; `iban` missing | number; iban string | Major |

## 3. Endpoint inventory
| Method | Endpoint | Purpose | Auth | Screens | Live result |
|---|---|---|---|---|---|
| GET | /v1/profile | Current user | Bearer | Home, Profile | OK · 120 ms |
| POST | /v1/transfers | Create transfer | Bearer | Transfer confirm | Not verified (write call, no approval) |

## 4. Screen → API sequence
| Screen | Calls (in order) | Trigger | Notes |
|---|---|---|---|
| Login | POST /auth/login → GET /v1/profile | Tap "Log in" | token stored in Keychain |

## 5. UI field → API field mapping (dynamic fields only; static text excluded)
| Screen | UI field (as shown) | Endpoint | Response path | UI type | API type | Transform | Status |
|---|---|---|---|---|---|---|---|
| Home | Greeting name "Hi, Priya" | GET /v1/profile | firstName | String | string | none | Mapped |
| Home | Balance "$1,240.00" | GET /v1/accounts/{id} | balance | Decimal | string | parse + currency format with `currency` | Type mismatch |
| Home | Last login "Today 9:41" | — | — | Date | — | — | Missing in API |

### Missing request parameters
| Screen | UI collects / needs | Endpoint | Problem |

### API data not used by the UI
| Endpoint | Field | Note |

## 6. Documentation issues
| ID | Endpoint | Issue (missing schema, inconsistent naming, undocumented errors, no pagination, …) | Severity |

## 7. Auth and security observations
## 8. Recommendations for the backend team
## 9. Open questions
| # | Question | Endpoint/screen | Suggested default |
```
