# Pipeline

How the raw downloads become the tables the models use. For what each source is and how it was downloaded, see the [data notes](data-notes.md).

## 1. Layers

| Layer | What it holds | Where | Built by | Status |
|---|---|---|---|---|
| Raw files | Each download exactly as received, with a `.meta.json` record | `data/raw/` | `lle download <source>` | Done |
| Staging tables | One typed table per raw file, every row kept | DuckDB, `stg_*` tables | `local_labour_estimates.staging` | Done (#12) |
| Analysis mart | One row per area and period, all sources joined | DuckDB | — | #13 |
| Data-quality checks | Schema, value ranges, duplicates and row counts | Staging tables and mart | — | #14 |
| One-command run | Every step in order, with a run log | `lle run` | — | #15 |

Each layer is built only from the one before it, so the whole database can be deleted and rebuilt from the raw files.

## 2. Database

All tables live in one DuckDB file, `data/processed/local_labour.duckdb`, relative to the project root. It is derived data, so it is git-ignored (`*.duckdb`) and never committed. `local_labour_estimates.database.connect()` opens it and creates the folder if needed.

Until `lle run` exists (#15), build the staging tables from the project root with:

```
uv run python -c "from local_labour_estimates.database import connect; from local_labour_estimates.staging import stage_nomis; print(stage_nomis(connect()))"
```

## 3. Staging tables

Rules that apply to every staging table:

- **Nothing is filtered or adjusted.** Every raw row becomes one row, and values are as published. The 11 Northern Ireland areas stay in `stg_claimant`; matching areas across sources is the mart's job.
- **Blank values are NULL, never zero.** Nomis leaves a value blank when it does not publish it, and the status says why (see [data notes, section 6.2](data-notes.md#62-status-codes)). In the real files every blank has a status other than `A`, and every `A` row has a value.
- **Malformed values fail.** Every column is read as text and converted with `CAST`, which raises an error on a value that does not fit its type. A row with the wrong number of fields, or a missing column, also fails.
- **Row counts are checked.** Each table's row count must equal the `row_count` in its raw file's metadata.
- **Dropped columns are checked.** A column left out because every row should hold one value is checked to hold only that value (section 4).
- **Rebuilds replace, all or none.** Tables are rebuilt with `CREATE OR REPLACE TABLE`, so running twice gives the same result. `stage_nomis` first checks that every download is complete, listing each `lle download` still needed, then rebuilds all three tables in one transaction: they always come from the same downloads, and if any file fails, none of the tables change. `stage_table` rebuilds a single table the same way.

### `stg_aps`

From `nomis/aps_unemployment_rate.csv` (Nomis `NM_17_5`). One row per period, area and measure, all for variable 83, "Unemployment rate - aged 16+".

| Column | Type | Meaning | Raw column |
|---|---|---|---|
| `period_end` | DATE | First day of the 12-month period's last month: `2026-06-01` for July 2025 to June 2026. Nomis codes the period as `2026-06`. Compares directly with `stg_claimant.month` | `DATE_CODE` |
| `period_name` | VARCHAR | The period in words, for example `Jul 2025-Jun 2026` | `DATE_NAME` |
| `area_code` | VARCHAR | Local authority code, April 2023 boundaries, for example `E06000005` | `GEOGRAPHY_CODE` |
| `area_name` | VARCHAR | Local authority name, for example `Darlington` | `GEOGRAPHY_NAME` |
| `measure_code` | INTEGER | 20599 = the rate (%); 21001 = numerator; 21002 = denominator; 21003 = confidence, the half-width of the approximate 95% interval in percentage points | `MEASURES` |
| `measure_name` | VARCHAR | `Variable`, `Numerator`, `Denominator` or `Confidence` | `MEASURES_NAME` |
| `value` | DOUBLE | The published value; NULL where none is published | `OBS_VALUE` |
| `status` | VARCHAR | `A` for a normal value; otherwise why the value is NULL | `OBS_STATUS` |
| `status_name` | VARCHAR | Nomis's description of the status | `OBS_STATUS_NAME` |

### `stg_claimant`

From `nomis/claimant_count.csv` (Nomis `NM_162_1`). One row per month, area and measure, for all genders and ages 16+.

| Column | Type | Meaning | Raw column |
|---|---|---|---|
| `month` | DATE | First day of the month counted, for example `2026-06-01` | `DATE_CODE` |
| `area_code` | VARCHAR | Local authority code, April 2023 boundaries | `GEOGRAPHY_CODE` |
| `area_name` | VARCHAR | Local authority name | `GEOGRAPHY_NAME` |
| `measure_code` | INTEGER | 1 = claimant count; 2 = as a % of residents aged 16–64; 3 = as a % of economically active residents aged 16+ | `MEASURE_CODE` |
| `measure_name` | VARCHAR | Nomis's name for the measure | `MEASURE_NAME` |
| `value` | DOUBLE | The published value; NULL where none is published | `OBS_VALUE` |
| `status` | VARCHAR | `A` for a normal value; `Q` where it is missing | `OBS_STATUS` |
| `status_name` | VARCHAR | Nomis's description of the status | `OBS_STATUS_NAME` |

### `stg_model_based`

From `nomis/model_based_unemployment.csv` (Nomis `NM_127_1`). One row per period, area, item and measure.

| Column | Type | Meaning | Raw column |
|---|---|---|---|
| `period_end` | DATE | First day of the period's last month, as in `stg_aps` | `DATE_CODE` |
| `period_name` | VARCHAR | The period in words | `DATE_NAME` |
| `area_code` | VARCHAR | Local authority code, April 2023 boundaries | `GEOGRAPHY_CODE` |
| `area_name` | VARCHAR | Local authority name | `GEOGRAPHY_NAME` |
| `item_code` | INTEGER | 1 = unemployment count; 2 = unemployment rate (%), both model based | `ITEM_CODE` |
| `item_name` | VARCHAR | Nomis's name for the item | `ITEM_NAME` |
| `measure_code` | INTEGER | 20100 = the estimate; 20701 = confidence, taken to be the half-width of the 95% interval ([data notes, section 6.1](data-notes.md#61-what-the-published-confidence-value-is)) | `MEASURES` |
| `measure_name` | VARCHAR | `Value` or `Confidence` | `MEASURES_NAME` |
| `value` | DOUBLE | The published value; NULL where none is published | `OBS_VALUE` |
| `status` | VARCHAR | `A` for a normal value; `Q` where it is missing | `OBS_STATUS` |
| `status_name` | VARCHAR | Nomis's description of the status | `OBS_STATUS_NAME` |

## 4. Raw columns left out

Each was checked on the December 2026 downloads.

| Raw columns | Why they are left out |
|---|---|
| `GEOGRAPHY`, `MEASURE`, `ITEM` | Nomis internal IDs, one to one with the codes that are kept |
| `DATE` | Identical to `DATE_CODE` |
| `DATE_NAME` (Claimant Count) | The month in words, which `month` gives |
| `*_TYPE`, `*_TYPECODE`, `*_SORTORDER` | Display descriptors |
| `URN`, `RECORD_OFFSET`, `RECORD_COUNT` | Record locators. The row count is checked against the metadata instead |
| `VARIABLE` (APS), with its name and code columns | Fixed by the query. Every rebuild checks it is `83` |
| `GENDER`, `AGE`, `MEASURES` (Claimant Count), with their name and code columns | Fixed by the query. Every rebuild checks they are `0`, `0` and `20100` |
| `OBS_CONF`, `OBS_CONF_NAME` | Always `F`, free for publication. Every rebuild checks this |

## 5. Results on the real files

Staged on 27 December 2026 from the downloads of 19 and 26 December. All three tables build in about 0.2 seconds.

| Table | Rows | Metadata `row_count` | Areas | NULL values | Rows by status |
|---|---|---|---|---|---|
| `stg_aps` | 5,600 | 5,600 | 350 | 1,173 | A 4,427 · F 586 · G 560 · Q 16 · B 9 · H 2 |
| `stg_claimant` | 32,490 | 32,490 | 361 | 360 | A 32,130 · Q 360 |
| `stg_model_based` | 5,600 | 5,600 | 350 | 208 | A 5,392 · Q 208 |

- Every NULL value has a status other than `A`, and the counts of published values by period match [data notes, section 5](data-notes.md#5-gaps-within-matched-areas).
- `stg_claimant` covers the 30 months requested: April 2020 to September 2021, and July 2025 to June 2026.
- Spot check, Darlington (`E06000005`), July 2025 to June 2026: APS rate 5.7, numerator 3,000, denominator 52,700, confidence 2.2; model-based rate 5.3, confidence 1.3.
- Status `H`, "Estimate is less than 500", appears on two APS numerators in 2021 periods (Na h-Eileanan Siar and Clackmannanshire). Like the other non-`A` statuses, its value is NULL.

## 6. Known limits

Staging checks each file's shape, not every value. These load without an error:

- `CAST` to DOUBLE accepts `NaN`, `inf` and `-inf`.
- `CAST` to INTEGER accepts `1e3`, `0x10` and `1_000` as numbers, and rounds `8.5` to 9 instead of failing.
- A blank key column (period, month, area or code) loads as NULL.
- A header-only file whose metadata records a `row_count` of 0 builds an empty table.

None of these occurs in the December 2026 downloads. The data-quality checks (#14) will check for non-null keys, finite values, allowed codes and non-empty tables.
