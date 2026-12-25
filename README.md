# Crust Axiom

A lightweight host-side Python event adapter for the Crust ecosystem. This is an independent integration with [Axiom](https://axiom.co/docs/restapi/ingest), not a native `.crust` standard library yet or an official partnership.

## Event lanes

- Bounty lifecycle: slot ID, status, approved amount and public GitHub handle (when present).
- Research: controlled track, PR number and pinned revision (when present).
- Benchmark: ID, revision, fixture size, measured CPU ms, peak RSS bytes, optional median CU and checked cases.
- Structured logs: dedicated `CrustLogHandler` supports fixed event codes, not arbitrary log messages. Future `std.Log` compiler integration must preserve this boundary.

`send()` only accepts canonical structured fields and uses a fixed Axiom HTTPS endpoint with redirects disabled. No raw prompts, source, request headers, wallet addresses, payout details, OAuth data, session tokens or free-text logs. Batched, no retry; delivery is not durable or exactly once. Event IDs are deterministic snapshot fingerprints, not signed proof receipts.

## Setup

Set `AXIOM_TOKEN` (dataset-scoped ingest token) and `AXIOM_DATASET` in the server's secret configuration. `CRUST_AXIOM_ENABLED=1` is required to enable ingestion. Never paste credentials in issues, client builds or logs. The deployment must have a reviewed dataset retention policy and budget. See [Axiom documentation](https://axiom.co/docs/restapi/ingest).

## Development

Run `python3 -m unittest discover -s tests` from the repository root. Tests use fake tokens and a mock transport. The upstream integration target is [Solizardking/Crust](https://github.com/Solizardking/Crust). No live data ingestion by tests.
