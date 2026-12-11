# Data request for a chest X-ray TB model

*One page to send to a hospital or programme. Edit the bracketed parts.*

We are building open-source software that follows people flagged by chest
X-ray screening through to a confirmatory test and treatment. To evaluate,
and later to train, an AI reader that works on **your** patients and
equipment, we are asking for de-identified chest X-rays with their confirmed
results.

## What we need

**1. Chest X-ray images**
- Adults and children screened or investigated for TB; frontal films (PA or AP).
- DICOM is best. PNG or JPEG exported at full resolution also works.
- Both people who turned out to have TB **and people who did not**. A set
  with only TB cases cannot be used.

**2. One spreadsheet row per image**

| Column | What it is | Needed? |
|---|---|---|
| `image` | File name of the X-ray | Yes |
| `patient_id` | A code you make up; the same person always gets the same code. Not the hospital number | Yes |
| `label` | Confirmed TB: yes or no | Yes |
| `reference` | How it was confirmed: `naat` (CBNAAT/Truenat), `culture`, `smear`, `clinical` or `radiologist` | Yes |
| `site` | Which hospital or clinic | Yes |
| `age` | In years | If possible |
| `sex` | female / male / other | If possible |
| `prior_tb` | Treated for TB before: yes or no | If possible |
| `view` | PA or AP | If possible |

Laboratory confirmation (NAAT, culture or smear) is far more useful than a
radiologist's opinion: a model trained on opinions learns to agree with the
reader, not with the disease.

## How much

- **To evaluate** an existing reader at your site: about 300 films or more, with
  at least 50 confirmed TB and 50 confirmed not TB.
- **To train**: 2,000 or more, with at least 500 confirmed TB. More sites and
  more X-ray machines matter as much as more films.
- Ideally consecutive patients over a period, not hand-picked clear cases.

## Privacy: what must NOT be sent

- No names, hospital numbers, addresses, phone numbers or dates of birth.
- No full dates; the month and year of the film are enough.
- DICOM headers contain the patient's name. Run our converter **at the
  hospital** before anything leaves: `python -m training.prepare_dicom IN OUT`.
  It keeps only the pixels and gives each film a random name. The file
  `mapping.csv` it writes links back to the originals and **stays with you**.
- Please look at a sample for names printed on the film itself.

## What we will and will not do

- The data stays on [one encrypted computer / your premises]; it is not
  uploaded to any cloud or shared with anyone else.
- It is used only for [evaluation / training] of TB screening software, under
  [the data-sharing agreement dated ...] and [ethics committee approval ...].
- We delete it on request, and at the end of [period].
- You receive the results for your own site: accuracy overall and for older
  patients and previously treated patients, where readers are known to be weaker.
- Any model trained is for research until it has been validated and cleared
  by the regulator; it will not be used to make decisions about patients.

Contact: [name, organisation, email]
