# Followthrough in one page

*For screening programmes, hospitals, NGOs and partners.*

## The problem

AI now reads chest X-rays for signs of TB in seconds, and screening
programmes are adopting it. But a flag is only the first step: the person
still needs a doctor's review, a confirmatory test and treatment. That is
where people are lost. In one programme in Bihar, **56% of people with
presumptive TB never got the next test**. Nobody owned the next step,
deadlines slipped, and nobody noticed.

## What Followthrough does

It is the workflow around any AI reader. Every flagged person gets **a named
owner and a deadline at every step**, until they start treatment or the case
is closed for a recorded reason.

| For | What they get |
|---|---|
| **Doctors** | Flagged films to read, with the AI result hidden until they choose to open it, so their judgement stays their own |
| **Health workers** | A phone-friendly list of who is due, soonest first; one tap to record a step; reminders that never name the disease |
| **Supervisors** | Every missed deadline, automatically |
| **Programme officers** | Where people drop off, clinic by clinic; lost cases that can be reopened; thresholds calibrated on their own data |
| **Patients** | Discretion: no message or call reveals why they are being followed up |

## What makes it different

- **It works with the reader you already have.** Government, commercial or
  research readers all plug in; each gets its own locally calibrated threshold.
- **Fairness is built in.** Lower thresholds for people aged 60+ and people
  previously treated, the groups AI readers are known to under-detect.
- **Stigma-safe by design**, enforced by code and tests, not by policy alone.
- **Cheap to run.** Serverless: a few dollars a month when idle.
- **Open source** (MIT), with a full audit trail of every decision.

## Where it stands

- A working prototype is live with synthetic data:
  https://d23j1qtcejejv0.cloudfront.net/ (demo sign-ins on request).
- Integrations built: Jira Service Management, a voice agent that books
  follow-ups discreetly, and a read-only interface for AI agents.
- **Not yet used with real patients.** Before that: a TB-validated reader,
  regulatory and legal review, and deadlines agreed with a TB programme.

## What we are looking for

- **A pilot partner**: an NGO or screening network that runs AI X-ray
  screening and wants to measure and improve how many flagged people reach
  treatment.
- **Conversations** with district TB officers, health workers and doctors
  about realistic deadlines and what they need on screen.
- **De-identified data partnerships** with hospitals to evaluate readers on
  local populations ([what we ask for](../training/DATA_REQUEST.md)).

Code and documentation: https://github.com/Dupahar/followthrough
