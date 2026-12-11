# 0006. Design of a TB reader trained on partner data

**Status:** Accepted for research, December 2026. Extends
[0002](0002-workflow-not-model.md): the workflow stays the product and the
reader stays replaceable; this is a research track that starts when hospital
data arrives.

## Context

Hospitals may share de-identified chest X-rays with lab-confirmed results.
We do not yet know how many: plausibly a few hundred films at first, a few
thousand later, from one to a handful of sites. Training runs on one 8 GB
GPU (RTX 4060) so the data never leaves the machine. The result must run in
the existing reader: ONNX Runtime on a CPU Lambda, inside a 250 MB package,
with a heatmap for the doctor.

## Decision

### One network, chosen for small data

**DenseNet-121, starting from TorchXRayVision's weights** (pretrained on
several large public chest X-ray datasets; Apache-2.0), with one
output: TB or not.

| Part | Choice | Why |
|---|---|---|
| Backbone | DenseNet-121, 7 million parameters | The best-supported chest X-ray starting point with a licence that allows commercial use. Small enough to fine-tune on hundreds of films without memorising them, and to run in about a second on a CPU. |
| Starting weights | Chest X-ray pretraining, not ImageNet | With little data, the starting point matters more than the architecture. The trunk already encodes consolidation, effusion, fibrosis and nodules: the findings TB produces. |
| Input | One greyscale frontal film, 224 x 224, the reader's own preprocessing | Training and serving share one function, so there is no train/serve mismatch. |
| Output layer | Global average pooling, then one linear unit and a sigmoid | With this exact shape, the class activation map is the true reason for the score, not an approximation. It costs nothing at serving time. |
| Loss | Binary cross-entropy, positives weighted by class balance | Standard, and robust when TB films are the minority. |

### Train in stages that match how much data there is

| Films with confirmed results | What is trained | Tool |
|---|---|---|
| Under about 500 | Only the output layer, on frozen features | `tools/train_tb_head.py` |
| About 500 to 2,000 | Output layer, then the last dense block (`train.unfreeze = "last_block"`) | `training/train.py` |
| Over about 2,000 | Output layer, then the whole network (`train.unfreeze = "all"`) | `training/train.py` |

Every fine-tune first trains the new output layer alone for a few epochs
(the trunk frozen), then unfreezes at a rate ten times lower. A randomly
initialised layer otherwise sends large, meaningless gradients into good
pretrained features. AdamW, cosine decay, mixed precision, early stopping on
validation AUC.

Augmentation is mild and anatomical: small rotation, shift, zoom, brightness
and contrast. **No left-right flips** (the heart's side is anatomy) and no
heavy crops (TB favours the upper zones; cropping them away removes the
signal).

### Not a mixture of experts

A mixture-of-experts network splits data between sub-networks. With a few
thousand films, each expert would see too few to learn anything the shared
trunk does not. What a mixture is meant to deliver, we get more cheaply and
more transparently:

- **Differences between sites and patient groups** are handled by
  calibration, which the app already has: a threshold per site and per
  reader, with lower thresholds for people aged 60+ and previously treated.
- **Robustness and a sense of uncertainty** come from an ensemble of three to
  five runs with different seeds, averaged. Their disagreement flags films
  the model is unsure of. This is a later step, once one model is good.
- **Several readers at once** is already supported: any partner reader posts
  its score through the API, and each has its own threshold.

### What "good" means

A model is worth piloting only if, on a **site it was never trained on**:

1. It reaches the WHO target for a triage test: at least 90% sensitivity
   with at least 70% specificity, with the lower end of the 95% confidence
   interval reported, not just the point estimate.
2. It beats both baselines on the same films: the general reader and the
   frozen-feature output layer.
3. Sensitivity for people aged 60+ and previously treated is within 10
   points of the overall figure at the same threshold, or the gap is covered
   by a lower subgroup threshold.

Settings are chosen on validation data only. The test split and any held-out
site are scored once.

## Alternatives considered

- **Vision transformers and chest X-ray foundation models** (for example
  RAD-DINO, CXR Foundation). Their features may be stronger, but their
  licences need checking (some are research-only), ViT-B is about 330 MB (over the
  Lambda limit without a container), and transformers need more data to
  fine-tune well. Revisit as a frozen feature extractor if the licence and
  size allow.
- **Higher resolution (448 or 512).** Small lesions such as miliary nodules
  and thin-walled cavities are easier to see, and published TB readers use
  it. It costs four times the compute and is only worth it with a few
  thousand films. First thing to try after the first full fine-tune.
- **Keeping the 18 general findings as extra outputs.** Might regularise
  training, but needs labels the hospitals will not send. Not now.
- **Training from scratch.** Needs hundreds of thousands of films.

## Consequences

- The trained model is a new reader with a new name, so each site must
  calibrate a threshold for it before results are accepted.
- At 224 pixels the model can miss small or subtle disease. This limit is
  stated wherever results are reported.
- Two public datasets (Shenzhen, Montgomery) give a baseline to beat before
  any partner data arrives; they are too small and too clean to prove more.
- A trained model is a medical device once used on patients: validation on
  the target population and CDSCO clearance come first.
