# User_Stories.md template

```markdown
# User stories — <App name>

Mode: generated from the HTML design | validated (user-provided) | validated + gaps generated
Source: <files>, HTML inspection <date>. Roles: <Guest, Customer, …>

## Coverage
| Epic | Stories | Screens covered | Must / Should / Could |
|---|---|---|---|

## Epic E1 — Authentication

### US-01 Sign in with email and password
**As a** registered customer **I want** to sign in with my email and password **so that** I can see my accounts.

- Priority: Must · Screens: Login (S02), Home (S05) · APIs: POST /auth/login, GET /v1/profile
- Preconditions: app installed, user has an account, not signed in

**Acceptance criteria**
| # | Type | Given | When | Then |
|---|---|---|---|---|
| AC1 | Positive | I am on Login with a valid email and password entered | I tap "Log in" | I see Home with my first name in the greeting |
| AC2 | Negative | the email field is empty | I tap "Log in" | I see "Please enter your email" under the email field and stay on Login |
| AC3 | Negative | the credentials are wrong | I tap "Log in" | I see "Email or password is incorrect" and the password field is cleared |
| AC4 | Navigation | I am on Login | I tap "Forgot password?" | Forgot password opens; back returns to Login with the email kept |

**Assumptions:** lockout rules are unknown (open question Q3).
**Open questions:** …

(repeat per story; error and empty flows get their own stories or criteria)

## Validation report (provided / partial mode only)
| Story | Screens | Status: supported / not in UI / partially supported / conflicts | Gaps in acceptance criteria | Note |

### UI behaviour without a story
| Screen | Behaviour | Suggested story |

## Functional requirements derived from the stories
| ID | Requirement | Stories |

## Open questions
| # | Question | Story | Suggested default |
```
