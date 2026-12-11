# 0005. Patient messages never reveal health information

**Status:** Accepted, December 2026

## Context

TB carries strong stigma in India. Phones are often shared within a family,
and a message that mentions TB, a sputum test or a chest X-ray result can
cost someone their job or marriage prospects. Indian SMS rules also require
pre-registered templates.

## Decision

Messages come only from fixed templates (English and Hindi) with a small set
of fill-in values (name, clinic, room, date, phone). Every rendered message,
including the filled-in values, is checked against a list of forbidden
terms in both languages; a clinic named "District TB Centre" is refused.
Messages need recorded consent and are queued, not sent, until a DLT-
registered sender is in place.

## Consequences

- Messages say only "please visit [clinic] on [date] for your follow-up
  appointment"; the health worker explains in person.
- Adding a template means adding it to the checked list and to the tests.
- The Hindi templates need review by a native speaker before use.
