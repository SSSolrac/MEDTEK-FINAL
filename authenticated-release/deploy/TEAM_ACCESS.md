# MedTek team access operations

This runbook is for an authorized Supabase project owner and MedTek application
administrator. It does not invite or authorize anyone by itself.

## Invite and activate a team member

1. Confirm the intended recipient and their work email through the team's
  approved channel.
2. In the existing Supabase project, open **Authentication → Users → Add
  user → Send invitation**. Use the approved frontend origin and callback
  path. Do not use project Dashboard credentials as an application account.
3. The recipient accepts the email invitation and completes email confirmation
  and password setup themselves. Never ask them to send a password or recovery
  token to an administrator.
4. In **Authentication → Users**, verify the account is confirmed and copy its
  stable Auth UUID. Supabase project membership and a Supabase Auth user are
  separate identities.
5. Two authorized reviewers check the UUID and add it to
  `MEDTEK_AUTH_APPROVED_USER_IDS` in the deployment secret manager. Apply the
  reviewed secret change by restarting/redeploying the API. Do not authorize
  all signups, all `authenticated` role members, or an email domain.
6. The member signs in through the MedTek UI. Verify `/api/auth/me` returns the
  approved identity and that the member can reach only the protected API
  operations assigned to this application.

For local development, keep UUIDs in the ignored
`backend-test/.env.auth`; never commit a populated config. The checked-in
`.env.auth.example` contains no approved UUIDs or credentials.

## Password recovery

The member requests recovery from the MedTek sign-in interface, opens the
message themselves, and sets the new password in the MedTek reset form. The
callback must use an exact URL currently allowed by the existing project's
Auth redirect configuration. Do not repeatedly submit recovery requests when
Supabase reports throttling. The response deliberately does not reveal
whether an address belongs to an account.

## Revoke application access

1. Remove the member UUID from the application allowlist and apply the reviewed
   secret-manager change/redeploy. This is the immediate MedTek authorization
   control; the backend checks UUID approval independently of email text.
2. Confirm the account is denied by MedTek with HTTP 403 and cannot call a
   confidential API. Do not use another user's session to verify denial.
3. If the member should lose access to the Supabase project itself, separately
   remove their project membership. If policy requires revoking all project
   Auth sessions, use the approved owner procedure in Supabase and verify the
   intended scope before doing so; project membership changes do not
   automatically equal application-allowlist changes.
4. Record the reviewer, date, reason, allowlist version, and verification
   result without recording a password, session cookie, JWT, or recovery link.

## Credential and change boundaries

- Application users set their own passwords through Auth email flows.
- The backend uses only the project's publishable/legacy anon key for Auth
  proxy requests; never use a Secret/service-role key in the frontend or this
  runtime.
- Database credentials, CA files, Auth allowlists, and the publishable key
  belong in protected local files or a production secret manager, never Git.
- Invitation, allowlist, project membership, database role, and production
  deployment changes are independently reviewed actions.
