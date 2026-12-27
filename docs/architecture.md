# Architecture

How the code is laid out, and why it is built the way it is. What the sources are and how they were queried is in the [data notes](data-notes.md); the database tables and their columns are in [pipeline](pipeline.md).

## 1. Purpose and layout

The package turns public downloads into estimates of unemployment for each local authority. Each pipeline step is a module, and the `lle` command runs them.

| Module | What it does |
|---|---|
| `__init__.py` | Package version |
| `cli.py` | The `lle` command |
| `ingest/sources.py` | The exact query for each source, written as data |
| `ingest/http_common.py` | Request settings and the session helper shared by the clients |
| `ingest/nomis.py` | Nomis client: downloads CSV, page by page |
| `ingest/census.py` | ONS Census 2021 client: downloads one JSON table |
| `ingest/raw_store.py` | Saves each raw file unchanged, with a metadata record |
| `database.py` | Opens the DuckDB file and runs work in transactions |
| `staging.py` | Loads the raw Nomis files into typed staging tables |
| `geography.py` | Compares which area codes each source covers |

The analysis mart, the data-quality checks and the one-command runner arrive in #13 to #15.

Data flows one way: `sources` defines a query, `nomis` or `census` downloads it, `raw_store` saves it to `data/raw/`, and `staging` loads it into DuckDB. Each layer is built only from the one before it ([pipeline, section 1](pipeline.md#1-layers)).

`tests/` has one file per module, named `test_<module>.py`; `test_package.py` covers the package itself (section 3).

## 2. Modules

### `sources`

- **Sources are data, not code.** Each one is a `NomisQuery` or a `CensusQuery`, so adding a source means adding one definition, and the CLI offers it automatically.
- **Queries are read-only.** The dataclasses are frozen, and parameters and expected categories are `MappingProxyType` views, so a shared query cannot be changed by accident while the program runs. Tests check this.
- **Codes are explicit.** `month_codes` writes out every month in a range, so a request is explicit and repeatable without a hand-typed list of dozens of codes.
- **Every choice is a methodological decision.** The reasons and check dates are in data notes sections [1.1](data-notes.md#11-census-2021-query-and-api) (Census) and [1.2](data-notes.md#12-nomis-queries-and-api) (Nomis). `tests/test_sources.py` pins each choice, so a change is noticed and its reason recorded.
- **`RAW_DATA_DIR` is `data/raw`,** relative to the project root and git-ignored, so raw data is never committed.

### `http_common`

- **Both clients send requests the same way:** one at a time, with a timeout, and with a User-Agent that names the project and its version but no person. Defining this once keeps the clients consistent.
- **The timeout** makes a stalled request fail with an error instead of hanging forever.
- **`HttpSession` is a protocol:** anything with a `requests`-style `get`. `requests.Session` matches it, and tests pass a small fake instead, so one kind of fake serves either client.
- **`session_or_new`** reuses a caller's session and leaves it open, as the caller owns it. Given none, it creates a session and closes it afterwards.

### `nomis`

- **URLs are predictable.** Parameters are sorted by name, so the same request always gives the same URL and saved metadata can be compared between runs. Commas stay unescaped, so a list reads `20599,21001` in the metadata, not `20599%2C21001`.
- **Paging belongs to the client.** Callers cannot pass `recordoffset` or `recordlimit`, so pages cannot overlap.
- **Account identifiers are refused.** URLs are saved in metadata and may be logged, so a `uid` or `signature` placed in one would leak. Both checks use lower case, because Nomis parameter names are not case-sensitive.
- **Pages are fetched one at a time,** as Nomis limits concurrent requests. Only the first page's header is kept, and each line keeps its own line ending, so rows are stored exactly as Nomis sent them.
- **Stop condition:** a page with fewer rows than asked for is the last. If the total is an exact multiple of the page size, the next request returns only the header (0 rows), which also ends the loop.
- **Bad pages stop the download.** An empty response, a header that changes between pages (which would silently corrupt the join), or a page with more rows than asked for (paging was ignored, so continuing could loop forever) raises an error.
- **The metadata records the first page's URL;** later pages differ only in `recordoffset`.

### `census`

- **One request returns the whole table,** so there is no paging.
- **Identifiers are checked before they go into the URL,** so a typo fails clearly.
- **An incomplete table is refused,** so a gap is never read as a zero later. A changed response format is reported as a bad response, so the CLI prints one line. The checks and the API facts are in [data notes, section 1.1](data-notes.md#11-census-2021-query-and-api).

### `raw_store`

- **Raw files are the project's evidence.** Every later number should be traceable back to one of them, so they are never edited after saving.
- **Each raw file has a metadata record** beside it (`<file>.meta.json`): the request URL, so the download can be repeated; the retrieval time in UTC; the row count, for later checks; the size; and a SHA-256 checksum that proves the file has not changed since.
- **A download is complete only when its metadata exists.** The data file is written first and the metadata last, so an interrupted download is never mistaken for a finished one. On a refresh, the old metadata is removed first. If the process stops between the new data and the new metadata, the file then reads as incomplete, instead of new data being described by old metadata.
- **Writes are atomic.** Content goes to a `.tmp` file, which is then renamed over the target. A rename is a single step on the same drive, so a crash mid-write leaves at most a stray `.tmp` file, never a half-written target.
- **Timestamps must be timezone-aware.** A naive one is ambiguous, so it is refused rather than guessed.
- **Saved copies are reused.** `raw_exists` lets each client skip a download that is already complete, so re-running the pipeline does not send the same requests again. `--refresh` downloads again.

### `database` and `staging`

One local, git-ignored DuckDB file holds every table, rebuilt from the raw files. Work runs in transactions, all of it or none. Staging keeps every row, keeps blanks as NULL and fails on malformed values. The details and the reasons are in [pipeline](pipeline.md), sections 2 to 5.

### `geography`

Sources rarely cover exactly the same areas: one may include Northern Ireland, another may have no estimate for an area that did not exist in an earlier year. `compare_area_codes` shows which sources have each code, and `unmatched_areas` lists the gaps, so no area is dropped silently when sources are joined. The results are in [data notes, section 4](data-notes.md#4-geography-match).

### `cli`

- **One entry point.** `lle` runs every pipeline step as a sub-command, for example `lle download aps`; more are added as each step is built. `python -m local_labour_estimates.cli` works too.
- **The parser is built apart from `main`,** so tests can inspect it without running anything, and every sub-command is registered in one place.
- **Source names come from the query registries,** so a new source is offered automatically and a misspelt one is a usage error. No name is in both registries, so each name means one source.
- **Results go to stdout, progress to stderr,** so a script reading stdout sees only results.
- **Exit codes:** 0 for success, including `lle` with no command, which prints help; 1 for an expected failure, such as a network problem or a bad response, with a one-line message on stderr instead of a traceback; 2 for a usage error, from `argparse`. Any other error is a bug, so it keeps its traceback.

### Package version

The version is defined once, in `pyproject.toml`, and read from the installed package's metadata, so it is never copied by hand. The `"0.0.0"` fallback is only for importing straight from an uninstalled source checkout, and a test checks it is not in use.

## 3. Testing

- **No test calls a real API.** Fake sessions serve small hand-built responses and record what the client sent, so tests are fast, repeatable and put no load on Nomis or ONS.
- **No test touches the real `data/` folder.** Files go to pytest's `tmp_path`, and database tests use `tmp_path` or an in-memory database.
- **CLI tests call `main` with an argument list** instead of starting a process. This is faster, needs no shell, and lets pytest capture the output. The downloaders are replaced with fakes, so no request is sent.
- **Query tests pin every choice.** A failure in `test_sources.py` means a query has changed. That may be intended, but it is a methodological change, so the reason goes in the data notes.
- **Staging fixtures are real rows** from the December 2026 downloads; a test that needs a bad value changes one field.
- **The package smoke test** checks the install itself. If it fails, nothing else in the suite can be trusted.

## 4. Comments and docstrings

Code comments stay short and point to this note, the data notes or the pipeline doc for anything longer. The rule is in the [Definition of Done](definition-of-done.md#code).
