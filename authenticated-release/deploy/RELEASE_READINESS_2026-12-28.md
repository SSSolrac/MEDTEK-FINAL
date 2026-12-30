# MedTek release readiness

## Scope

The reviewed Git branch is `panel-revisions`. At the start of this review,
its remote tip was `82c4243`. Recheck the exact commit after further changes.
The production Git branch remains `Main(FINAL)`; do not merge or push to it
as part of this review.

The previously staged `medtek-final` Vercel build was marked Ready without
assigning the live domain. A Ready build establishes build completion only.
The live domain is `https://medtek-final.vercel.app`. Verify the deployment
identity and current alias in the Vercel dashboard before any promotion.

## Release checks

1. Run the frontend production build and targeted backend regression tests.
   The focused auth, forecast trace, hosted-context, mapping, replication,
   advisory-egress, verified-summary and private-evidence suite passed 82 tests
   and 12 subtests. The frontend production build and 19 mocked browser checks
   passed. An isolated authenticated workflow passed against six canonical
   responses and verified forecast context, trace and logout.
2. Confirm the candidate uses the existing production configuration, exact
   HTTPS origin, secure cookies, verified database TLS and the approved
   Auth UUID allowlist. Never copy credentials into Git or the frontend.
3. Check `/api/healthz` and `/api/readyz` independently. A successful
   liveness response does not establish database readiness. Verify a real
   authorized login, an unapproved account denial and logout on an explicitly
   permitted candidate origin.
4. Verify the private summary is accessible with the user's JWT. Compare
   canonical advisory response hashes, test forecast/history/simulation/
   comparison/decision pages and exports, and confirm Storage logs show no
   repeated large archive downloads. If a required object is absent, stop
   and obtain separate owner approval for private provisioning.
5. Check hosted capability separately. The optional read-only forecast context
   adapter is installed but disabled until an authorized operator provisions
   and pins private unit evidence. Category and conversion mappings are
   separately opt-in. Hosted SKU-level history remains unavailable. Do not
   deploy local credentials or local data.
6. Check aggregate database connections across serverless instances against
   the restricted role limit. Review the documented PUBLIC TEMP and
   large-object privileges and obtain production boundary acceptance.
   Avoid global privilege changes.
7. Record the previous deployment ID and rollback plan. Obtain explicit
   approval for the live alias, then promote only the verified candidate.
   Check readiness and login on the live origin after promotion.

No database migrations, research reruns, paid upgrades or privilege changes
are part of this checklist.
