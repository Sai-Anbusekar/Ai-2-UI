# UI_UX_Gap_Analysis.md template

```markdown
# UI/UX gap analysis — <App name>

Based on: HTML design <file> inspected on <date> (N screens, N states). Evidence: HTML_Analysis/Screenshots.

## Summary
| Severity | Missing flows | Missing states | Confusing flows | Inconsistencies | Platform / a11y | Total |
|---|---|---|---|---|---|---|
| Blocker | 1 | 0 | 0 | 0 | 0 | 1 |
| Major   | … |
| Minor   | … |

Top 3 issues to resolve before release: …

## 1. Missing flows
| ID | Screen | Gap | Evidence | Impact | Recommendation | Native app meanwhile | Severity |
|---|---|---|---|---|---|---|---|
| UX-01 | Home (S05) | Bell icon does nothing; no notifications screen | interaction log row 23, 05_home__initial.png | Users expect notifications | Add Notifications list or remove the icon | Icon kept, no action, TODO linked to UX-01 | Major |

## 2. Missing states (loading / empty / error / offline / permissions)
| ID | Screen | Missing state | Why it is needed | Recommendation | Native app meanwhile | Severity |

## 3. Confusing flows
| ID | Flow | What is confusing | Evidence | Recommendation | Severity |

## 4. Visual and interaction inconsistencies
| ID | Where | Inconsistency | Values seen | Recommendation | Severity |

## 5. iOS platform fit
| ID | Screen | Issue | iOS convention | Recommendation | Severity |

## 6. Accessibility
| ID | Screen | Issue | Measured (e.g. contrast 3.1:1) | Requirement | Recommendation | Severity |

## 7. Story coverage (only when user stories were provided)
| Story | Screen(s) | Status: covered / not in UI / partial | Note |

## 8. Open questions for product / design
| # | Question | Why it matters | Suggested default |
```
