# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and semantic
versioning while allowing pre-1.0 breaking changes.

## Unreleased

### Changed

- **The invoice send audit reads events from Moneybird's events endpoint.**
  Moneybird removes the `events` field from sales invoices and other records on
  2027-01-17. `audit_recent_sales_invoice_send_methods` now reads each sent
  invoice's events through `GET /events` and skips drafts and scheduled invoices.
  It stops at the requested rows, after 60 event reads, or when the observed rate
  budget is down to its reserve; the summary reports the requests made and which
  bound stopped the scan. `MoneybirdClient.list_record_events` reads one record's
  events and follows the `Link` header's next page only within the
  administration's events route. `classify_sales_invoice_send` takes the events
  as the keyword argument `events` and no longer reads them from the invoice.

## 0.10.0 — 2026-11-06

### Added

- **A supported surface for applications that embed the client.**
  `moneybird_mcp.embed` exports the client, OAuth, configuration and formatting
  names a service may use when it calls Moneybird through this package without
  serving its MCP tools. Importing it loads no tools, so no extension's write
  executors register in that process. `EMBED_API_VERSION` starts at 1; the name
  list is pinned by a test.
- **`MoneybirdClient(http_client=..., retry_attempts=...)`.** A client can send its
  JSON API requests through an HTTP client the caller provides (for example a
  wrapper around the shared pool that observes or restricts each request) and use
  its own retry count, including 0. Without them nothing changes: the shared pool
  and `DEFAULT_RETRY_ATTEMPTS`, read at request time.
- **`MoneybirdClient.request()`**, the public form of the internal `_request`: one
  request confined to the client's administration, with the same retry and
  ambiguous-write rules.

## 0.9.0 — 2026-11-05

### Security

- Require patched FastMCP releases: 3.4.10 or newer, excluding 4.0.x, 4.1.0
  and 4.1.1. The minimum-dependency lane now tests 3.4.10. This excludes the
  post-transform component authorization bypass
  ([GHSA-7xgj-8392-5q4r](https://github.com/PrefectHQ/fastmcp/security/advisories/GHSA-7xgj-8392-5q4r)).
- Require pypdf 6.21.4 or newer for PDF attachment extraction in the `[pdf]`
  extra, git-clone installs, and minimum-dependency tests. This includes fixes
  for excessive cross-reference parsing work
  ([GHSA-gmh7-3g9r-mjh5](https://github.com/py-pdf/pypdf/security/advisories/GHSA-gmh7-3g9r-mjh5),
  [GHSA-jr96-gvgh-j3r4](https://github.com/py-pdf/pypdf/security/advisories/GHSA-jr96-gvgh-j3r4)).
  It also includes the subsequent parser-loop and resource-exhaustion fixes in
  [pypdf 6.21.4](https://github.com/py-pdf/pypdf/releases/tag/6.21.4).

### Added

- **`prepare_register_payment` can settle against a balance account.** Pass
  `ledger_account_id` to book a payment as Moneybird's `balance_settlement`, for
  example fees a payment processor withheld or prepaid credit. The preview names the
  account, and the tool refuses one that is inactive or does not allow payments.
- **Settle a purchase invoice against a credit purchase invoice.** Pass the credit
  as `settle_with_document_id` to `prepare_register_payment` on the positive invoice.
  Both must belong to the same contact and currency, and the amount may not exceed
  either open amount. Moneybird books the opposite payment on the credit itself;
  verification proves exactly one new payment on each document, opposite amounts,
  mutual `linked_payment_id`, both open amounts and totals, and unchanged
  attachments.

- **Negative payments on credit documents.** Money returned on a credit purchase
  invoice or receipt is registered as a negative price, plain or as a balance
  settlement.
- **Projects on invoice and receipt lines** ([#102](https://github.com/Espaye/moneybird-mcp-server/issues/102)).
  Moneybird books a line on a project (cost centre) next to its ledger account; the
  write tools can now set it. The project must exist and be active, and naming one
  needs the `settings` scope. `clear_project: true` removes a line's project
  instead; it cannot be combined with a project and never reads projects.
  - `prepare_reclassify_document_lines` takes `project_id` or `project_name` per
    line, or `clear_project`, with or without a new ledger account. The preview
    lists the old and new ledger and project of every line, and the verifier checks
    each line's project. A project change cannot share a line with a balancing
    journal.
  - `prepare_batch_update_sales_invoices` accepts `project_id`, `project_name` or
    `clear_project` in `detail_updates`, shows the change in `line_changes` and
    verifies it.
  - `prepare_reconcile_purchase_invoice` takes an optional `project_id` or
    `clear_project` per `desired_lines` entry. A reused line keeps its project; the
    preview shows the project of every line before and after, and
    `projects_dropped` plus a warning name any project that only removed lines
    carried. Execution verifies the resulting projects as
    `verified_line_projects_match`.
  - New sales invoices: `prepare_batch_create_sales_invoices` and
    `prepare_create_sales_invoice_draft` take `project_id` or `project_name` per
    line, and the post-write check covers it. A batch reads the projects once.
  - `prepare_meter_usage_sales_invoices` takes a project per row, or
    `default_project_id` / `default_project_name` for the whole run. A project is
    never copied from the previous meter invoice.
  - `prepare_link_bank_mutation_booking` takes an optional `project_id` or
    `project_name` for a `LedgerAccount` booking and verifies it on the new booking.
  - `prepare_reclassify_bank_mutation_bookings` can change or clear the booking's
    project, with or without a new ledger account.
- **Create, rename and delete projects.** `prepare_create_project` creates a project
  with an optional budget in whole hours, `prepare_update_project` renames it or
  changes or clears its budget, and `prepare_delete_project` deletes it. Moneybird
  deletes a project nothing is linked to and archives one that is still in use;
  the read-back reports which happened. A name already used by another project,
  archived ones included and ignoring case, is refused. Each write is verified by
  an independent read of the project, and all three need the `settings` scope.

### Changed

- **A payment must point the same way as its document.** Moneybird's API accepts a
  positive payment on a credit document and leaves the credit open for twice its
  amount; the tool now refuses it, and a negative payment on a normal invoice, before
  anything is written. Negative payments on sales invoices are refused until verified.
- **A reconciled purchase document must have left `new`.** Saving its lines is what
  processes an uploaded document; `prepare_reconcile_purchase_invoice` now reports
  `verified_left_new_state` and treats a document still in `new` as a verification
  failure.
- **Payments use Moneybird's current endpoint.** Sales invoices, purchase invoices
  and receipts now register payments with `POST …/payments` instead of
  `PATCH …/register_payment`, which Moneybird deprecated with a sunset date of
  2026-12-31.
- **Payment verification covers the ledger account.** The before/after comparison
  now includes `ledger_account_id`, and the new payment must carry every field the
  request set. Fields the request left empty are no longer compared: Moneybird fills
  in the creditor or debtor ledger account on a plain payment by itself.
- **Document-line reclassification checks the period lock and the totals.**
  `prepare_reclassify_document_lines` refuses a document dated inside the locked
  period before staging, and the verifier now also requires the document's totals
  excluding and including tax to be unchanged. Approvals staged before this change
  still verify on their lines alone.
- **Sales invoice updates and purchase reconciliation check the period lock.**
  `prepare_batch_update_sales_invoices` refuses a sent invoice dated inside the
  locked period, and a new `invoice_date` inside it, before staging; a draft is only
  checked on its new date. `prepare_reconcile_purchase_invoice` refuses a document
  dated inside the locked period, in both modes.

### Fixed

- **Moving a bank booking to another ledger account kept neither its project nor its
  description.** `prepare_reclassify_bank_mutation_bookings` relinks the booking, and
  the new link was sent without them. It now resends both, verifies the project on
  the new booking and reports whether the description survived. A failed move that
  restores the source booking resends them too; if Moneybird refuses that, the
  restore falls back to the ledger account and amount and reports
  `project_restored: false`.

## 0.8.3 — 2026-09-27

### Fixed

- **The server instructions now fit where clients read them.** They were 8,932
  characters, and Claude Code cuts server instructions off at about 2,048, so the
  model there never saw the known API limits or most of the working method. They now
  hold the identity line, all five hard rules and short pointers (1,440 characters).
  Every other fact moved to the tool description or `get_bookkeeping_guide` topic
  where it is needed; the `grenzen` topic now covers booking rules on purchase
  invoices, rate limits, report periods and list periods. The `SETUP INCOMPLETE`
  banner is shorter too, so the hard rules still arrive in full on an unconfigured
  server. Tests pin the budget and the new home of each moved fact.

## 0.8.2 — 2026-09-12

### Security

- Require pypdf 6.18.0 or newer for PDF attachment extraction, including the
  `[pdf]` extra, git-clone installs, and minimum-dependency tests. This includes
  upstream fixes for excessive indirect-object parsing runtimes
  ([GHSA-5jq2-8x83-x246](https://github.com/py-pdf/pypdf/security/advisories/GHSA-5jq2-8x83-x246))
  and Roman page-label memory use
  ([GHSA-qv6h-rv94-w285](https://github.com/py-pdf/pypdf/security/advisories/GHSA-qv6h-rv94-w285)).
  Existing parser process isolation, timeout, and memory limits remain in place.

### Fixed

- **A VAT period Moneybird settled itself no longer reads as unsettled.** Moneybird
  clears a btw-aangifte with its own `VatDocument`, which never appears in the
  general-journal collection, so a quarter it had already settled was reported as open
  and `prepare_vat_settlement_journal` would clear the same movements a second time.
  Settlement evidence is now read from the ledger as well, and the write guard refuses
  on the *presence* of a clearing, independently of whether the exact amounts could be
  reconstructed. Found against a real administration.

- **A reverse-charge invoice is no longer mistaken for a settlement.** Reverse-charge
  VAT (btw verlegd) books input and output VAT for the same amount, so "touches both
  VAT accounts" flagged every such invoice — 7 false settlements in one live quarter
  and 13 in the next, which would have blocked legitimate settlements. The gate is now
  the tax-authority settlement account, which a reverse-charge invoice never touches.

- **Documents with no detail lines no longer compete for bank matches.** Moneybird's
  email inbox creates a purchase-invoice shell per incoming message, so a
  Terms-of-Service notice arrived as a zero-line document and contested a payment on
  counterparty name alone. Such documents are excluded from suggestions and reported
  under `non_bookable_candidates` instead, because a pile of them is itself the
  finding. The test is the absence of lines, never a zero total.

### Changed

- **VAT settlement evidence is gathered in stages.** The exhaustive scan cost one
  journal-entry report per VAT account per month — 13 per quarter against Moneybird's
  50-reports-per-5-minutes budget, which real use hit. Evidence is now collected
  cheapest-first: a quarter whose general-ledger turnover cannot contain a clearing
  costs no journal-entry report at all, a settlement-account hit escalates only to the
  months it appears in, and a full scan is reserved for genuinely ambiguous cases.
  Measured per quarter: open 13 → 4, general-journal settled 13 → 4, `VatDocument`
  settled 13 → 11. Missing evidence is never read as permission to settle; an
  unprovable direction makes a period inconclusive and refuses the write.

- **VAT rounding corrections are explained rather than flagged.** A whole-euro
  declaration difference booked against the rounding account is itemised and
  subtracted from the discrepancy, so `discrepancy - explained = residual`. Anything
  an adjustment does not cover stays an anomaly for its residual amount.

- **List operations state the period they were actually scoped to.** Moneybird scopes
  several collections by financial year even when nothing is passed, and its filters
  replace that default rather than extend it, so an empty result could mean "none this
  year" or "none at all". `effective_period` and `period_source` are now returned by
  the document, mutation, sales-invoice, estimate and time-entry listings and by
  `suggest_bank_mutation_matches`, including on its empty result. Additive fields only.

- Allow FastMCP 4.x while retaining support for 3.4.7. The minimum-dependency
  lane continues to test 3.4.7; transport integration tests exercise discovery,
  tool results, credential refusals, and HTTP authentication on real servers.

## 0.8.1 — 2026-09-04

### Fixed

- **`list_financial_accounts` no longer repeats page 1 on every later page.** Moneybird
  documents `/financial_accounts` as a retrieve-all route and ignores `page` and
  `per_page` on it. This distribution was passing both anyway, so page 2 silently
  returned page 1 again and a caller paging through a long account list would read the
  same rows forever without any signal that it had stopped advancing. The client now
  fetches the complete collection through `list_all_financial_accounts` and slices it
  locally; the tool reports `total_count` and `has_more` so the caller can see where
  the collection actually ends, and a page past the end is honestly empty.

- **Whole-month report periods are enforced before the request leaves the process.**
  Balance, profit-and-loss, general-ledger and the month-capped reports use calendar-month
  semantics. The existing guard only refused periods *longer* than a month; a partial day
  range such as `20260101..20260115` passed straight through, and older provider behaviour
  widened it to the whole month rather than returning the requested days — so the caller
  got a month of figures believing they had asked for a fortnight. `get_report` now refuses
  a period that does not start on the first and end on the last day of a month, naming the
  forms that do work. Aging reports keep their as-of-date semantics and are deliberately
  exempt.

- **The generic ledger-account report refuses a multi-month period before HTTP.**
  `raw_get("reports/ledger_accounts/{id}")` reached the network with a period the provider
  answers with a bare "Period cannot exceed 1 month". It is now guarded by the same
  month cap as the typed reports.

- **A general-journal document is no longer reported as unverified because the provider
  reordered its entries.** Moneybird does not promise to return general-journal entries in
  the order they were submitted, but verification compared them by array position. A
  provider-side reorder therefore surfaced as a `line_mismatch` on a write that was in fact
  exactly correct — the worst kind of false alarm on a guarded write, because it teaches a
  caller to distrust a verifier that was right. Entry identity is now the complete
  caller-controlled signature compared as an unordered multiset, including duplicate
  occurrences, so a genuine missing, extra or altered line is still caught while a pure
  reorder verifies clean.

- **A reconciliation can now prove it saw the whole period.** Two read paths returned one
  provider page and said nothing about it. `list_financial_mutations` inherited two separate
  provider quirks — the list endpoint rejects a wide period outright, and `state:unprocessed`
  omits unprocessed rows whose payment did not settle — so a caller reconciling a month could
  read a page, see no unmatched rows, and conclude the period was clean when cancelled and
  refused mutations had simply been filtered out of the answer. `review_purchase_invoices`
  had the milder version of the same problem: an "all clear" covered whatever fitted on
  page one.

  Both now take `complete_scan`. Set it with an explicit period and the mutation route
  enumerates the synchronization population, fetches every exact ID in bounded batches,
  refuses the read if the population shifted underneath it, applies the state filter
  locally, and reports `population_count`, `selected_count` and
  `provider_hidden_nonsettled_count`. The review route reads a bounded complete population
  the same way and reports its own truncation and rate-budget stops. Left at its default
  each tool behaves exactly as before, but now says so: every response carries a
  `completeness` block stating whether the population was proven.

  Bank mutation rows additionally carry `message`, `contra_account_number` and
  `financial_account_id`, which a caller needs to audit a match rather than take it on faith.

- **The one supplier fixture the earlier synthesis pass missed is now synthetic.**
  `Recognise private data by shape instead of by remembered example` replaced the real
  names, IBAN and policy number in the search fixtures, and the identifier-hygiene gate
  catches any 18-digit Moneybird id. Neither reaches a company name paired with an invoice
  reference, so one bank-group fixture kept a real-looking supplier, its invoice reference
  and its exact split amounts. Those are now a synthetic supplier and round amounts. The
  group arithmetic the tests actually exercise is preserved: the group still closes the
  invoice exactly, and the ambiguity case still has two distinct subsets that each close
  it. The synthetic name deliberately shares no token with the "different supplier"
  sentinel, because group matching is token-overlap based.


### Security

- **The build tooling is pinned and private working material cannot be committed.**
  CI and the release workflow installed `build` and `twine` unpinned, so a release
  artifact depended on whatever those resolved to on the day -- the one place in the
  pipeline where an unpinned dependency reaches a published wheel. Both are now
  `build==1.5.0` and `twine==7.0.0`, alongside the already-pinned `cyclonedx-bom`.

- **Declared dependency floors now match the versions documented as supported.**
  `requirements-minimum.txt` already named fastmcp 3.4.7, pydantic 2.13.4, uvicorn 0.52.4
  and pypdf 6.16.2 as the lowest supported versions, while `pyproject.toml` and
  `requirements.txt` still permitted older ones -- so an install could legitimately
  resolve below the floor CI claims to test. All three files now agree.

- **`.gitignore` covers project memory, reconciliation output and the live audit
  scripts**, which are working material against a real administration and are never
  inputs to a public source distribution.


### Changed

- **`list_administrations` returns the lock state and explains `period_start_date`.**
  The response now carries `country`, `time_zone`, `access`, `suspended`,
  `period_locked_until` and `period_start_date`. The last of these is the start of the
  first year containing bookkeeping data, not a recurring fiscal-year boundary — a
  reading that silently produces wrong periods for a broken or non-calendar fiscal year —
  so it ships with a `period_start_date_meaning` field saying so.

## 0.8.0 — 2026-09-03

### Added

- **`validate_explicit_document_lines` on the extension seam: one implementation of
  explicit line, tax and total arithmetic.** A caller who has transcribed amounts off
  a source document states the lines exactly, and something has to prove every ledger
  account and tax rate exists, is active and is usable on a document of that kind,
  parse each price as exact decimal money, and total them. That step lived inside the
  purchase reconciler, behind a private module path an out-of-tree tool package is not
  allowed to import — so the only way for a second distribution to do it was a copy,
  and a copy of money arithmetic is a second rounding behaviour waiting to disagree
  with the first about a cent. It is now `moneybird_mcp.document_lines`, exported from
  `moneybird_mcp.api` as the same objects the built-in tools call. The primitive is
  capability-neutral: it fetches nothing, decides no totals, stages nothing, and names
  the caller's own input field in every refusal. `build_explicit_purchase_invoice_reconcile`
  was migrated onto it, so this distribution holds one implementation rather than two.
  `line_signatures` and `booking_line_snapshot` are exported alongside it, for the other
  end of the same question: after a guarded write, proving that the lines that arrived
  are the lines that were stated, and that nothing else on them moved. Those were three
  near-identical private copies inside this distribution and are now one each. Adding
  names to the seam is a compatible change; `API_VERSION` stays 1.

### Changed

- **One refusal is worded differently.** A line quantity other than one used to be
  refused with "split the PDF into one explicit total per desired line"; the shared
  primitive says "split the source into ...", because the source of a transcribed line
  is as often an e-mail or a statement as a PDF. No schema, tool, contract or total
  changed.

- **Registering a tool or guarded action now requires a distribution to be credited
  for it.** Provenance was recorded from an ambient context whose default named this
  distribution, so the answer to "who registered this" was correct only while the
  assembly order held. It held by convention: the loader is the only thing that
  imports an extension's modules, and it does so inside a context naming the
  installed distribution it read the entry point from. Importing one of those modules
  directly broke the convention silently — its `register_write_spec` call landed
  under this distribution's name, and the assembled surface looked clean. There is no
  default now. This distribution states its own credit around the built-in domain
  imports and around the write-contract table, the loader states each extension's,
  and a registration arriving under neither is refused naming the registry and the
  key. The extension loader additionally refuses to run underneath itself: a
  capability module imported directly reaches the seam, the seam reaches the tools
  package, and the loader would then import the very package still executing above
  it — which used to surface as an `AttributeError` about a circular import, and is
  now diagnosed before anything is imported. Re-entering the loader while it is
  already running is refused for the same reason. Normal entry-point startup is
  unchanged, with the same tools, actions and provenance as before.

### Added

- **The extension seam carries what a real out-of-tree tool package needs.**
  `moneybird_mcp.api` exposed the registration and guarded-write entry points but not
  the vocabulary around them, so an extension defining its own tools had no supported
  way to reach the validated parameter types, exact-decimal money parsing, report
  period helpers or journal/document payload builders the built-in tools use — the only
  routes were a private module path or a copy that would drift. Those are re-exported
  now, as the same objects rather than equivalents. `provider_request` is new: one
  transport primitive for endpoints this distribution does not wrap. The built-in
  client covers what the built-in tools need and will never cover every endpoint an
  extension might, and a typed method per endpoint would mean advertising capabilities
  this distribution does not implement. The path is confined to the current
  administration exactly as every built-in call is; the shared per-IP rate budget,
  retry policy and error mapping still apply; and retry-safety still defaults to the
  transport's own judgement rather than the caller's. It is a seam function and not a
  client method, so the client's surface still describes only what this distribution
  supports. Adding names to the seam is a compatible change; `API_VERSION` stays 1.

- **Ledger-account taxonomy corrections and empty test-ledger cleanup.**
  `prepare_update_ledger_account` sets an existing Dutch RGS 3.5 code, and optionally a new
  name, on one ledger account. The preview pins the account's complete identity, taxonomy,
  hierarchy and active state; execution re-reads it independently and reports both the
  requested change and every field that had to stay the same. A taxonomy-only change still
  sends the `ledger_account` wrapper the provider requires, because Moneybird answers an
  RGS-only body with HTTP 400 despite its own schema marking the wrapper optional.
  `prepare_delete_empty_ledger_account` removes a ledger account created recently for
  testing, and refuses to preview one that is not provably empty: it proves zero journal
  entries for every month since creation and zero assets still referencing the account, and
  additionally requires the exact current name, the exact creation date and a written
  provenance note. Moneybird may physically delete a ledger account or merely deactivate it;
  both outcomes are read back independently and reported as what actually happened, and the
  evidence is re-proved at execution time so an account that stopped being empty between
  preview and approval is never deleted.

- **`get_sales_invoices_by_ids` fetches up to 100 complete sales invoices in one call.**
  Joining payments, details or versions across a set of invoices previously cost one
  `fetch` per invoice, which is the fastest way to spend the per-IP rate-limit budget. The
  tool uses Moneybird's typed synchronization endpoint, returns records in the order the
  caller asked for them, and reports ids the provider did not return under `missing_ids`
  rather than silently shortening the result. It interprets nothing: records are passed
  through exactly as received.

- **Linking a payment now finishes an unbooked document.** A purchase invoice or receipt in
  state `new` is not booked by a payment link: the money settles while the document stays
  unbooked and keeps surfacing in `review_purchase_invoices` as "not booked yet". The
  grouped settlement path already booked such an invoice through to `paid`, so two tools
  that both link a payment left different states for a reason no caller could see — which
  left a paid invoice sitting in `new` in real use. `prepare_link_bank_mutation_booking`
  now saves the document unchanged after the link verifies, altering no ledger account,
  tax rate, description or amount, and reports the resulting state under `document`. The
  save is skipped when the payment leaves an open balance, since booking a partially paid
  document through would assert a settlement that did not happen, and a save that fails is
  reported as a gap rather than failing the already durable link. The document's total and
  its full booking-field signature are compared across the save and folded into the
  action's verification, so a Moneybird-side recalculation cannot be reported as a clean
  link. When the save was sent but its result could not be read back, the state is
  reported as `unknown` rather than `new`: only a refusal Moneybird answered with proves
  nothing was applied.

- **One-approval grouped purchase-invoice settlements.** Exact, unique groups from
  `suggest_bank_mutation_matches` can now be linked and the invoice processed through
  `prepare_settle_purchase_invoice_from_bank_mutations`; stale or ambiguous groups fail closed.

- **Colliding approvals are reported before you approve them.** Two pending approvals that
  target the same record can never both apply, because each preview pins that record's
  version and the second aborts as stale. `prepare_*` now returns `collides_with` and a
  `collision_warning` naming the overlap, so the run can be sequenced instead of failing
  halfway. Only records an action actually writes count, and only within the same
  administration: bookings that merely share a ledger account, and invoices that merely
  reference a contact being edited, are not collisions.
- **Unprocessed bank mutations that Moneybird's own state filter hides are now surfaced.**
  A refused direct debit keeps `state: unprocessed` forever but is omitted from
  `filter=state:unprocessed`, so `suggest_bank_mutation_matches` reported an empty feed
  while the entries accumulated unseen. The period is re-read without the filter and the
  difference is returned as `hidden_unprocessed`, including when no matches are found.
  Membership is decided on an explicit non-settled `settlement_state`, so a mutation
  beyond the scanned page is never mistaken for a failed collection. The check covers a
  single month, since a wider period is served per month and the extra read would double
  the request count; a skipped period says so rather than implying it found nothing.

### Fixed

- **A renamed ledger account no longer keeps its old name in previews.** Creating and
  removing a ledger account both dropped the cached reference data immediately;
  updating one did not. Since `list_ledger_accounts` is cached for ten minutes and is
  resolved by every `prepare_*`, every categorisation and both ledger-labelled reports,
  a rename or RGS correction could be followed by up to ten minutes of previews
  confidently showing the old name — the more misleading because the update's own
  verification correctly reported the new one. `prepare_update_ledger_account` now
  invalidates the same cache at the same point in the flow the create and delete paths
  use: as soon as Moneybird accepts the write, before anything is read back, so a write
  that landed but failed to verify also stops being served from a stale snapshot.


- **A bare month period (`202601`) was rejected by every collection endpoint.** Moneybird
  accepts it on reports but answers list routes with HTTP 400 (`Period is invalid`, or
  `Period must have both a start and end date` on sales invoices), while the shared tool
  schema advertised it as valid. Bare months and month ranges are now widened to the day
  range they mean — for the `period` argument and for a `period:` inside a raw filter
  string alike — so one period syntax works across the whole API. Symbolic and
  unparseable values are still left for the server to resolve.
- **A wide period no longer fails a bank-mutation listing outright.** Moneybird refuses a
  period holding too many mutations (`Too many financial mutations to return`) rather than
  truncating it, which made a year-wide scan unusable on a busy administration.
  `list_financial_mutations` now retries that specific rejection month by month, preserving
  the other filter terms; unrelated rejections still propagate.
- **Bank charges are documented as VAT-exempt.** The `btw` playbook topic now states that
  bank costs, interest and other financial services carry no input VAT, and the direct
  ledger-booking warning says that booking them straight to a ledger account is the correct
  treatment rather than a compromise.
- **`read_document_attachment` could hang an MCP session forever (Windows).** The PDF parser
  ran in a `multiprocessing` spawn worker, which re-runs the parent's `__main__` module inside
  the child and ships the payload over a pipe whose read end the parent keeps open. A child
  that stalled while bootstrapping blocked the server thread in `Process.start()` with no
  deadline — the 10-second limit only started once `start()` returned — so the tool call never
  returned and the client waited indefinitely. The parser now runs as a plain subprocess whose
  entire exchange is bounded by one timeout.
- Outgoing invoice/document links now verify Moneybird's positive payment magnitude correctly.

## 0.7.0 — 2026-08-12

### Added

- **`moneybird-mcp auth login | status | logout | scopes`** — first-class local OAuth,
  for development and for self-hosters who register their **own** OAuth application.
  Supply that application's client id and secret and run `auth login`; the command
  prints (and optionally opens) the authorization URL, takes the short out-of-band code
  Moneybird displays, exchanges it, and stores the connection; it then verifies that
  connection and selects the administration. The exchange spends the authorization code,
  so a verification failure afterwards leaves the tokens stored and reports that, rather
  than costing another authorization round trip.
  No Moneybird access or refresh token is ever copied by hand.
  `auth status` reports which identity is active and from where; `auth logout` deletes
  local credentials and says plainly that Moneybird publishes no revocation endpoint, so
  access is withdrawn at <https://moneybird.com/user/applications>.
  `python -m moneybird_mcp.oauth_login` and `python scripts/oauth_login.py` remain as
  aliases for `auth login`.
  This is deliberately **not** the default public setup, and the package ships no
  application credential: a Client Secret authenticates the application rather than the
  user, so it cannot live inside a distributed package. The personal API token remains
  the simple, supported local path.
  **Verified end to end against the live Moneybird service on Windows (2026-08-08)**
  with a real registered application: authorization page, out-of-band code exchange,
  `/administrations` under the OAuth grant, administration selection, `auth status`
  without secret exposure, real read operations through the stored connection with no
  `MONEYBIRD_ACCESS_TOKEN` present, and `auth logout` removing the local credentials.
- **Administration selection at login.** A connection reaching exactly one
  administration selects it; several are listed and offered interactively, or chosen
  with `--administration ID`. Nothing is picked silently, because a guessed
  administration sends every later write to the wrong books; skipping the choice leaves
  the OAuth connection stored without one. The choice is stored with
  the connection, so `MONEYBIRD_ADMINISTRATION_ID` is no longer needed after an OAuth
  login — an explicit environment value still overrides it, and `auth status` flags the
  override.
  **A new authorization always starts with no administration selected.** Logging in
  again stores a new grant and therefore a new identity, so it never inherits the
  previous login's administration: that grant has not been verified against it, and
  when the two logins are different Moneybird accounts an inherited id would silently
  point every later read and write at books the user was never shown. Selection always
  runs against the administrations the *new* grant can reach — including when the old
  id happens to be among them. Refreshing an existing grant is the opposite case and
  keeps its selection.
- **`MONEYBIRD_OAUTH_PROFILE`** selects which stored OAuth connection is used, by both
  the `auth` commands and the server's own credential resolution. Previously
  `auth login --profile NAME` could store a connection that nothing ever read, while
  `auth status` reported it as the active identity. An explicit `--profile` overrides
  the environment for one command; `auth login` then prints how to activate that
  profile, and `auth status` distinguishes the profile it inspected from the one the
  server would actually resolve. `MONEYBIRD_ACCESS_TOKEN` still takes precedence over
  any profile, and request-context mode still reads no local connection at all.
- **`moneybird_mcp/oauth_scopes.py`** — the requested scopes with a rationale per tool
  area, named profiles (`full`, `bookkeeping`, `invoicing`), and validation that rejects
  an unknown scope before the browser opens. Selectable with `--scopes` or
  `MONEYBIRD_OAUTH_SCOPES`. Moneybird scopes have no read-only variant and are *not* a
  write policy: that remains `MONEYBIRD_CAPABILITY_MODE` plus the
  prepare/approve/execute flow.
  The mapping follows Moneybird's **per-endpoint** reference, not the generic
  Authentication page, because the grouping is not the intuitive one: reports are scoped
  individually and **no report requires `settings`** (balance sheet, cash flow and
  general ledger need `bank`; profit and loss, tax and journal entries need `documents`
  *and* `sales_invoices`), while financial *accounts* are `settings` even though
  financial *mutations* are `bank`. Products and projects are documented as `settings`.
  All six scopes remain requested by default because each is required by at least one
  currently exposed tool with no substitute available.
- **`docs/moneybird_api_scopes.json`** — a checked-in snapshot of the required scopes for
  all 296 documented operations, generated from the official OpenAPI spec by
  `scripts/render_api_scopes.py`. It parses the `Required scope(s)` description text
  rather than the `security` array, because the array carries the same flat list whether
  the scopes are required *together* or any one suffices. `tests/test_oauth_scopes.py`
  joins the scope map, the docs and every endpoint the client calls against it, and also
  proves the request is minimal: dropping any one scope must break a real endpoint.
- **`moneybird_mcp/oauth_store.py`** — a typed `OAuthConnection` and a `TokenStore`
  interface with a local owner-only, atomically written JSON implementation. Every
  method takes the profile explicitly, so an alternative backend can provide its own
  storage without touching the API client. `OAuthConnection` redacts both tokens in its
  `repr`/`str`, so a traceback or a `%r` cannot leak one.
- `suggest_bank_mutation_matches`: for each unprocessed bank mutation, the open sales
  invoice, purchase invoice, or receipt it most likely settles. Moneybird's own
  transaction screen suggests matches and auto-links at full certainty, but nothing
  in the API exposes that, so this reproduces it deterministically — invoice reference
  found in the bank description, exact open amount, counterparty IBAN, contact name —
  and returns every candidate with the reasons that fired. Confidence is a tier
  (`exact`/`strong`/`possible`), never a score, and an equally-good runner-up is
  reported as `ambiguous` rather than broken by an arbitrary tie-break. It writes
  nothing: linking still goes through `prepare_link_bank_mutation_booking` and explicit
  approval. Replayed against real already-linked mutations it picked the correct invoice
  top-1 in every decidable case and flagged the one genuine tie (a repeating monthly
  invoice of identical amount, paid without a reference) instead of guessing.
- `get_bookkeeping_guide(topic)` and `list_bookkeeping_guide_topics`, making the Dutch
  bookkeeping playbook model-callable per topic. It was published only as an MCP
  resource, which is read by the *client*: Claude Desktop requires the user to attach it
  by hand and ChatGPT connectors do not read arbitrary resources at all, so the deepest
  domain knowledge in this server was unreachable in the two clients that matter most.
  The resource remains for clients that do use resources.
- `get_server_status` now reports the observed Moneybird rate-limit budget per bucket and
  the reference-cache state, so a task that slows down or fails can be attributed to the
  per-IP throttle rather than to the server.

### Removed

- Removed internal architecture, roadmap, dated audit, release-evidence, and
  maintainer-memory documents from the public package repository.
- Removed the source-only experimental web onboarding prototype. It was never
  included in the wheel or supported as an MCP deployment path.

**Breaking.** The advertised tool catalogue goes from 85 tools / 84,399 bytes to
**57 tools / 69,436 bytes**, so the full list is comfortably shippable to every client
and no discovery layer is needed in front of it.

- **The 24 action-specific `*_from_approval` tools are no longer registered as MCP
  tools.** `execute_approved_action` already dispatched all of them, and it is the one
  tool carrying the destructive annotation an MCP client actually enforces its
  confirmation policy on. The Python functions remain — `tools/approvals.py` dispatches
  to them and scripts and tests call them directly — so only the MCP surface changed.
  Callers naming one of these tools must switch to
  `execute_approved_action(approval_id)`.
- `get_profit_loss`, `get_balance_sheet`, and `get_general_ledger` — strict subsets of
  `get_financial_report(report_name, period)`.
- `list_receipts` and `list_general_journal_documents` — folded into
  `list_purchase_documents(kind=...)`, which replaces `list_purchase_invoices` and takes
  `purchase_invoice`, `receipt`, or `general_journal_document`.
- `search_contacts` and `get_contact_by_customer_id` — folded into `list_contacts`,
  which now takes an optional `query` (partial name, e-mail, phone, city, customer id)
  or an exact `customer_id`, and still pages through everything when given neither.

### Changed

- **The installed `moneybird-mcp` command defaults its state root to `~/.moneybird-mcp`
  on every transport**, not only on stdio, so that it and `moneybird-mcp auth login`
  always resolve the same credential file. A network single-user server previously
  looked for the OAuth connection in its working directory, which presented as "no
  credentials configured" immediately after a successful login. `MONEYBIRD_MCP_DATA_DIR`
  still overrides it, and the legacy `python moneybird_mcp_server.py` wrapper keeps its
  historical working-directory state for existing deployments.
- **`parse_authorization_callback` now requires `expected_state`.** It has no default
  and an empty value is refused rather than silently skipping the check, because a
  callback parser that stops verifying when the caller forgets an argument is the exact
  failure it exists to prevent. The state is compared before anything else in the
  callback is interpreted. `auth login --redirect-uri …` now issues a random state,
  sends it, and requires it back; a pasted callback from another attempt is rejected
  before the code is exchanged. The default out-of-band flow has no callback and is
  unchanged.
- **`auth status` in `hosted_request_only` mode reports request context as the active
  identity.** It previously printed the note that local credentials are never read and
  then named a stored OAuth connection as active anyway. Local credentials are still
  listed, now labelled inactive and ignored.
- **`scripts/render_api_scopes.py` parses the scope section more strictly**: it stops at
  the next Markdown heading as well as at a blank line, and recognises `Any one of:` and
  `One of:` alongside `Any of:`. Both were latent — regenerating against the current
  official spec produces a byte-identical `docs/moneybird_api_scopes.json` — but a
  section running into the next heading would have read an unrelated backticked scope
  name as required, and an unrecognised "any" wording would have overstated the request.
- **Token-endpoint failures now say what went wrong.** `HTTP 400` alone is not
  actionable, so the RFC 6749 `error` / `error_description` fields are extracted and
  paired with specific guidance: `invalid_client` points at the application credentials,
  `invalid_grant` explains that codes are single-use and expire. Only those two fields
  are ever quoted — the token endpoint is the one endpoint whose responses contain
  credentials, so the body is never rendered wholesale. Timeouts and network failures are
  reported distinctly, and neither grant is retried automatically: repeating a consumed
  authorization code turns a blip into a dead grant, and a refresh may rotate the refresh
  token.
- OAuth `--env-file` handling, the state-directory default and the "no `.env` is ever
  discovered" rule are unchanged and now covered by a subprocess regression for the auth
  commands specifically, since those read the OAuth application credentials.
- **The runnable server now defaults to `--tool-discovery full` instead of `search`.**
  Compact discovery shrinks the advertised catalogue to ~7 KB, but that catalogue lives
  in the client's *cached* prompt prefix, so the saving is nearly free anyway — while
  every task pays an extra `search_tools`/`call_tool` round trip, and each `search_tools`
  answer is itself 6–12 KB of uncached output. With the catalogue now at 57 tools the
  full list is small enough that the trade never pays off. BM25 ranking is also
  English-biased: `meterstanden factureren` returned no tools at all, and `betaling boeken
  op factuur` omitted `prepare_register_payment` entirely. Compact mode remains available
  via `--tool-discovery search` / `MCP_TOOL_DISCOVERY=search` for clients that cannot take
  the full list.
- Ledger accounts, tax rates, and the administration-membership revalidation are cached
  in-process for a short TTL, keyed on a salted digest of the access token plus the
  administration id, and disabled entirely in `hosted_request_only` mode. Measured on a
  live administration: a repeat `list_ledger_accounts` went from ~390–630 ms (43 KB on the
  wire) to ~0 ms, and a repeat `search` from ~107 ms to ~5 ms, because the membership
  round trip — not the local index, which costs ~6 ms — was dominating it. Tune with
  `MONEYBIRD_REFERENCE_CACHE_SECONDS` / `MONEYBIRD_MEMBERSHIP_CACHE_SECONDS`; `0` disables.
- `search` hits now carry `date`, `amount`, `state`, and `contact_id`, so choosing between
  results usually no longer needs a `fetch` per candidate (a single sales invoice returns
  ~9.7 KB of raw record). The sync index and its FTS cache gained matching schema versions
  and rebuild themselves when the record shape changes.
- `review_purchase_invoices` and reference-based reconciliation resolve a supplier's
  history from the local sync index, which now stores each document's `contact_id`. The
  previous path fetched every purchase document in the administration in batches of 100
  and filtered client-side; its early exit compared against the *match* limit, so on any
  normal administration it never fired. The scan remains as a fallback, now reading
  newest-first and stopping honestly when the rate budget runs out.
- The live-fallback `search` runs its six source scans concurrently (bounded at three
  workers, each still failing independently) instead of serially.
- A `429` whose window outlasts the retry cap now fails immediately with the bucket, the
  documented limit, and when it frees up, instead of silently burning the remaining
  retries against a five-minute window and spending more of an exhausted budget.

### Fixed

- **A token refresh no longer discards the refresh token or the granted scopes.**
  Moneybird may answer a refresh-token grant with only a new access token; the whole
  stored record was previously replaced by that response, so the refresh token vanished
  and the next expiry would have forced a re-login. An absent field now means
  "unchanged", never "cleared". A *failed* refresh raises and leaves the stored
  credentials exactly as they were, so an unreachable Moneybird cannot cost a user their
  grant, and the message names re-authentication as the remedy only when the grant is
  actually the problem.
- `suggest_bank_mutation_matches` reads Moneybird's rate-limit headers correctly.
  They do not follow the IETF RateLimit draft: `RateLimit-Remaining` is *seconds until
  reset* (it tracks `RateLimit-Reset` minus now, and exceeds `RateLimit-Limit`, which a
  request count cannot), `RateLimit-Reset` is an absolute Unix epoch rather than a delay,
  and the actual request count is in the undocumented `RateLimit-RequestsRemaining`.
  A `remaining` value above `limit` is now discarded rather than believed.
- Unpaid documents are selected with the correct per-type state vocabulary.
  `state:open` is accepted on a purchase invoice and returns zero rows, because an unpaid
  purchase invoice is `late` or `new`, never `open` — a silent empty result. Moneybird
  accepts pipe-separated alternatives, so the whole unpaid set is now one request
  (`state:open|late|reminded|pending_payment` for sales invoices,
  `state:open|late|new|pending_payment` for documents).

### Security

- Raised the optional PDF extra's minimum to `pypdf 6.15.0`, the first release with
  fixes for CVE-2026-71852 and CVE-2026-71870. Request-context mode still refuses
  attachment parsing; this protects local installations that enable the PDF extra.

## 0.6.1 — 2026-08-05

### Added

- A small typed, versioned product-workflow catalogue exposed through
  `list_supported_workflows`. The checked-in catalogue is generated from the same
  registry and lists only workflows integrated and tested end to end.
- A product/pricing vertical slice: read-only product inventory auditing, exact-decimal
  percentage/fixed/explicit price analysis, and guarded product-only bulk price updates
  with exclusions, rounding, derived semantic duplicate suppression, concrete
  administration/source-version preflight, honest known-partial outcomes, and independent
  read-after-write verification. Product updates explicitly do not claim to change
  invoices, recurring invoices, subscription templates, or subscriptions.

- `get_server_status` now reports the package version and credential state. In
  local or single-user mode it remains callable without credentials and returns
  the setup problem as data instead of failing like a Moneybird API tool.
- `moneybird_mcp/oauth_login.py`, so the interactive OAuth login runs from an installed
  package as `python -m moneybird_mcp.oauth_login`. `scripts/oauth_login.py` is now a thin
  wrapper for source checkouts; the wheel ships only the `moneybird_mcp` package, so error
  messages could not usefully point at a path under `scripts/`.
- A startup warning when a local or single-user server starts without configured
  Moneybird credentials. An MCP client reports any server that starts as connected, so
  a forgotten token previously first surfaced as a failed answer to a real question.
  Startup is not aborted: credentials can still arrive through an OAuth login later.
  The check reads local configuration only — it never contacts Moneybird and never
  refreshes or rewrites the OAuth token store, so a slow upstream cannot delay the
  server's first connection.
- The same condition is also prepended to the server instructions, which every MCP
  client hands the model at connect time, so the user is told in the conversation on
  their first question instead of receiving a tool error. The server log is the wrong
  channel on its own: an MCP client shows any server that starts as connected, and
  nobody opens the log. The notice states that it is written at startup and cannot see
  a later fix, so a user who configures credentials mid-session is not told to keep
  waiting.

- Dutch translations of the onboarding documentation: `README.nl.md`,
  `docs/getting-started.nl.md`, and `docs/data-lifecycle.nl.md`. The English and Dutch
  pages cross-link through a language selector, and `README.nl.md` ships in the source
  distribution. Technical reference, security, and maintainer documentation stay in
  English. `tests/test_licensing.py` now also pins the Dutch licence statement, so a
  translation cannot soften the source-available terms.

### Changed

- **Breaking:** renamed the installed Python import package from `moneybird` to
  `moneybird_mcp`, matching the distribution name and avoiding file ownership
  collisions with the unrelated `moneybird` project on PyPI. The console command
  remains `moneybird-mcp`; module invocations now use, for example,
  `python -m moneybird_mcp.oauth_login`. The release version is 0.6.1 so source
  checkouts and installed 0.5.0 builds no longer report the same identity.
- Reworked the public documentation around a short onboarding-first `README.md`, with
  dedicated getting-started, deployment-and-safety, tool-reference, and local-data-lifecycle
  guides under `docs/`. Simplified `SUPPORT.md`. The README no longer doubles as the full
  manual; it links to the new pages instead.
- Added PyPI, documentation, changelog, and security-policy links to the `pyproject.toml`
  project URLs, so they appear in the package metadata sidebar on PyPI.
- **Relicensed from MIT to MIT with the "Commons Clause" License Condition v1.0.**
  The project is now **source-available, not OSI-approved open source**. Inspecting,
  downloading, modifying, personal use, and internal use within your own organisation
  remain permitted free of charge. Selling the Software — including offering it as a paid
  or commercial service, providing a managed service whose value derives entirely or
  substantially from its functionality, or repackaging it commercially as a competing
  product — now requires a separate commercial licence from the Licensor (`Espaye`).
  Enquiries go to the repository owner via a GitHub issue.
- Package metadata now declares the PEP 639 custom expression
  `LicenseRef-MIT-Commons-Clause-1.0` in `pyproject.toml` and `mcpb/manifest.json` instead
  of plain `MIT`. The combination has no standard SPDX identifier; the `LicenseRef-` form is
  deliberate and must not be replaced with a well-known id to satisfy tooling.
  `tests/test_licensing.py` pins the licence text and both metadata declarations so the
  project cannot silently revert to plain MIT.
- Added a licensing section to `README.md` and a contribution-licensing statement to
  `CONTRIBUTING.md`.

This change applies to this and all future versions. It does not retroactively withdraw the
MIT terms from copies already obtained under earlier releases.

Version `0.4.0` and earlier were published under plain MIT. On 2026-07-31 those artifacts were
withdrawn from normal public distribution: PyPI releases `0.1.0` through `0.4.0` were deleted,
as were the GitHub releases for `v0.3.0` and `v0.4.0` and their attached assets. The `v0.3.0`
and `v0.4.0` tags and the project's Git history were deliberately left intact. That withdrawal
is a distribution decision, not a revocation of rights already granted; copies may persist in
third-party mirrors and caches outside this project's control. Third-party dependencies keep
their own licences.

### Fixed

- Batch sales-invoice updates now reject unknown or lookup-only fields instead of
  silently dropping them, and both prepare and execute refuse an empty patch. Credit
  invoices are verified against Moneybird's actual duplication contract — negated
  total plus draft state — without predicting provider-owned header/line layout.
- Ambiguous post-write failures now immediately warn that the mutation may already
  have been applied and must be reconciled before retrying. Direct bank bookings to
  profit-and-loss ledger accounts warn that they create no VAT posting.
- VAT analysis detects settlement journals by exact period and participating VAT
  accounts, reconstructs the pre-settlement movements, and no longer diagnoses an
  already-cleared period as anomalous. The same period-based rule blocks a second
  settlement under a different reference during both prepare and execution.
- Profit/loss and balance-sheet rows now include ledger names, numbers, and account
  types, and the common report tools have useful period defaults. Archive and pause
  previews disclose their operational consequences, while common Dutch bookkeeping
  phrases participate in compact tool search.
- **Purchase-invoice reconciliation now preserves totals in both VAT price modes.**
  Reference lines stay excl. tax when `prices_are_incl_tax` is false; scaling and
  cent rebalancing are checked against the calculated incl.-tax total before an
  approval is staged. This also fixes the combined bookkeeping-correction flow.
- Ledger-account creation now requires the Moneybird-mandated RGS 3.5 code in
  its tool schema and verifies it after creation. Ledger listings expose existing
  taxonomy codes, and VAT-rounding guidance suggests only semantically adjacent
  difference accounts instead of arbitrary expense categories.
- Direct MCP calls now receive the same compact argument-validation errors as
  compact `call_tool`. Status and prepare responses expose capability mode,
  read-only execution denials are audited, reclassification previews prefer the
  true excl.-tax line total, unlink previews/verification are complete, imported
  financial accounts resolve their identifier, and MCP serverInfo reports the
  package version. The beta version is now 0.6.1.
- Bank-mutation links with an omitted `price` now stage the mutation's current
  `amount_open` as an explicit signed price, so Moneybird never receives a nil
  amount. A verified no-op is reported as `failed`, not partial completion.
  Compact mutation lists now count invoice/document payments as bookings as
  well as direct ledger bookings, expose `amount_open` and `settlement_state`,
  and fall back to the account identifier/IBAN when an imported bank account has
  no display name.
- VAT analysis now validates its explicit whole-month range before any API call
  and no longer resolves or advertises the rounding account it does not use.
  Settlement preparation resolves `Afrondingsverschillen` only when the declared
  amount actually creates a non-zero rounding line; a missing required account
  names `rounding_ledger_account_id`, points to
  `prepare_create_ledger_account`, and shows at most three plausible candidates.
- Sales-invoice send approvals now bind and summarize the resolved delivery
  method, invoice number, total, and email recipient. Purchase-review reasons
  render ledger numbers/names instead of opaque ids and require at least two
  prior supplier invoices before calling a pattern "usual". Batch invoice
  preparation errors identify the failing zero-based entry and its reference.
- Compact `call_tool` validation failures now omit Pydantic internals, input
  dumps, and documentation URLs. Potential-invoice-duplicate warnings now
  include currency and excl./incl.-VAT totals.
- **Compact discovery can no longer hide a write behind unannotated `call_tool`.**
  The proxy now advertises itself as read-only, accepts only targets explicitly
  annotated read-only, and omits action-specific write executors from search
  results. Direct calls to those hidden executors are also rejected instead of
  falling through FastMCP's underlying catalog. Approved mutations must use the
  directly exposed, destructively annotated `execute_approved_action` tool,
  allowing the MCP client to enforce its destructive-tool confirmation policy.
- **Draft-invoice approvals now show the money being approved.** Single and batch
  invoice previews resolve the effective VAT setting/rate and return explicit
  quantity, unit price, per-line excl./VAT/incl. subtotals, per-invoice totals,
  and currency-grouped batch totals. The incl.-VAT total is included in the
  approval summary. A product's tax and ledger defaults are resolved when there
  is no previous invoice; otherwise callers must provide a tax rate when no safe
  preview default exists. Payment previews already showed both the payment and
  open document amount and remain unchanged.
- Added Windows upgrade recovery guidance: quit the MCP client before a `pip`
  upgrade, rerun after `WinError 32` to repair a partial uninstall, and prefer
  `uvx` to avoid replacing an in-use console script. Claude Code setup now also
  explains local/project/user scopes and the missing-tools symptom outside the
  scope where a server was registered.
- **Moneybird's own explanation of a rejected write is no longer thrown away.** A failed
  create reported only `Moneybird returned HTTP 422 for operation /:id/contacts.json`,
  while the response body naming the field and the reason
  (`send_invoices_to_email: includes a domain which cannot receive emails`) was read into
  a local variable and discarded. Neither a user nor an agent could correct the input from
  that message. Errors now carry the reported reason, bounded so an unexpected body cannot
  flood a tool result or the audit log, and are raised as `MoneybirdHTTPError` (a
  `MoneybirdError` subclass, so existing handlers are unaffected).
- **A rejected write is closed as failed instead of left unresolved.** Every error after
  the dispatch boundary was recorded as `ambiguous`, so a typo in an email address
  permanently wrote an unresolved entry into the bookkeeping audit trail and burned the
  approval. `ambiguous` is now reserved for what it is for — timeouts, 5xx, network
  failures, where the write genuinely may have landed. A status Moneybird answered with a
  refusal proves the refused request changed nothing. The proof is required, not assumed:
  the HTTP client counts accepted mutations for the write being executed, so a refusal
  that follows an already-accepted write still stays unresolved, and 409 Conflict is
  deliberately excluded because it can mean the record already exists. Moneybird's batch
  readers are POSTs to `.../synchronization.json`, so a mutation is identified by
  `retry_safe` rather than by HTTP method — counting a bulk read as a write would have
  dragged the next rejection straight back to unresolved.
- **Tool search returns the tool a plain request describes.** `search_tools` ranked
  `prepare_create_credit_invoice` first for "create a new contact", and did not return
  `prepare_create_contact` at all for "add contact". BM25 weights rare words heavily:
  "new" is rare across the catalogue while "contact" appears in a dozen tool names.
  Descriptions now carry the words users actually type. Across a set of plain-language
  requests, top-1 accuracy went from 2/10 to 9/10. This costs nothing in protocol bytes —
  the affected tools are hidden in compact discovery mode, so the catalogue is
  byte-identical.
- A deliberate refusal no longer renders as a crash. Every `MoneybirdError` raised by a
  tool — missing credentials, a rejected period, a failed precondition — was an exception
  type FastMCP did not recognise, so it was logged with `logger.exception` and rendered as
  a boxed multi-frame traceback with source lines in the MCP client log. The tool surface
  now translates these into FastMCP's `ToolError`, which it logs without a traceback, and
  writes the reason itself as a single line. Direct Python callers still see
  `MoneybirdError` unchanged.
- The missing-credentials message now matches the credential mode that is actually
  running. In local mode it no longer suggests `X-Moneybird-Token` (read only in
  request-context mode) or `scripts/oauth_login.py` (absent from the wheel).

## 0.4.0 — 2026-07-31

### Security

- Removed import-time and working-directory `.env` discovery. Configuration files
  are now loaded only through an explicit `--env-file PATH`, and cannot override
  values supplied by the parent process.
- Defaulted the server and Desktop bundle to `read_only`; experimental writes now require
  an explicit local or authenticated single-user capability opt-in.
- Forced request-context mode to live reads only: all writes, durable search sync/cache
  access, and attachment download/parsing are refused without credential fallback.
- Required bearer authentication for every network transport and an explicit trusted
  TLS-proxy acknowledgement for non-loopback binds.
- Bounded PDF downloads and extraction, removed current attachment-file retention, and
  hardened signed-storage redirect handling with validated DNS-to-TCP address pinning.
- Moved local PDF parsing into a disposable spawned process with a hard wall-clock
  timeout and Unix/Windows process-memory containment.
- Added capability-aware CodeQL, pinned Bandit scanning for private repositories, and
  scheduled full-history Gitleaks scanning; release artifacts now require reproducible
  builds and a CycloneDX SBOM, while newly published PyPI artifacts require verified
  publish provenance.
- Made numeric write inputs reject trailing junk, ambiguous separators, non-finite
  values, non-positive payments, and zero-value explicit bank links.
- Applied best-effort owner-only modes to explicitly configured data directories and
  current approval, audit, OAuth, sync, and FTS state files.
- Added vulnerability reporting, supported-deployment guidance, and reconciled threat/data
  boundaries.
- Added direct transport tests for numeric-address TCP pinning with original-hostname
  TLS verification, closed mixed/non-public DNS answers, and fixed Python 3.14
  compatibility in the pinned HTTPS handler.

### Changed

- Added a scoped Ruff correctness/import gate and a 70% CI coverage regression floor.
- Replaced push-triggered publication with a default-branch-only manual release
  dispatch that requires the exact version and full commit SHA, refuses any
  existing PyPI version/tag/release, and never overwrites release assets.
- Added durable atomic write claims, typed outcomes, and action-specific postcondition
  checks where defined; partial or ambiguous execution is no longer presented as verified
  success, without claiming independent bookkeeping correctness.
- Added fallback semantic fingerprints to every staged action, captured live pre-state
  for repeatable contact/invoice workflow changes, and kept every executor exception
  unresolved when a dispatch may have occurred. Contact and several create/workflow
  actions now use independent post-write reads.
- Added a versioned WriteSpec registry for all approval executors, exact
  caller-controlled header/line comparison, complete batch preflights, and
  occurrence-aware payment, credit, link, and unlink verification.
- Persisted claim owner, attempt, execution phase, dispatch timing, and reconciliation
  evidence. Added a local-only operator reconciliation CLI; unresolved dispatched
  work remains duplicate-blocking until explicitly resolved.
- Bound repeatable bank link/unlink identities to the mutation occurrence so a
  verified unlink can be followed by a later legitimate relink/unlink cycle.
- Bound bank-link approvals to the exact target occurrence, require the
  independent post-read to match both booking id and type, expose only the three
  link types whose target can be proven, and preserve invoice-currency amounts
  instead of translating them as ledger base amounts.
- Made request-context search use live Moneybird reads with membership revalidation instead of local
  JSON/FTS state.
- Hardened release automation with a `main` ref guard, source/tag verification, dependency
  audit, exact artifact matrix tests, late tag re-verification, tested-candidate/PyPI
  digest comparison, and final GitHub tag/asset repair and verification from published
  artifacts. Partial or yanked PyPI state now fails closed; legacy repair uses helpers
  from the guarded workflow commit, whose review trust still depends on repository
  controls.
- Added a lowest-supported-dependency test lane, pinned the isolated build backend,
  required two-build hash equality, emitted a reproducible CycloneDX SBOM, and
  required cryptographic verification of Trusted Publishing attestations for new
  publications.
- Made the reproducibility check emit the exact compared artifacts, so CI and the
  release publisher cannot accidentally use a separately built, non-deterministic
  wheel or source distribution.
- Documented that production release readiness still requires a `main`-restricted,
  independently reviewed `pypi` environment and a protected `v*` tag ruleset.
- Declared Pydantic as a direct runtime dependency and aligned release/package metadata.

## 0.3.0

- Published the current compact-discovery Moneybird MCP beta with 77 tools, OAuth helpers,
  durable approvals, audit logging, incremental sync, attachment extraction, and CI/release
  automation.

Earlier changes predate this maintained changelog; consult Git history for details.
