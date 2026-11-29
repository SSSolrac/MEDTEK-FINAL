# MedTek groupmate installation and user guide

## Getting access

Use the private `Main(FINAL)` GitHub branch or the separately distributed
sanitized handoff ZIP. Access to GitHub does not provide Supabase project,
database, application, or private-evidence access. Ask the project owner to
invite your own email through the existing Supabase Auth project. Accept the
invitation, confirm the email, and set your password yourself. An owner must
approve your stable Auth UUID for MedTek before protected research APIs will
work. Never share the password, recovery link, JWT, or cookie.

Follow [`SETUP_WINDOWS.md`](../SETUP_WINDOWS.md) or
[`SETUP_MACOS.md`](../SETUP_MACOS.md), then open the local app at
`http://127.0.0.1:5174` and sign in. The actual accepted app includes Overview,
Sales Forecast, Distribution Models, Simulation, Scenario Comparison,
Decision Support, Historical Analytics, Data & Assumptions, Data Management,
and Revised History. The Capstone Advisory endpoint is protected and its
recommendation is shown in Decision Support; there is no separate advisory
navigation page in this release.

## Understanding values

The UI reads existing saved forecast and simulation data through protected
read-only APIs. The release does not run new forecasting or simulation
experiments. Figures retain their provenance and units. Some historical fields
or cost evidence remain unavailable and are labeled; do not interpret a blank
or unavailable field as zero. Regional hub values are reference functionality
and are explicitly not asserted as the input used by the stored simulation.

The research recommendation is CENTRALIZED within the existing evaluation.
This is a research result, not company approval. The approval state remains
NOT_GRANTED. Revised staging is unavailable until its original signoff and
official selection are accepted. Do not infer company approval from a successful
login or a displayed recommendation.

## Private evidence and safe use

Advisory, forecast, and revised-history evidence is not in Git and must be
provided separately by an authorized owner. Files are hash-checked and mounted
read-only by the server. Do not upload them to personal storage, email, public
issues, frontend assets, or the repository. If evidence is absent or fails its
integrity check, the related feature must remain unavailable; do not substitute
or fabricate values.

Use the app only on the loopback address while performing local acceptance.
Sign out when finished and stop local services with Ctrl+C in their own
terminals. Avoid multiple simultaneous API instances because the shared
read-only database role has a five-connection cap.

## Reporting defects

Report the page, local timestamp, displayed status, HTTP status, and a sanitized
error code. Do not include passwords, recovery links, cookies, JWTs, complete
database URLs, or private data in screenshots. Include exact user IDs or project
credentials only through the organization's authorized secure channel.

## Acceptance and limitations

The recorded Stage 10 report documents live authentication, all six canonical
API hashes, browser navigation, private evidence integrity, container controls,
and automated checks. It is a local acceptance record, not public deployment
approval. Production still requires database security acceptance, hosting and
HTTPS approval, backup/monitoring ownership, and a final release decision. See
[`FINAL_ACCEPTANCE_REPORT.md`](FINAL_ACCEPTANCE_REPORT.md) and
[`PRODUCTION_SECURITY_REVIEW.md`](PRODUCTION_SECURITY_REVIEW.md).
