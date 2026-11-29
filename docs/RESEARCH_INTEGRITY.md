# Research integrity verification

The accepted release must preserve the six canonical response hashes listed
in [`FINAL_ACCEPTANCE_REPORT.md`](FINAL_ACCEPTANCE_REPORT.md). Canonical JSON
uses sorted keys, compact separators, UTF-8, `ensure_ascii=False`, and
`allow_nan=False`, then SHA-256.

Use the authenticated parity helper from the `authenticated-release/` root
against the authorized localhost API. It asks for the approved Auth account
interactively; passwords and tokens must not be passed as command-line
arguments or stored in logs. Do not run a parity helper against an untrusted
public endpoint. Do not update expected hashes to accommodate a mismatch.

No migration, forecasting or simulation experiment, research-row write, or
Storage write is part of setup or parity verification. Preserve the
CENTRALIZED research recommendation and NOT_GRANTED company approval status.
Staging stays disabled until original signoff and selection requirements are
complete. Regional hub reference values must retain their documented
provenance and must not be described as stored simulation inputs unless
verified as such.

Detailed evidence hashes, endpoint outputs, and test scope are recorded in
[`authenticated-release/deploy/STAGE10_ACCEPTANCE_STATUS.md`](../authenticated-release/deploy/STAGE10_ACCEPTANCE_STATUS.md).
