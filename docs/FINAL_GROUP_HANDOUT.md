# MedTek group handout — current candidate

Open `http://127.0.0.1:5174/` and sign in using an approved account. Run only one backend against the shared database role.

- **Sales Forecast:** 758 products, 52 weeks in 2026, 425,717.503 mixed base units. Original SCENARIO_A_FORECAST.csv is the one selected source. The older 736-product database forecast is archived.
- **Overview:** same full-portfolio forecast; solid navy 2025 actuals and dashed gold 2026 forecast. Historical coverage is contextual, not proven product-matched; partial calendar weeks and mixed units are disclosed.
- **Simulation and decisions:** saved COSTED476 comparison covers 476 products and 287,676.222 mixed base units. It supports CENTRALIZED, research READY, scores 73.630 versus 64.478. It does not simulate every forecast product.
- **Approval:** current owner company implementation approval is GRANTED. Original archival approval remains NOT_GRANTED for traceability. Strict operating recommendation remains NOT_READY because cost/capacity/normalization evidence is incomplete. Public deployment is not authorized.
- **Historical Analytics:** observed sales and modeled 2021–2024 history are separate. Never present modeled history as observed company sales.
- **Errors:** missing evidence is shown explicitly. Do not replace missing values with zero, switch to an old forecast silently, or change source files to reproduce a prettier curve.

Current candidate: real authenticated Overview and Forecast checked; build, targeted backend/frontend regression tests and npm audit pass. Remaining interactive browser acceptance and authenticated HTTP parity are pending because the Windows helper rejects input. **Local full acceptance NO-GO; research-scope acceptance GO; public deployment NO-GO.**

See [full report](FINAL_SYSTEM_CORRECTION_REPORT.md) and [calculation reference](FINAL_CALCULATION_REFERENCE.md). Do not push, merge, deploy, rerun research or write to the database as part of this handoff.
