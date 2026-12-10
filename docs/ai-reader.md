# The built-in AI reader

> The built-in reader is a stand-in so the pipeline works end to end. It is
> **not trained or validated for TB**. A real deployment plugs in a
> TB-validated reader (for example DeepCXR or qXR) under its own source name
> and calibrates a threshold for it on local data.

## Model

[TorchXRayVision](https://github.com/mlmed/torchxrayvision)
`densenet121-res224-all`: a DenseNet-121 trained on several public chest
X-ray datasets to predict 18 findings. Library and weights are Apache-2.0.
Cite: Cohen et al., "TorchXRayVision: A library of chest X-ray datasets and
models", MIDL 2022.

## How it runs

[`tools/export_model.py`](../tools/export_model.py) exports only the
convolutional trunk to ONNX (`trunk.onnx`, ~28 MB) and saves the final layer
and the model's operating points (`head.npz`). It checks that ONNX plus numpy
reproduces the PyTorch output (maximum difference ~2×10⁻⁷).

[`reader.py`](../src/followthrough/reader.py) then:

1. **Decodes** PNG or JPEG (8- or 16-bit) to greyscale.
2. **Checks quality:** at least 256 px per side, a plausible aspect ratio,
   not almost entirely dark or white, enough contrast. These catch unusable
   uploads, not subtle film problems. A failed image opens a
   `rejected_quality` case for the radiographer.
3. **Preprocesses** like TorchXRayVision: centre crop, resize to 224×224,
   scale to [-1024, 1024].
4. **Scores:** runs the trunk, applies the linear layer and sigmoid, then
   normalises each finding so the model's own operating point maps to 0.5.
5. **Combines:** the screening score is the highest normalised value among
   ten lung findings (consolidation, infiltration, lung opacity, fibrosis,
   effusion, pleural thickening, nodule, mass, lung lesion, pneumonia).
6. **Explains:** a class activation map for the strongest finding, computed
   exactly from the final feature maps and classifier weights (no gradients
   needed), overlaid on the image.

On a Lambda with 2 GB of memory a read takes under a second once warm.

## Using another reader

Partner readers that return a score can post it directly:

```http
POST /api/studies/{study_id}/ai-results
{"source": "partner-reader-v2", "model_version": "2.1", "score": 0.73, "quality_ok": true}
```

The site must first set a threshold for that `source`.
