# Local MedTek review

The review server uses the authorized local runtime, read-only evidence and a
separate local account. It does not connect to Supabase or reproduce its Auth
service. Hosted accounts, invitations, recovery and live Storage still require
separate acceptance after Supabase is available. Keep the server on loopback.

## Start on this Windows workstation

Run the following in separate PowerShell terminals from the repository root.
The first requires the WSL `medtek-auth-venv` and an authorized local runtime.
Set the runtime path to your own authorized copy. Stop each process with Ctrl+C.

```powershell
$repo = (Get-Location).Path
$runtime = 'C:\path\to\authorized\runtime'
$wslRepo = (wsl wslpath -a -u "$repo").Trim()
$wslRuntime = (wsl wslpath -a -u "$runtime").Trim()
wsl --cd "$wslRepo/authenticated-release" --exec bash -lc 'exec "$HOME/medtek-auth-venv/bin/python" ops/start_review_local.py --runtime "$1"' bash "$wslRuntime"
```

```powershell
Set-Location authenticated-release/member-frontend-test
$env:MEDTEK_DEV_API_PROXY = "http://127.0.0.1:8033"
npm run dev -- --port 5174 --strictPort
```

Open http://127.0.0.1:5174/login and sign in as `owner@medtek.local`.
Read the generated local-only initial password privately in your terminal with
`wsl bash -lc 'cat ~/.local/share/medtek-review/initial-password'`.
Do not share or commit it. To choose a new password, stop the backend and
append `--reset-password` to its command. A reset removes the initial-password
file and prompts for a new local password. The local account is unrelated to
your Supabase credentials.

## Reviewed mapping support

The local forecast context accepts optional externally reviewed CSV files.
Supply their absolute Linux paths and SHA-256 pins in the backend environment
before starting it. Confirm the approval references with the data owner first.
The hash verifies file identity and cannot establish approval by itself.

- `MEDTEK_APPROVED_CATEGORY_PATH` and `MEDTEK_APPROVED_CATEGORY_SHA256`
  identify a CSV with `Product_ID,Category,Approval_Reference`.
  Partial mappings are allowed. Unmapped SKUs retain their existing status.
- `MEDTEK_APPROVED_CONVERSION_PATH` and
  `MEDTEK_APPROVED_CONVERSION_SHA256` identify a CSV with
  `Product_ID,Base_Unit,Target_Unit,Factor,Approval_Reference`.
  A factor multiplies the base quantity into the target unit. Conversion
  preview is unavailable unless every selected SKU has a confirmed base and
  the necessary factor. Preview covers the full filtered selection.

These features are opt-in and local. No approved files are bundled. Restart
the backend after changing mappings. A hosted implementation requires separately
reviewed private evidence provisioning and authorization checks.

## Independent results

`python ops/summarize_replications.py <results.json>` summarizes supplied
paired results. Each JSON array entry needs `run_id`, `workload_hash`,
`metric`, `central_seed`, `decentral_seed`, `central_value`, and
`decentral_value`. Runs must have distinct seeds across pairs, a common
workload and metric. The output reports sample deviation, standard error,
range and paired differences without assuming a normal distribution.
This command does not execute simulations. The adviser must approve the
replication design before any new runs are generated.
