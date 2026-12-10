# Case workflow

The rules live in [`src/followthrough/workflow.py`](../src/followthrough/workflow.py)
(pure functions) and [`triage.py`](../src/followthrough/triage.py). Every
change goes through [`services.py`](../src/followthrough/services.py), which
writes the audit log.

## States

```mermaid
stateDiagram-v2
    direction LR
    [*] --> rejected_quality: image fails quality check
    [*] --> routine: score below threshold
    [*] --> flagged: score at or above threshold

    rejected_quality --> closed: re-take
    flagged --> referred: doctor agrees
    flagged --> closed: doctor disagrees
    referred --> sample_collected: sample collected
    referred --> closed: declined
    sample_collected --> confirmed: result positive
    sample_collected --> closed: result negative
    confirmed --> closed: treatment started / declined

    rejected_quality --> lost: deadline missed twice
    flagged --> lost
    referred --> lost
    sample_collected --> lost
    confirmed --> lost
    lost --> referred: reopen (back where it stopped)
    lost --> closed: transferred

    routine --> [*]
    closed --> [*]
```

A person can also be **transferred** to another provider from any open
state. Every closed case records an outcome: `clinician_override`,
`retaken`, `declined`, `negative`, `treatment_started` or `transferred`.

## Owners and deadlines

| State | Waiting on | Deadline (placeholder) |
|---|---|---|
| rejected_quality | radiographer | 24 h |
| flagged | doctor | 24 h |
| referred | health worker | 48 h |
| sample_collected | health worker | 72 h |
| confirmed | health worker | 7 days |
| lost | programme officer | none |

A missed deadline is **escalated** once: the case passes to the assignee's
supervisor with a fresh deadline. A second miss marks it **lost**, owned by
the programme officer, who can reopen it where it stopped. Deadlines are
placeholders until agreed with the programme (for example a district TB
officer).

## Triage

- Each site sets a **threshold per AI reader**. Scores from different
  readers, or versions of one reader, are not comparable.
- Optional lower thresholds for people **aged 60+** and people **previously
  treated for TB**, groups AI readers under-detect (Qin et al., *Lancet
  Digital Health*, 2021). The lowest applicable threshold wins.
- Thresholds are **versioned**; every result stores the version and the
  value applied.
- Warnings are attached for **AP-view** films and **children** under 15.

## The doctor's read

- Only a doctor at the case's site can agree or disagree, and only through a
  recorded read. Disagreeing requires a reason.
- The web app hides the AI result until the doctor opens it, and the read
  records whether they did (`ai_shown_first`), so automation bias can be
  studied.

## Patient messages

Templates (English and Hindi) never name the disease, the test, the body
part or a result. Every rendered message, including filled-in values such as
the clinic name, is checked against a list of forbidden terms. Messages need
the person's recorded consent and a phone number, and are only queued:
nothing is sent until a messaging channel is approved (SMS in India needs
TRAI DLT registration).
