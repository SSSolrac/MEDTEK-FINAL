# Repository integration layout

The original team repository and accepted authenticated release have separate
histories and materially different implementations. The target root frontend
and backend each diverged from the accepted release; overwriting those trees
would risk removing existing teammate work and tested functionality.

For this integration, the existing root `src/`, `backend/`, tests, designs,
and previous commits remain intact. The accepted Stage 10 snapshot is added
under `authenticated-release/`, with its own backend, frontend, tests,
operations, deployment templates, and README. The repository root README,
`.gitignore`, and additive handoff documentation point teammates to the
correct release and setup. This is an additive integration, not a merge or
replacement of the two application trees.

The local accepted release checkpoint remains available in its original
checkout and deployment ZIP. Only the sanitized tracked source snapshot is
included here. Runtime secrets, private evidence, generated dependencies,
local environments, migration/admin helpers listed in the exclusion report,
and container archives are not included.

The release source itself is unchanged from the accepted Stage 10 baseline;
the repository integration adds organization and setup documentation. The only
source-text normalization trims an extra blank line at EOF from the copied
backend launcher so the outgoing Git diff passes whitespace checks; executable
code and research behavior are unchanged. See the [acceptance report](FINAL_ACCEPTANCE_REPORT.md),
[exclusion list](HANDOFF_EXCLUSIONS.md), and
[security review](PRODUCTION_SECURITY_REVIEW.md).
