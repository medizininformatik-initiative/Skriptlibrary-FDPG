# FHIR Search: Encounters with multiple lab values

Jupyter notebook (`fhir-search_multi-lab-values.ipynb`) that finds all Patients with an Encounter that has at least two Observations of a given code, whose `effectiveDateTime` values are at least a configurable time span apart (`latest − earliest ≥ MINIMUM_TIME_DISTANCE`). The tool only reads from the FHIR server.

Written for AKIN-DIZ to count Encounters having two or more Creatinine lab values.

## Contents

- [FHIR Search: Encounters with multiple lab values](#fhir-search-encounters-with-multiple-lab-values)
  - [Contents](#contents)
  - [Requirements](#requirements)
  - [Setup](#setup)
  - [Usage](#usage)
  - [Configuration](#configuration)
  - [How it works](#how-it-works)
  - [Output](#output)
  - [Notes and limitations](#notes-and-limitations)
  - [Files](#files)

## Requirements

- Python 3.10 or newer
- Jupyter (JupyterLab, Jupyter Notebook or VS Code)
- `pip install requests urllib3 python-dotenv` (the notebook's first code cells also do this with `%pip install`)

## Setup

Create a `.env` file in the directory from which the notebook is run (the working directory of the kernel) with the server URL and credentials:

```ini
FHIR_BASE_URL=https://fhir.server/blaze/fhir
FHIR_USERNAME=fhir-user
FHIR_PASSWORD=fhir-password
# FHIR_BEARER_TOKEN=fhir-token
```

Only `FHIR_BASE_URL` is required. If `FHIR_BEARER_TOKEN` is set, it is used instead of username and password.

If the server is reached through a custom CA, set `REQUESTS_CA_BUNDLE` to the CA bundle file.

## Usage

1. Open `fhir-search_multi-lab-values.ipynb`.
2. Adjust the settings in section 1 (see [Configuration](#configuration)).
3. Run the cells from top to bottom. Sections 1–7 retrieve the data and print the statistics.
4. Optionally run section 8 to print the Patient IDs or write them to a file.

## Configuration

| Setting | Default | Meaning |
|---|---|---|
| `OBSERVATION_CODE` | `http://loinc.org\|2160-0` | Value of the `code` search parameter. Code only (`2160-0`), system and code (`http://loinc.org\|2160-0`), or several comma-separated codes (OR). |
| `MINIMUM_TIME_DISTANCE` | `timedelta(hours=1)` | Minimum time span between the earliest and the latest Observation of an Encounter. |
| `ENVIRONMENT_FILE` | `.env` | Path to the file with server URL and credentials. |
| `VERIFY_SSL` | `True` | `False` skips TLS verification altogether. Only for testing. |
| `STRICT_X509` | `True` | `False` accepts non-conformant CA certificates (error "Basic Constraints of CA cert not marked critical"). Chain and hostname are still verified. Only relevant from Python 3.13. |
| `HTTP_RETRIES` | `3` | Retries on HTTP 429 and 5xx responses. |
| `PAGE_SIZE` | `5000` | Observations per result page (`_count`). The server may cap this. |
| `PAGE_DELAY_SECONDS` | `0.0` | Pause between result pages. |
| `ENCOUNTER_ID_CHUNK_SIZE` | `500` | Encounter IDs per request when resolving the Patients. |
| `MAX_LOGGED_WARNINGS` | `10` | Number of warnings per kind that are logged. Further ones are only counted. |
| `PATIENT_ID_EXPORT_FILE` | `matching_patient_ids.txt` | Output file of the export, one Patient ID per line. |

## How it works

1. One search `Observation?code=…&_elements=encounter,effective` retrieves all Observations of the code, page by page, reduced to the two fields needed.
2. While streaming through the pages, earliest time, latest time and number of Observations are recorded per Encounter. Observations without an Encounter reference or without `effectiveDateTime` are skipped and counted.
3. An Encounter matches if it has at least two Observations and its latest and earliest Observation are at least `MINIMUM_TIME_DISTANCE` apart.
4. For the matching Encounters only, `Encounter.subject` is fetched (in chunks, via `_search` with POST). Subjects that are not `Patient/…` references, and Encounters that cannot be found, are skipped with a warning.
5. Statistics are printed. The unique Patient IDs can optionally be printed or exported.

## Output

- **Log and statistics in the notebook:**
  - Retrieval summary
  - **Number of matching Encounters, Patients and Observations**
  - Distribution of the number of Observations per Encounter (all Encounters and the matching ones).
- **Printed Patient IDs (section 8, optional):** the unique Patient IDs of the matching Encounters, sorted.
- **`matching_patient_ids.txt` (section 8, optional):** the same IDs, one per line (UTF-8). The file name is set by `PATIENT_ID_EXPORT_FILE`.

## Notes and limitations

- Only `Observation.effectiveDateTime` is evaluated. Observations with another `effective[x]` type (e.g. `effectivePeriod`) are counted as "no usable effectiveDateTime" and skipped.
- Values without a time zone are interpreted as UTC. Date-only values are taken as midnight.
- Observations are not de-duplicated. The same Observation returned twice counts twice.
- Observations without `Observation.encounter` are skipped. Patients who only have such Observations do not appear in the result.
- The time distance is evaluated per Encounter, not per Patient. Observations of different Encounters are not combined.
- All Observations of the code are retrieved, which can take a while on large servers. Use `PAGE_SIZE` and `PAGE_DELAY_SECONDS` to adapt to the server.
- The HTTP timeout is fixed at 30 seconds per request (60 seconds for writes, which this tool does not use).

## Files

| File | Content |
|---|---|
| `fhir-search_multi-lab-values.ipynb` | The notebook with configuration, search, statistics and export |
| `fhirutils.py` | Generic FHIR helpers: HTTP client with retries and authentication, paging, plus a few helpers for writing to a server (dry-run capable) that this notebook does not use |
