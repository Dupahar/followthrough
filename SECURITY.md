# Security policy

Followthrough is a prototype. It must only hold synthetic or public data.

## Reporting a vulnerability

Please report security problems privately through
[GitHub security advisories](https://github.com/Dupahar/followthrough/security/advisories/new),
not as public issues. Include steps to reproduce and the commit you tested.
We aim to acknowledge reports within a week.

## Design summary

- **Sign-in:** Amazon Cognito, no self sign-up. API Gateway verifies the
  access token; the API takes the user from the token and never from the
  request body. The local "dev" sign-in mode must never be exposed.
- **Isolation:** every query is limited to the signed-in user's site; other
  sites' records return "not found".
- **Database:** Aurora PostgreSQL in private subnets with no internet route.
  The application role authenticates with short-lived IAM tokens; no
  application password exists.
- **Images:** private, encrypted S3 bucket. Uploads use 10-minute signed
  forms (PNG/JPEG, 20 MB maximum, server-chosen keys); viewing uses 10-minute
  signed links. Cross-origin uploads are allowed only from the app's own site.
- **Web app:** strict Content-Security-Policy, HSTS, no framing, no referrer.
- **Patient messages:** checked so they never reveal health information.

## Known gaps before real patient data

- Multi-factor authentication is not enforced yet.
- No database migration tool yet (schema changes need care).
- No alarms or WAF in front of the API (API Gateway throttling only).
- A legal and regulatory review (DPDP Act, CDSCO guidance) has not been done.
