# Private evidence on Vercel

The Vercel API reads evidence from the existing private `medtek-research-evidence`
bucket with the signed-in user's Supabase JWT and the publishable API key. It does
not use a service-role/secret key. Small files are size- and SHA-256-verified,
then cached in process memory. Each cache hit rechecks the current user's
authenticated Storage read permission with a one-byte range request and the
cached object's ETag when available. The 577 MB advisory archive is streamed
and SHA-256-verified without writing it to the function bundle or `/tmp`; its
verified identity is cached for the life of that function instance, with the
same per-request authorization recheck before reuse.

## Required server settings

Set `MEDTEK_EVIDENCE_STORAGE_MODE=supabase` in the Vercel backend environment.
The API also needs `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. The incoming
`medtek_session` user JWT is used for Storage requests and is never returned to
the client or logged.

## One-time Storage read policy

The bucket remains private. The following policy is intentionally limited to:

- `SELECT` for authenticated object metadata checks and downloads only; no list,
  upload, update, delete, move, or signed-URL permissions.
- The current object version only (`archived_at IS NULL`).
- The five pinned evidence hash folders used by the application.
- Exactly the same approved Supabase Auth UUIDs configured in
  `MEDTEK_AUTH_APPROVED_USER_IDS` in Vercel.

This policy does let each approved app user directly download the five pinned
objects, including the large archive, if they call Storage themselves. It does
not make the bucket public and does not grant access to other bucket paths. Keep
the approved-user list synchronized between Vercel and this policy.

Replace the UUID placeholder below with the approved UUIDs before applying the
policy in Supabase SQL Editor:

```sql
CREATE POLICY "medtek_approved_read_pinned_evidence"
ON storage.objects
FOR SELECT
TO authenticated
USING (
  bucket_id = 'medtek-research-evidence'
  AND archived_at IS NULL
  AND storage.allow_any_operation(ARRAY[
    'object.get_authenticated_info',
    'object.get_authenticated'
  ])
  AND auth.uid() = ANY (ARRAY[
    'REPLACE_WITH_APPROVED_USER_UUID'::uuid
  ])
  AND (
    name LIKE 'sha256/42119bf1f4b27355067f3173298b8949b17facc1843b07e3ab1f52ec01bc26b9/%'
    OR name LIKE 'sha256/985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9/%'
    OR name LIKE 'sha256/54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba/%'
    OR name LIKE 'sha256/13361abe83cb8980b189097cbe09439d08603fad1b22fdd07772c8f09043b738/%'
    OR name LIKE 'sha256/77fb17945fb09376bc406fdebffafcef34ca011a5a892cc1d5429c62feaef3bf/%'
  )
);
```
