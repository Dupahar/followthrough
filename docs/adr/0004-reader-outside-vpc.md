# 0004. Reader Lambda outside the VPC, API Lambda inside with no internet

**Status:** Accepted, December 2026

## Context

The API function needs the database, which sits in isolated subnets. The
reader function needs S3. Giving a VPC function access to S3 or other AWS
APIs needs a NAT gateway (about $35 a month) or interface endpoints (about
$8 a month each), well over budget.

## Decision

- The API function runs in the isolated subnets and talks only to Aurora.
  It signs S3 upload forms and view links locally, which needs no network
  call, so it needs no internet route.
- The reader function runs outside the VPC with read access to `uploads/`,
  write access to `heatmaps/`, and permission to invoke the API function. It
  hands its result to the API function, which owns all database writes.

## Consequences

- No NAT or endpoint costs.
- The reader can never reach the database directly.
- The API function cannot call AWS APIs that need the network (for example
  sending SMS). Such features will run in a separate function outside the
  VPC, triggered by the API function the same way.
