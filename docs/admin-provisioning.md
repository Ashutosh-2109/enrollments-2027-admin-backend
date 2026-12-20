# Admin provisioning on the existing DynamoDB table

Admin login reads `ADMIN#<Firebase Authentication UID>` / `PROFILE` directly. No GSI6 is required. Student lookup still uses GSI5. Use the exact case-sensitive UID from Authentication → Users in the portal's Firebase project. Verify the person's identity, email and intended role before granting access. The Google account must have a verified email in an allowed domain.

## Add an admin from the portal

After the first super admin is set up, open **Admins → Add admin**. Check the name and Google account email carefully before saving. The backend looks up the email in the same Firebase project, reuses an existing UID or creates a passwordless account, and writes an `admin` profile to DynamoDB. No email is sent. Ask the new admin to sign in with that Google account. To grant full access, use **Make super admin** separately.

Before deployment, check that existing admin profiles match the verified sign-in email as well as the UID. The backend Firebase service account needs permission to look up and create users. If Firebase succeeds but the database write fails, retry with the same email. The existing Firebase identity is reused. Firebase alone does not confer portal access.

For local testing use **Sign in as local super admin** and a fictional email such as `reviewer@example.com`. The local launcher allows only `example.com`.

## Existing numeric ID or ROLE item

Back up the source item first. Run from the repository root in a trusted backend environment with the correct Firebase project, AWS account, `AWS_REGION`, `DYNAMODB_TABLE_NAME` and `ALLOWED_EMAIL_DOMAINS`. For production leave both emulator endpoints unset. The operator needs Firebase user lookup and DynamoDB read access, plus transactional put and delete permissions to apply.

Replace the sample values. Use the source item's actual sort key, either `ROLE` or `PROFILE`.

```sh
python -m devtools.migrate_admin --table YOUR_TABLE --old-id 001 --sk ROLE --uid FIREBASE_UID
```

Review the dry run. Append `--apply` to that command only after checking the table, UID and role. This moves one item, deleting the legacy key in the same transaction. It rejects a conflicting UID, email mismatch or existing destination. A missing role defaults to `admin`. Repeat for each legacy account. Already UID-keyed profiles with matching or absent `firebase_uid` require no move.

## First super admin

If there is no previous item, create one using these string values in DynamoDB's plain JSON view. Replace both UID placeholders, name, email and timestamps. Use the backend's timestamp prefix for role updates.

```json
{
  "PK": "ADMIN#FIREBASE_UID",
  "SK": "PROFILE",
  "firebase_uid": "FIREBASE_UID",
  "name": "Admin Name",
  "email": "admin@example.com",
  "role": "admin",
  "created_at": "__dt__2026-12-20T00:00:00+00:00",
  "last_modified_at": "__dt__2026-12-20T00:00:00+00:00"
}
```

Set `role` to `god` for the first trusted super admin. Manage later promotions through **Admins**.

After deploying the backend, verify that a listed admin gets `registered` from login and can open Account. An unlisted Google user with an allowed domain gets `not_listed` and HTTP 403 on protected routes. A persistent HTTP 503 warrants checking the backend logs, AWS region, table name and read permissions.
