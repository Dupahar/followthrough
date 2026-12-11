# Voice-over script for the 3-minute video

The video is silent. This script matches each scene's timing, so you can record
it (a phone in a quiet room is enough) and lay it under the video. Read at a
calm pace: about 390 words in three minutes.

To add your recording, save it as `public/voiceover.mp3`, add
`<Audio src={staticFile("voiceover.mp3")} />` inside `Demo` in `src/Demo.tsx`
(import `Audio` from `remotion`), and run `npm run render:demo`.

| Time | Scene | Say |
|---|---|---|
| 0:00 | Hook | Today, AI can flag signs of TB on a chest X-ray in seconds. But a flag is only the first step. |
| 0:06 | The problem | In one programme in Bihar, fifty-six percent of people with suspected TB never got the next test. Not because anyone decided that. Nobody owned the next step, there was no deadline, and nobody noticed. |
| 0:18 | Why now | Reading the X-ray is being solved. India's TB programme already uses AI reading in its screening campaigns. What happens after the flag is not. |
| 0:26 | Brand | This is Followthrough. From an AI flag to a confirmed diagnosis and treatment, with nobody lost in between. |
| 0:32 | How it works | Every flagged person gets a named owner and a deadline at every step, from the upload to the start of treatment. If a deadline is missed, the case goes up the chain until someone acts. |
| 0:45 | 1. Upload | A radiographer finds the person and uploads the film. The AI reads it in under a minute, and unusable images are sent back for a re-take. |
| 0:58 | 2. Triage | Each site sets its own threshold for each AI reader, with lower thresholds for older people and people treated before, whom AI is known to miss more often. |
| 1:10 | 3. Doctor | The doctor decides. The AI result stays hidden until the doctor opens it, and that choice is recorded. Then they see the score, the threshold, and where the AI looked. Disagreeing needs a reason. |
| 1:26 | 4. Owners | Once referred, the case belongs to a health worker, with a date. A tracker shows how far the person has got, and one tap records the next step. |
| 1:40 | 5. Escalation | A missed deadline goes to the supervisor, then to the programme officer as lost. And a lost case can be reopened exactly where it stopped. |
| 1:53 | 6. Phones | Health workers use it on their phones. Reminders go out in English and Hindi, and they never name the disease, the test or a result. |
| 2:07 | 7. Dashboard | The programme officer sees where people drop off, and who is past deadline right now. |
| 2:19 | 8. Calibration | Thresholds come from the site's own validation data, with confidence intervals, checked against the WHO targets. |
| 2:30 | Under the hood | It runs serverless on AWS in Mumbai for a few dollars a month when idle, with a private database, a full audit trail, and automatic, tested deploys. It is open source. |
| 2:43 | What's next | Next: service-desk tickets with timers for every case, voice reminders, and a first pilot. Before any real patient, it needs a TB-validated reader and regulatory review. |
| 2:53 | Close | Followthrough. Nobody lost in between. |
