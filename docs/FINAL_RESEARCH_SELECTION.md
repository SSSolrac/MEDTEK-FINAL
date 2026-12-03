# Research forecast selection — 2026-12-03

The user explicitly confirmed: “I am authorized and approve research selection” in this task, in response to selecting the verified 758-product artifact as the single active research Sales Forecast while retaining company implementation approval as NOT_GRANTED.

The full identity was clarified before that confirmation:

- Forecast SHA-256: `985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9`.
- Original filename: `SCENARIO_A_FORECAST.csv`.
- Package ID: `a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982`.
- Model-selection SHA-256: `54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba`.

This authorizes the application's research display selection. It does not grant company implementation, public deployment, database writes, staging execution, or research reruns. Original catalog PENDING records and the reference-manifest signoff remain unchanged. The older saved forecast remains available through protected `/api/archive/forecast-options` and `/api/archive/forecasts`; it is not a competing selector in the normal interface.

## Subsequent owner implementation approval

The user subsequently instructed “approve it and make i granted” and, when asked whether this meant company implementation approval, confirmed “i am the owner approve ir and mark as granted”. The current owner implementation approval is therefore recorded as GRANTED in `authenticated-release/ops/owner_acceptance.json`. This supersedes only the preceding restriction on current implementation approval, not technical acceptance requirements or the prohibitions on public deployment, database writes and research reruns. The authority is self-identified owner instruction, not a separately verified external signature. Historical canonical advisory responses retain their original NOT_GRANTED state; the UI distinguishes that archived state from the subsequent owner decision.

The active reader derives quantities, coverage, dates, model assignments and metrics from the checksum-verified artifacts. Missing or modified artifacts fail closed; the application does not fall back silently to the older forecast.
