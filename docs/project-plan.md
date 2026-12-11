# Local Labour Estimates: Project Plan

Sprint plan, requirements and tracking. Version 0.1, created 2026-12-11. Update the **Status** columns and the review log at the end of each sprint.

**Status values:** `Not started` · `In progress` · `Done` · `Blocked` · `Cut`
**Priority (MoSCoW):** Must · Should · Could

---

## 1. Purpose and scope

Local-authority labour market estimates from a survey with falling response rates are noisy and possibly biased. This project asks whether combining the survey with near-complete administrative data (claimant count) and Census 2021 characteristics gives more accurate local estimates with honest uncertainty, and where a limited follow-up budget would help most.

**In scope**
- A reproducible data pipeline for three area-level sources, joined on local authority.
- Direct, model-based (Fay-Herriot) and composite estimators, with uncertainty and coverage checks against a Census 2021 benchmark.
- A response-propensity comparison of weighting methods.
- A **simulated** follow-up allocation experiment.
- Two dashboards (pipeline monitoring, results) and a short written paper.

**Out of scope**
- Individual-level APS microdata (not used; only published area-level tables).
- Any claim that simulated results describe real survey behaviour.

**Real vs synthetic.** Area-level estimates use real published data. The follow-up allocation experiment, and any non-response simulation, use synthetic data and are labelled as such everywhere they appear.

## 2. Research question and success criteria

*Question:* can survey + admin + Census information give better local labour market estimates than the survey alone, and can we quantify how much better?

Success is measured, not assumed:
- [ ] Direct, composite and model-based estimates are compared on the same areas using the same benchmark and the same metrics.
- [ ] Empirical interval coverage is reported against the benchmark, with its caveats stated.
- [ ] Every estimate ships with an uncertainty measure and its assumptions.
- [ ] The full pipeline rebuilds from raw data with one command.
- [ ] Each method can be explained, from the maths to the code, by the author.

## 3. Sprint calendar

One-week sprints, each ending on a Friday. Hours assume 20-30 h/week, lighter over the holidays.

| Sprint | Dates | Hours | Goal | Exit criteria | Status |
|---|---|---|---|---|---|
| **S1** | 11-18 Dec | 20-30 | Data-access spike and raw ingest | APS, Claimant Count and Census pulled for all local authorities; raw files saved; geography/period notes written; APS "Confidence" measure defined | Not started |
| **S2** | 18-25 Dec | 10-15 (Christmas) | Pipeline foundations | DuckDB staging tables and marts; pandera tests; one-command run; run-log table | Not started |
| **S3** | 25 Dec-1 Jan | 10-15 (New Year) | Direct estimates and maths foundations | Direct estimates with intervals; maths notes on estimators, bias/variance, CLT; paper outline | Not started |
| **S4** | 1-8 Jan | 20-30 | Composite and Fay-Herriot | Synthetic and composite estimators; Fay-Herriot fitted with shrinkage diagnostics | Not started |
| **S5** | 8-15 Jan | 20-30 | Validation and MVP | Coverage vs benchmark; sensitivity analyses; R `survey` cross-check; results dashboard v1. **MVP checkpoint** | Not started |
| **S6** | 15-22 Jan | 20-30 | Propensity, allocation, monitoring | Weighting comparison; simulated allocation experiment; pipeline-monitoring dashboard | Not started |
| **S7** | 22-29 Jan | 20-30 | Hardening and delivery | CI, Docker, README, paper draft, presentation rehearsal; buffer for slips | Not started |

**Minimum viable version (end of S5):** pipeline, direct vs Fay-Herriot comparison, coverage checks, one dashboard, README.

**Cut order if behind:** (1) simulated allocation (FR-15), (2) propensity comparison (FR-14), (3) monitoring dashboard (FR-17). Never cut validation (FR-11) or documentation (NFR-02, NFR-08).

## 4. Functional requirements

### Pipeline

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-01 | Ingest APS (Nomis `NM_17_5`) for all local authorities and the latest periods; keep raw responses unchanged | Must | S1 | Not started |
| FR-02 | Ingest Claimant Count (Nomis `NM_162_1`) on the April 2023 local-authority geography | Must | S1 | Not started |
| FR-03 | Ingest Census 2021 economic activity (ONS API, population type `UR`, area type `ltla`, variable `activity_last_week`) | Must | S1 | Not started |
| FR-04 | Build a geography and period lookup aligning the three sources; list unmatched areas explicitly, never drop silently | Must | S1-S2 | Not started |
| FR-05 | Produce cleaned staging tables and analysis-ready marts in DuckDB | Must | S2 | Not started |
| FR-06 | Data-quality tests (pandera): schema, value ranges, duplicates, row counts | Must | S2 | Not started |
| FR-07 | Run the whole pipeline with one command; each step logs row counts, duration and test results to a run-log table | Must | S2 | Not started |

### Methodology

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-08 | Direct estimates with intervals; approximate sampling variance derived from the published interval | Must | S3 | Not started |
| FR-09 | Synthetic (regression) and composite estimators | Should | S4 | Not started |
| FR-10 | Fay-Herriot model with shrinkage diagnostics | Must | S4 | Not started |
| FR-11 | Compare error and interval coverage against the Census 2021 benchmark, stating the definition and timing caveats | Must | S5 | Not started |
| FR-12 | Sensitivity analyses: variance assumption, period choice, covariate set | Should | S5 | Not started |
| FR-13 | Cross-check key estimates against the R `survey` package | Should | S5 | Not started |

### Response and optimisation

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-14 | Response-propensity model; compare post-stratification, raking and propensity weighting; logistic vs gradient boosting; calibration checks. Use the Understanding Society teaching data only if it supports this, otherwise synthetic non-response | Should | S6 | Not started |
| FR-15 | Simulated follow-up allocation (bandit vs simple baselines) in a synthetic environment, labelled synthetic | Could | S6 | Not started |

### Analytics and learning

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-16 | Results dashboard: direct vs model estimates, uncertainty, value of extra follow-up | Should | S5-S6 | Not started |
| FR-17 | Pipeline-monitoring dashboard: freshness, row counts, failed tests | Should | S6 | Not started |
| FR-18 | Maths notes in the author's own words: estimators, bias/variance, CLT, raking, Bayesian updating, MDPs | Must | S3-S7 | Not started |
| FR-19 | Written paper on method, results and limitations | Should | S7 | Not started |

## 5. Non-functional requirements

| ID | Category | Requirement | How it is checked | Status |
|---|---|---|---|---|
| NFR-01 | Reproducibility | A fresh clone plus one command rebuilds all outputs from raw data; dependencies and random seeds are pinned | Run it on a clean checkout | Not started |
| NFR-02 | Transparency | README states what is real vs synthetic and what the author did; synthetic outputs are labelled where shown | Read the README and every chart title | Not started |
| NFR-03 | Data governance | No raw, licensed or personal data in the repo; licence recorded per source | `git ls-files` review; data-source table | Not started |
| NFR-04 | Code quality | Docstring on every module and function (what, inputs, outputs, why); comments on non-obvious steps; formatter and linter pass | Ruff in CI | Not started |
| NFR-05 | Testing | Known-answer unit tests for key estimators; CI runs tests and lint on every push | GitHub Actions green | Not started |
| NFR-06 | Portability | Docker image builds and runs the pipeline | `docker build` and run | Not started |
| NFR-07 | Performance | Full pipeline runs in a reasonable time on a laptop (target to be set after S2) | Run-log duration | Not started |
| NFR-08 | Documentation | Data dictionary, methods note, decision log and architecture diagram | Files exist and are current | Not started |
| NFR-09 | Maintainability | A new teammate can run the project from a one-page quick start | Dry-run the quick start | Not started |
| NFR-10 | Statistical honesty | Every estimate has an uncertainty measure; assumptions and limitations are documented | Methods note review | Not started |
| NFR-11 | Security | No secrets, tokens or credentials committed | Secret scan; `.gitignore` check | Not started |

## 6. Data sources

Status as verified on 2026-12-11. Re-check each before relying on it.

| Source | Role | Access | Verified | Key caveat |
|---|---|---|---|---|
| Annual Population Survey, Nomis `NM_17_5` | Direct survey estimates | Nomis API; 25,000-cell limit per csv download | Live; measures include Variable, Numerator, Denominator, Confidence | Published intervals only, no design information; confirm what "Confidence" means |
| Claimant Count, Nomis `NM_162_1` | Administrative auxiliary data | Nomis API | Live | New data only on April 2023 local authorities; older versions end Dec 2025 |
| Census 2021, ONS API | Benchmark and covariates | ONS API (beta) | Live; `ltla` area type, `activity_last_week` variable | Self-reported, March 2021 reference week, definition differs from ILO, disclosure control |
| Understanding Society COVID-19 Teaching Dataset (UK Data Service SN 9019) | Optional response-propensity branch | Free registration and End User Licence | Not downloaded yet | Different survey from APS; local-authority identifier unconfirmed; do not commit data |
| Synthetic data | Non-response simulation, allocation environment | Generated in the repo | n/a | Must be labelled synthetic wherever shown |

Licence terms (Open Government Licence for ONS and Nomis data) still need confirming on each dataset page.

## 7. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Holiday sprints (S2, S3) have less capacity | Schedule slips | Light scope in S2 and S3; S7 is a buffer; follow the cut order |
| APS "Confidence" definition unclear | Wrong variance in the model | Confirm in the technical notes in S1; record the assumption |
| Census and APS differ in definition and timing | Benchmark misleads | Treat Census as a benchmark with caveats, not as truth; document in methods |
| Teaching dataset cannot join to local authority | Propensity branch unusable | Fall back to synthetic non-response, clearly labelled |
| Nomis geography changes | Joins break | Pin the geography type; test the lookup |
| ONS API is beta and may change | Ingest breaks | Cache raw responses; pin request parameters |
| Scope creep | Unfinished core | Follow the cut order; scope changes go in the decision log |

## 8. Ways of working

- **Cadence:** plan at sprint start, check mid-sprint, review and retrospective at the end (Fridays).
- **Tracking:** one GitHub milestone per sprint (`S1` to `S7`) and one issue per requirement ID. Keep this document's Status columns in step with the issues.
- **Definition of done:** works end to end, has tests where it computes something, has docstrings, is documented, passes CI, and the author can explain it.
- **Commits:** small, plain-language messages; one logical change each.

## 9. Sprint review log

Fill in at the end of each sprint.

| Sprint | Planned | Done | Slipped | What I learned | Changes for next sprint |
|---|---|---|---|---|---|
| S1 | | | | | |
| S2 | | | | | |
| S3 | | | | | |
| S4 | | | | | |
| S5 | | | | | |
| S6 | | | | | |
| S7 | | | | | |

## 10. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-12-11 | Orchestration: plain Python command-line tool with a run-log table; Prefect optional later | Simple, explainable, feeds the monitoring dashboard |
| 2026-12-11 | Python first; R only to cross-check against `survey` | Keeps one main language; R used for an independent check |
| 2026-12-11 | Understanding Society data optional; synthetic fallback | Different survey; local-authority identifier unconfirmed |
