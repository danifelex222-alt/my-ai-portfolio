# Test log

**Execution status: NOT RUN.** The user requested test files but explicitly prohibited running tests and launching Streamlit. The cases below are prepared for execution; no pass/fail result is claimed.

## Automated test inputs

| # | Input / scenario | Expected result | Status |
|---|---|---|---|
| 1 | Valid catalogue with one available book | Validation succeeds | NOT RUN |
| 2 | Empty dataframe | Clear non-empty-catalogue validation error | NOT RUN |
| 3 | CSV missing `shelf` | Missing-column error names `shelf` | NOT RUN |
| 4 | Nonnumeric `copies_available` | Validation error | NOT RUN |
| 5 | Negative or fractional copies | Validation error | NOT RUN |
| 6 | Subject `Database`, level `Beginner`, any availability | Only exact subject and level rows remain | NOT RUN |
| 7 | Availability `available` | Rows with copies greater than zero only | NOT RUN |
| 8 | Availability `reserve_only` | Rows with zero copies only | NOT RUN |
| 9 | Misspelt subject request: `databse` | Extracted subject should resolve to Database or yield no matches and related suggestions; never invent books/authors | NOT RUN |
| 10 | Request for a non-existent book/subject | No fabricated result; clear no-match UI and catalogue-only suggestions | NOT RUN |
| 11 | AI filter JSON with an unsupported availability value | Invalid-output validation error | NOT RUN |
| 12 | AI result reason contains a newline or omits an ID | Invalid-output validation error | NOT RUN |

## Five manual-filter comparisons

These are expected outcomes from reading the supplied sample catalogue and applying the documented pandas predicates. They have not been run as tests.

| # | Search / manual filters | Expected manual-filter outcome |
|---|---|---|
| 1 | Subject `Database`, level `Beginner`, availability `available` | Database beginner books with `copies_available > 0` (sample rows include BK009, BK039, BK069, BK099) |
| 2 | Subject `Programming`, level `Intermediate`, availability `reserve_only` | BK052, the Programming / Intermediate entry with zero copies |
| 3 | Subject `Software Engineering`, level `Advanced`, availability `reserve_only` | BK033, the Software Engineering / Advanced entry with zero copies |
| 4 | Subject `Operating Systems`, any level, availability `reserve_only` | BK102, the only zero-copy Operating Systems entry |
| 5 | Subject `Robotics`, level `Beginner`, availability `available` | Robotics / Beginner entries with positive copies (BK029, BK059, BK089, BK119) |

## One prompt change and re-test

Single prompt change applied: added the explicit example that `databse` should map to `Database` when that subject is in the catalogue. The re-test was **not run** because test execution was explicitly prohibited, so whether this improves typo handling is unknown and no improvement is claimed.
