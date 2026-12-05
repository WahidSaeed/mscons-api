# MSCONS API

A REST API that **parses and validates BDEW MSCONS** interchanges (MIG 2.5 / AHB 3.2) and returns
them as JSON, both as a **generic segment structure** and as a **readable business view**
(location, OBIS code, quantity, time).

* Python 3.12+, FastAPI, Pydantic v2, SQLite (standard library) for accepted messages
* **Three endpoints**, REST at **Richardson maturity level 2**: resources, HTTP verbs, precise
  status codes, RFC 9457 problem details
* **Rules and master data are YAML**: MIG/AHB releases under `rules/` and `masterdata/masterdata.yaml`,
  held in memory and **reloaded automatically when a file changes** (no restart). Rule sets are
  versioned by validity date
* 177 tests (incl. 86 message scenarios), `ruff` clean, `mypy --strict` clean

---

## Quick start

```bash
# local
uv sync
uv run uvicorn app.main:create_app --factory --reload     # http://localhost:8000/docs

# or Docker
docker compose up --build                                  # http://localhost:8000/docs
```

```bash
# the challenge file: rejected, because UNT says 16 segments but there are 17
curl -i -X POST localhost:8000/mscons-messages \
     -H 'Content-Type: text/plain' --data-binary @samples/challenge_original.edi

# the same file with UNT corrected: 201 Created + the interchange as JSON
curl -i -X POST localhost:8000/mscons-messages \
     -H 'Content-Type: text/plain' --data-binary @samples/challenge_fixed.edi

# dry run: always returns a validation report, stores nothing
curl -X POST localhost:8000/validation-reports \
     -H 'Content-Type: text/plain' --data-binary @samples/substitute_value.edi
```

**86 test scenarios** (valid, CONTRL-level and APERAK-level rejections) are in
[`samples/scenarios/`](samples/scenarios/CATALOG.md), generated from `tests/scenarios.py`. Open `samples/scenarios/explained.html` to read each
scenario segment by segment (meaning, rule, and the error the API reports on that segment).

Run the checks: `uv run pytest`, `uv run ruff check app tests`, `uv run mypy`.

---

## API

| Method & path              | Purpose                                                                                     | Success | Errors                                                                                                                     |
| -------------------------- | ------------------------------------------------------------------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------- |
| `POST /mscons-messages`    | Receive an interchange (`text/plain` or `application/edifact`). Accepted and stored only if valid | `201`   | `400` empty body, `409` same sender + UNB reference already accepted, `415` media type, `422` invalid (problem details with all issues) |
| `POST /validation-reports` | Dry run: validate without storing, always returns the full report (`valid: true/false`)     | `200`   | `400`, `415`                                                                                                               |
| `GET /health`              | Liveness; also shows a YAML edit that could not be loaded                                   | `200`   |                                                                                                                            |

Accepted interchanges are stored only to recognise duplicates (`409`). Reading them back was left
out on purpose: the challenge asks for EDIFACT in, JSON out, and the `201` response already
contains the full JSON.

Errors use **RFC 9457 Problem Details** (`application/problem+json`):

```json
{
  "type": "/problems/invalid-mscons",
  "title": "MSCONS interchange is invalid",
  "status": 422,
  "detail": "1 error(s) found; rejected at APERAK level (business content breaks the AHB rules)",
  "rejectionLevel": "APERAK",
  "issues": [{
    "severity": "error", "level": "APERAK", "stage": "ahb", "code": "SEGMENT_MISSING",
    "message": "SG10 STS+Z32 (Substitute value method) is required because [92] applies",
    "rule": "AHB SG10 STS+Z32", "segment": "QTY+67", "position": 14, "messageReference": "MSG01"
  }]
}
```

Every issue carries a **level**, matching the two kinds of reply in German market communication:

| Level      | Stages                                                           | Meaning                                                             |
| ---------- | ---------------------------------------------------------------- | ------------------------------------------------------------------- |
| `CONTRL` | syntax, envelope, structure, format, unsupported message version | The interchange itself is broken: the whole interchange is rejected |
| `APERAK` | AHB rules, partner check, unsupported Prüfidentifikator         | Technically fine, but the business content breaks the AHB           |

`rejectionLevel` is the first level with an error (CONTRL is checked before APERAK); it is `null` for a
valid interchange. No CONTRL/APERAK messages are sent; the level only classifies the issues.

### Response (excerpt)

```json
{
  "valid": true,
  "rejectionLevel": null,
  "ruleSet": "MSCONS MIG 2.5 / AHB 3.2",
  "interchange": { "sender": {"id": "9900000000001", "codeList": "500"}, "controlReference": "IC20261101001", "...": "..." },
  "messages": [{
    "business": {
      "pruefidentifikator": "13017",
      "useCase": "Meter reading (electricity)",
      "locations": [{
        "locationId": "DE0000000000000000000000000000001",
        "meterNumber": "TESTMETER0001",
        "lineItems": [{
          "position": "1",
          "obisCode": "1-0:1.8.0",
          "values": [{
            "type": {"code": "220", "meaning": "True value"},
            "quantity": "12345.6",
            "usageTime": "2026-10-31T23:00:00+00:00",
            "readingDate": "2026-11-01",
            "statuses": [{"category": {"code": "Z33", "meaning": "Plausibility note"},
                          "code": {"code": "Z83", "meaning": "Customer self-reading"}}]
          }]
        }]
      }]
    },
    "segments": [{"position": 2, "tag": "UNH", "group": null, "elements": [["MSG01"], ["MSCONS","D","04B","UN","2.5"]]}, "..."]
  }],
  "issues": []
}
```

Quantities are strings (exact decimals). Every time has `value` (ISO 8601), `raw`, `format` and,
for date-times, `germanLocalTime` (the usage time `23:00 UTC` is `00:00` German time).

---

## Design

```
HTTP (app/api)          thin: media types, status codes, problem details
   │
Services (app/services) MessageService (use cases) → MsconsProcessor (pipeline) → report
   │
   ├─ 1 Syntax      app/edifact/syntax.py       UNA, release character ?, segments
   ├─ 2 Envelope    app/edifact/interchange.py  UNB/UNZ + UNH/UNT counts and references
   ├─ 3 Structure   app/mig/structure.py        MIG segment order, groups, mandatory, max repeats
   ├─ 4 Format      app/mig/formats.py          a / n / an, lengths (an..35, n6, ...)
   ├─ 5 AHB         app/ahb/validator.py        use-case table of the Prüfidentifikator
   │                app/ahb/expression.py       [35] ∨ ([32] ∧ [77]) parser, three-valued logic
   │                app/ahb/conditions.py       what each condition number means (registry)
   └─ 6 Mapping     app/mscons/mapper.py        business view, labels from the rule set
   │
Data                    app/rules + app/masterdata: YAML in memory, live reload (app/hot_reload.py)
                        app/storage.py: accepted interchanges in SQLite (duplicate check)
```

* The domain code (`edifact`, `mig`, `ahb`, `mscons`) does not import FastAPI or SQLite.
* Every stage returns the same `Issue` type (stage, code, message, segment position, rule), so
  the caller gets **all** problems at once, not just the first.
* Dependencies are wired once in `app/container.py`; the clock is injected (testable dates).

### Rules are data

BDEW publishes new MIG/AHB versions about twice a year. The split is:

| Where                                                      | What                                                                                                                                     | Example                                               |
| ---------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| **YAML files** (`rules/*`)                       | segment tree, max repeats, formats, codes per use case, Muss/Soll/Kann, condition expressions, packages, condition texts, OBIS code list | `QTY 6063 = 67 allowed if "[35] ∨ ([32] ∧ [77])"` |
| **Code** (`app/ahb/conditions.py`)                 | what a condition number *means*                                                                                                        | `[92]` = "QTY qualifier is 67"                      |

* A release that changes codes, statuses or which conditions apply is a **data change**. Only a
  brand-new condition number needs a small new function.
* A rule set is chosen by **UNH version (DE0057)** + **message date (DTM+137)** within its
  validity period, so older messages are still checked against older rules
  (see `tests/test_rule_store.py::test_new_release_is_a_new_folder_and_applies_by_date`).
* Rule files are reviewed in Git like code. A new release is a new folder.
* **Live reload** (`app/hot_reload.py`, used by `app/rules/store.py` and
  `app/masterdata/store.py`): before each lookup the store compares the YAML files'
  modification times and sizes with the last load and reloads if anything changed. Edit a file,
  send the next message, and the new rule applies; no restart. If an edit is invalid, the last
  valid version stays active, the error is logged and `GET /health` shows it until the file is fixed.
  Invalid files at startup stop the app (fail fast). Master data (`masterdata/masterdata.yaml`,
  used by [566]) works the same way.
  With `docker compose`, `rules/` and `masterdata/` are mounted from the host; on Docker Desktop for Mac an edit
  becomes visible inside the container after up to ~0.5 s (file-sharing cache).
* Changing what a condition number *means* is a Python change: run with `--reload` (as in the
  quick start) and uvicorn restarts on save.

Rule file format (`rules/mscons_mig-2.5_ahb-3.2/use-cases/13017.yaml`):

```yaml
- scope: SG10                 # checked for every quantity (SG10 instance)
  segment: STS                # path from the scope
  qualifier: Z32
  name: Substitute value method
  status: Muss
  condition: "[92]"           # true → required, false → not allowed, unknown → not enforced
  elements:
    - at: "2.0"               # data element . component (0-based, tag excluded)
      status: Muss
      codes:
        Z88: {condition: "[4P0..1]", meaning: "Comparison measurement (calibrated)"}
```

### Condition evaluation

* Operators `∧` (and) > `∨` (or) > `⊻` (xor); two references side by side mean `∧`.
* **Three-valued logic**: a condition is `true`, `false` or `unknown`. Unknown means "this
  message alone cannot tell" (for example `[1]` "requested via ORDERS"). Unknown conditions are
  not enforced, so the API never rejects a message for information it does not have.
* Numbers 500–899 are hints (always true unless made checkable, like `[566]` against master
  data); 2000+ are repetition limits (enforced through `max`); `[nP..]` resolve to the package
  prerequisite from the rule set.

---

## What is checked for Prüfidentifikator 13017 (AHB 3.2 pp. 24–29)

* Envelope: UNT segment count and reference, UNZ message count and reference.
* MIG: segment order, groups SG1–SG10, mandatory segments, max repeats, data element formats
  (BDEW formats where they narrow the standard, e.g. QTY 6060 and LIN 1082 `n`), and LIN
  position numbers counting 1, 2, 3 … per location (MIG p29, `numbered: true` in `mig.yaml`).
* UNB: `UNOC:3`, code lists 14/500, `0020` uppercase [918], `0026 = VL`, test flag only with [155].
* UNH `MSCONS:D:04B:UN:2.5`, BGM `7` / `9`, DTM+137 in UTC [931] and not in the future [494].
* RFF+Z13 = 13017; NAD+MS/MR electricity MP-ID [117] with code list 9/293, and the same IDs as
  UNB DE0004/DE0010 (AHB ch. 2).
* One SG5 per message [2001]; LOC+172 metering location ID format [951]; RFF+MG required without
  configuration ID [131]; RFF+AGK required for an MSB without location ID [35]∧[132].
* LIN 1..n [908]; PIA+5 OBIS code in the code list [501] and in master data [566], type `SRW`.
* QTY: `220`, `67` only from MSB (or NB to HKN-R), `Z18` only from MSB with configuration ID;
  value ≥ 0 [902], max 3 decimals [906], no unit.
* DTM+9 only for true values, format 102 or 303 with the matching checks [111]/[134]/[135]/[495].
* DTM+7 required, 00:00 German time [UB1], not after the message date [495], < 24 h to DTM+60 /
  DTM+9 (25 h / 23 h across clock changes) [130] or 0–1 day to a date-only reading date [133].
* DTM+60 format and range; DTM+9 not allowed together with DTM+60 (device change, [128]).
* STS+Z32 and STS+Z40 required for substitute values [92] and not allowed otherwise; status
  codes per package ([4P] substitute value, [5P] true value), e.g. Z83 only with QTY 220.
* Segments that the use case does not use (for example CCI) are rejected.

### Assumptions and limits (said openly)

* **[UB1]** is defined in the BDEW general rules, not in these two PDFs. It is implemented as
  "00:00 German legal time" (22:00 UTC in summer, 23:00 UTC in winter), which matches the test file.
* **UNB date/time** (S004) has no time zone in the MIG; it is read as UTC, like every other BDEW
  time ([931]) and matching DTM+137 in the test file.
* **[128]/[129]** (reading due to a device change) are inferred from the presence of DTM+60.
* `[1]`, `[67]`, `[126]`, `[127]`, `[155]` need process history (ORDERS, corrections) and are
  treated as unknown.
* The OBIS code list in `13017.yaml` is an excerpt; the official EDI@Energy list should be imported.
* Package cardinality (`0..1`) is not counted; package prerequisites are enforced.
* Only 13017 is configured; other Prüfidentifikatoren return `USE_CASE_NOT_SUPPORTED` until
  their rule tables are added (data only, unless they introduce new condition numbers).
* No CONTRL/APERAK messages are generated; each issue's `level` says which of the two would report it.
* An APERAK refers to a single message, but any error rejects the whole interchange here. With one
  UNH per file (as in the test data) the result is the same; partial acceptance would be the next step.

---

## Project layout

```
app/
  api/            HTTP layer (routers, problem details, request helpers)
  edifact/        syntax + envelope (message-type independent)
  mig/            MIG model, structure parser, format checks
  ahb/            AHB rules model, expression parser, conditions, validator
  mscons/         business model, mapper, date/time helpers
  rules/          rule-set model, YAML loader, in-memory store with live reload
  masterdata/     market partners and metering locations (UTILMD stand-in), YAML store
  hot_reload.py   reload-on-change helper shared by both stores
  services/       processing pipeline and use cases
  container.py    composition root
rules/            rule sets (one folder per release), the only place rules live
masterdata/       demo master data (YAML, live reload)
samples/          example interchanges
tests/            unit, pipeline and API tests
```
