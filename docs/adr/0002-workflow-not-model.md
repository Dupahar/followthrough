# 0002. Build the follow-up workflow, not a new AI model

**Status:** Accepted, December 2026

## Context

Several validated chest X-ray readers for TB already exist (for example
qXR, CAD4TB, Lunit INSIGHT CXR), and WHO recommends their use for screening.
Field reports from Indian programmes show that people are lost after the AI
flag: in one Bihar programme 56% of people with presumptive TB never got the
confirmatory test. Training a competitive model needs large, licensed,
labelled datasets the team does not have.

## Decision

Followthrough owns the workflow after the flag (owners, deadlines,
escalation, audit, stigma-safe messages) and treats the AI reader as a
replaceable component. Any reader can post a score through
`POST /api/studies/{id}/ai-results`. A built-in demo reader
(TorchXRayVision DenseNet-121, Apache-2.0) makes the pipeline work end to
end, and is labelled as not TB-validated everywhere it appears.

## Consequences

- Each site calibrates a threshold per reader on its own data; thresholds
  are versioned and every case records the version it was triaged with.
- Lower thresholds can be set for people aged 60+ and people previously
  treated for TB, groups the literature shows AI under-detects.
- The product's value does not depend on beating established readers.
