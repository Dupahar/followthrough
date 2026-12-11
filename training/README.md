# Training a TB reader on real data

Everything needed to go from a hospital's films to a model the deployed
reader can load. It is separate from the app: nothing here is deployed, and
no data or model weights are committed to the repository.

> **Research only.** A model trained here is not a medical device. Before any
> real use it needs validation on the target population and regulatory
> clearance (CDSCO in India), and the data needs a data-sharing agreement and
> ethics approval. De-identified health data is still sensitive: keep it on an
> encrypted disk, and do not upload it to Colab, Kaggle or any cloud unless
> the agreement says you may.

## What to ask the hospital for

Send [DATA_REQUEST.md](DATA_REQUEST.md). The short version: de-identified
frontal chest X-rays, a lab-confirmed yes/no for each, a made-up patient
code, and the site. Both TB and not-TB films.

## One-time set-up (Windows, NVIDIA GPU)

```powershell
python -m venv .venv-train
.\.venv-train\Scripts\python.exe -m pip install torch==2.14.1 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cu130
.\.venv-train\Scripts\python.exe -m pip install -r requirements\training.txt -r requirements\lambda-reader.txt
.\.venv-train\Scripts\python.exe -m pip install -e .
.\.venv-train\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"   # must print True
```

An 8 GB card (RTX 4060) is enough for the default settings. Tested with these
versions on an RTX 4060 Laptop GPU.

## When data arrives

```powershell
$py = ".\.venv-train\Scripts\python.exe"

# 1. At the hospital: DICOM -> de-identified PNG (mapping.csv stays there)
& $py -m training.prepare_dicom D:\from-pacs D:\tb-data\images

# 2. Check it. Fix every ERROR; read every WARNING.
& $py -m training.validate D:\tb-data\manifest.csv

# 3. A five-minute smoke run on 200 films, to see the pipeline work end to end
& $py -m training.train --manifest D:\tb-data\manifest.csv --name smoke --max-films 200 --set train.epochs=3

# 4. Find good settings (each trial is a full run; leave it overnight)
& $py -m training.sweep --manifest D:\tb-data\manifest.csv --name sweep1 --trials 12

# 5. Score the best run on the test set, once
& $py -m training.evaluate runs\sweep1-t07\predictions-test.csv

# 6. Package it for the reader and check it matches PyTorch
& $py -m training.export --run runs\sweep1-t07 --out build\model-tb --check D:\tb-data\images\some-film.png
```

The manifest format is described at the top of [manifest.py](manifest.py).

## Rules that keep the results honest

- **Splits are by patient**, from a hash of the patient code, so one person's
  films are never on both sides, and adding data later never moves anyone
  from test into training.
- **Choose settings on validation numbers only.** The test set is scored at
  the end of a run; if you pick the run with the best test score, the test
  set stops telling you anything.
- **Hold out a whole site** when you have three or more
  (`--set data.holdout_sites=["Site C"]`). How a model does at a hospital it
  has never seen is the number that predicts real use.
- **Look at the groups**, not just the total: `evaluate` reports older
  people, previously treated people, AP films and each site at the one
  threshold a clinic would use.
- **Watch for shortcuts.** If one site sends only TB films and another only
  normals, the model learns to recognise the site. `validate` warns about it.

## Using the trained model

`export` writes the same three files as `tools/export_model.py`, under a new
reader name (`ft-tb-<run>`). Copy the folder over `build/model` and deploy.
Because it is a new reader, each site must calibrate and save a threshold
for it (Site settings in the app) before results are accepted.

## What is here

| File | What it does | Needs a GPU |
|---|---|---|
| `manifest.py`, `validate.py` | Manifest format, checks, patient-level splits | No |
| `prepare_dicom.py` | DICOM to de-identified PNG | No |
| `train.py` | Fine-tuning with warm-up, augmentation, early stopping, resume | Yes (CPU works, slowly) |
| `sweep.py` | Random search over learning rates, weight decay, augmentation | Yes |
| `evaluate.py` | AUC, sensitivity and specificity with 95% CIs, by group | No |
| `export.py` | ONNX package for the deployed reader, with a parity check | No |
| `configs/default.toml` | Default settings | |

Before hospital data arrives, `tools/train_tb_head.py` trains a small TB
scoring layer on two public datasets, as a baseline to beat.
