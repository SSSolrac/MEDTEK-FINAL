# Staging package recovery record

## Recovery result

The original `MedTek-Exact-Final-System` package was found in the existing
Windows Downloads folder. Its `medtek.sh verify` command was run in WSL without
running setup, startup, migrations, or experiments. It verified all 545 entries
in the supplied source and runtime SHA-256 manifests and confirmed the
historical Data Mart contains 1,700 coverage rows. The portable runtime config
and launch script specify the original catalog database, prepared-input and
legacy-input roots, presentation config, revised-history source, and disabled
execution flag.

The current authenticated checkout's 24 matching staging/runtime modules were
compared with the package source and were byte-identical. Runtime paths and
files remain in the original package. This recovery pass did not copy them,
start a staging service, or open/write its SQLite databases.

## Acceptance boundary

The recovered `staging_reference_manifest.json` identifies existing rules and
package roles, but it explicitly has `signoff_status=PENDING` and
`official_selection_status=PENDING`. The portable config also sets
`execution_enabled=false`. Those are original approval states and must remain
unchanged. The authenticated staging UI/API therefore remains disabled until
an authorized MedTek owner accepts that exact package baseline and a separate
authenticated read-only integration check is completed.

Do not run `medtek.sh setup` or `medtek.sh start` as part of this recovery:
those commands prepare or launch the older unauthenticated release. Do not run
old migration scripts, staging workers, scenario POST routes, or forecast and
simulation experiments. For future integration, map the verified paths from
`portable-runtime-config.json` and the `portable_config()` block in
`medtek.sh` into the authenticated staging service's local ignored
`backend-test/.env.staging`; keep `MEDTEK_STAGING_EXECUTION_ENABLED=0`. Never
put the recovered runtime files in the source handoff ZIP or frontend image.
