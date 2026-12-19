# Sprint log

A record of what each sprint planned and what actually happened. Sprint goals and requirements live in the [project plan](project-plan.md); live issue status lives in GitHub Issues.

## How to use this log

- **At sprint start:** add a section for the sprint with its goal, capacity and planned issues, each with an estimate in hours. Create the matching GitHub issues and record their numbers.
- **During the sprint:** when an issue closes, update its row here in the same sitting: status, closed date and actual hours. Never edit the estimate or created date after planning, so planned and actual can be compared honestly at the end.
- **At sprint end:** mark any unfinished issues as carried over or dropped, then complete the review.

Every issue must meet the [Definition of Done](definition-of-done.md) before it is closed.

**Status values:** Open, Done, Carried over (moved to the next sprint), Dropped (no longer needed, with the reason in the review).

---

## Sprint 1: data spike and project setup

- **Dates:** 11 to 18 December 2026
- **Goal:** Download all four data sources for every local authority, define what each measure means, and set up the repository with packaging and linting.
- **Capacity:** 20 to 30 hours.

> Issue tracking started part-way through this sprint, on 15 December. Work finished before then is listed separately below, and the issue table was planned on that date.

### Done before issue tracking started

| Work | Branch | Merged into `development` |
|---|---|---|
| Line endings, ignore rules and branching model | `chore/s1-project-scaffold` | 12 Dec |
| Installable package, runtime dependencies and `lle` command | `chore/s1-package-skeleton` | 13 Dec |
| Ruff linting and formatting, pre-commit hooks | `chore/s1-linting` | 14 Dec |

### Planned issues

Issue numbers match the GitHub issues in the S1 milestone.

| # | Issue | Req | Priority | Estimate (h) | Created | Status | Closed | Actual (h) |
|---|---|---|---|---|---|---|---|---|
| #1 | Set up issue tracking: definition of done, issue template, sprint log, milestones and labels | NFR-08 | Must | 2 | 15 Dec | Done | 15 Dec | 2.5 |
| #2 | Shared Nomis client that downloads a dataset and saves the raw response with metadata | FR-01 to FR-03, NFR-16 | Must | 4 | 15 Dec | Done | 19 Dec | 3.5 |
| #3 | Download APS unemployment rate 16+ (`NM_17_5`, variable 83) for all local authorities | FR-01 | Must | 2 | 15 Dec | Open | | |
| #4 | Download Claimant Count (`NM_162_1`) on April 2023 local authorities | FR-02 | Must | 1.5 | 15 Dec | Open | | |
| #5 | Download ONS model-based unemployment estimates (`NM_127_1`) | FR-03 | Must | 1.5 | 15 Dec | Open | | |
| #6 | Census 2021 client and economic activity by local authority | FR-04 | Must | 4 | 15 Dec | Open | | |
| #7 | Write the estimand and period pairing, and a first geography match across sources | FR-05 | Must | 3 | 15 Dec | Open | | |
| #8 | Define the Confidence measures and read the ONS model-based methodology; start the data notes | FR-09, NFR-12 | Must | 3 | 15 Dec | Open | | |
| #9 | Smoke tests for the package and command line | NFR-06 | Should | 1 | 15 Dec | Done | 15 Dec | 1 |

**Planned total:** 22 hours.

### Review

Fill in on 18 December.

- **Done:**
- **Carried over, and why:**
- **Added mid-sprint:**
- **Estimate vs actual:**
- **Went well:**
- **Did not go well:**
- **Change next sprint:**
- **Release:** `v0.1`

---

## Change log

| Date | Change |
|---|---|
| 15 Dec 2026 | Log created with the Sprint 1 plan. |
| 15 Dec 2026 | Sprint 1 issue numbers recorded; #1 and #9 closed (actual hours estimated afterwards, as time was not logged). |
| 19 Dec 2026 | #2 closed (actual hours estimated afterwards). |
