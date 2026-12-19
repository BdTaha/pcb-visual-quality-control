# PCB visual quality inspection

[![Application checks](https://github.com/BdTaha/pcb-visual-quality-control/actions/workflows/ci.yml/badge.svg)](https://github.com/BdTaha/pcb-visual-quality-control/actions/workflows/ci.yml)
**Python · PyTorch · FastAPI · SQLite · Docker**

Upload a circuit board photo. The app identifies the board family, compares it with known good boards and suggests a damage type. An inspector makes the final call. The dashboard tracks model alerts and confirmed rejections separately.

| VisA photo · PCB4 | ResNet-18 heatmap | Inspector’s overlay |
|:---:|:---:|:---:|
| <img src="data/raw/PCB_samples/pcb4_anomaly_002.JPG" width="300" alt="PCB4 with a visibly darkened connector"> | <img src="docs/images/heatmap.png" width="224" alt="Patch scores peak around the left connector and board center"> | <img src="docs/images/overlay.png" width="300" alt="Red regions above the patch threshold on the original PCB4 photo"> |

**What caught the model’s attention?** VisA labels this board with burn damage and dirt. Its RGB anomaly score reached **2.89× the board-family threshold**. The red overlay shows where a separate patch model found unusual features. It guides inspection and can extend beyond the actual defect. On this example the v1.3 damage network missed the defect even though the RGB detector flagged the board. The operator reviews both signals.

[Browse 16 example boards](data/raw/PCB_samples) · [Read the evaluation](#evaluation) · [Run locally](#start-locally) · [View the French report](output/pdf/Rapport_Controle_Qualite_PCB.pdf)

## Inspect a board with v1.3

[Watch the three-minute demo](output/demo/PCB_System_Demo.mp4) · [French slides](output/presentation/Controle_Qualite_PCB_FR.pptx) · [English slides](output/presentation/PCB_Quality_Control.pptx)

**1. Locate the issue.** The board classifier chooses one of four designs. The damage network suggests a defect type for the whole photo. With the localization weights installed, numbered boxes highlight unusual regions and the component classifier identifies the part underneath.

| Suspected damage | Component identification |
|:---:|:---:|
| <img src="output/demo/screenshots/03-result-panel.png" width="400" alt="Detected board damage with numbered inspection zones"> | <img src="output/demo/screenshots/05-part-inspector.png" width="400" alt="Component classifier showing a selected capacitor and its alternatives"> |

**2. Review the result.** The inspector can correct the type, assign severity and record a decision. [View the review form](output/demo/screenshots/06-review-form.png) or [inspect the decision history](output/demo/screenshots/10-history.png).

**3. Compare batches.** The dashboard separates model alerts from human rejections. These example batches are simulated.

![Quality dashboard with simulated batches and per-category totals](output/demo/screenshots/09-quality.png)

## Evaluation

The project uses **4,416 PCB photos** from [Amazon Science VisA](https://github.com/amazon-science/spot-diff), including 4,016 normal boards and 400 defective boards across four designs.

| Task | Result | Evidence |
|---|---:|---|
| Board identification | 799 / 799 historical photos | [Board CNN](reports/board_cnn.json) |
| Defective boards detected | 86 / 100 | [Damage network](reports/damage_net.json) |
| Normal boards flagged in error | 71 / 400 | [Damage network](reports/damage_net.json) |
| Suggested type matched an annotation | 51 / 150 | [Type evaluation](reports/damage_net.json) |
| Component recognition | 3,614 / 3,650 crops | [Component CNN](reports/part_cnn.json) |

The damage network missed 14 defective boards. Its 500 evaluation images were withheld from supervised fitting but had been used in earlier experiments. All component designs were represented in training. The inspector reviews every board.

*Photos from Amazon Science VisA under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Screenshots and the demo show the inspection workflow on sample photos.*

## Start locally

The repository includes trained classifiers and the RGB and patch reference banks. Use Docker Desktop with Linux containers. From the project root run

```sh
docker compose up --build -d --wait
```

Open [the app](http://localhost:8000), choose a [sample photo](data/raw/PCB_samples) and select **Inspect board**. Board identification, damage assessment and manual component identification run on CPU. [Health](http://localhost:8000/api/health) should show `board-cnn-v1`, `damage-net-v1` and `part-cnn-v1`.

**Heatmaps and numbered zones** also require the original ResNet-18 weights from Torchvision. In the Python 3.11 development environment described below, run this once from the repository root and restart the service.

```sh
python -c "import torch; from torchvision.models import ResNet18_Weights as W; torch.save(W.IMAGENET1K_V1.get_state_dict(progress=True, check_hash=True), 'models/exp02/backbone.pt')"
docker compose restart inspection
```

Confirm `localization_detector: exp02` in the health response. The service verifies the saved file against the recorded checksum. Without it, localization is unavailable. The training dataset is unnecessary for inference.

Stop with `docker compose down`. SQLite persists in the `inspection-data` volume. The interface binds to localhost and has no authenticated inspector accounts.

To run RGB scoring alone, without localization, in PowerShell:

```powershell
$env:PCB_DETECTOR='baseline'
docker compose up -d --force-recreate --wait
```

Unset that variable and recreate to return to the default supervised assessment, EXP01 score and EXP02 visualization. Set `PCB_DETECTOR=exp02` only to reproduce the older patch-scoring workflow. Baseline mode has no localization. Thresholds and models must not be modified using final-test results.

## What the app does

1. Validates JPEG/PNG content (5 MiB, 16 million pixels maximum), previews the image in memory and estimates PCB1-PCB4; a manual category override is available.
2. Computes the frozen EXP01 RGB anomaly score and threshold flag, with an independently identified EXP02 patch map/regions. The map neither determines nor explains the RGB decision; the API and interface disclose this separation. Scores are not probabilities. Every inspection requires human review, including scores below threshold.
3. Uses the image and EXP01 score relative to its category threshold to suggest whether damage is visible and, when supported, one likely type. The operator can copy or override a suggestion. Only saving a human review changes the final decision.
4. Persists results, derived maps, model identity and simulated batch membership in SQLite. Full uploaded photos and filenames are not retained. Explicitly saved training crops persist separately. saved maps are derived image information. History is paginated and filterable.
5. Records accepted/rejected/further-review decisions, optional operator defect type and severity, comments and dated audit revisions. Conflicting edits return HTTP 409.
6. Creates simulated batches and shows per-category totals, human rejection rates and model alert rates separately. Minimum-sample guards and configurable rate/rise thresholds apply; these are simulation alerts, not evidence of real production drift.

The dashboard retains the original anomaly threshold for comparable batch statistics. Human rejection rate = rejected / (accepted + rejected). Model alert rate = flagged / scored inspections. Pending/further-review cases do not enter final human-decision denominators. Repeated uploads count as inspections, not unique physical pieces. Model-rise comparisons require matching model versions. Limits default to 10 samples/category, 20% rate and 10 percentage-point increase.

No validated automatic severity, unknown-object rejection, industrial certification, physical sorting, causal diagnosis, multi-user identity assurance or proven lighting robustness is provided.

## Classification models (v1.3)

Three classifiers are designed in this project and trained **from random initialization**: no pretrained weights, no ready-made architectures. They are defined in [`app/ournet.py`](app/ournet.py). `SmallCNN` stacks pairs of 3×3 convolutions with batch normalization, ReLU and max pooling, then applies global average pooling and a linear layer. `TabularNet` is an MLP with batch normalization and dropout. Weights are stored as plain NumPy arrays with a SHA-256 checksum. Loading never unpickles code.

| Question | Model | Input | Training data | Held-out result |
|---|---|---|---|---|
| Which board is this? (PCB1–PCB4) | `board-cnn-v1`, SmallCNN 16-32-64-128, 295k parameters | whole photo, 128×128 | 3,254 official-train normal photos | **799 / 799** on the historical final test, including **399 / 399** defective boards ([report](reports/board_cnn.json)) |
| What kind of damage? | `damage-net-v1`, TabularNet 128-64, 30k parameters, 10 sigmoid outputs | 160 appearance features shared with the forest | the forest's 659 training images; configuration chosen by 5-fold CV | 86 / 100 damaged boards found, 71 / 400 normals flagged; 51 of 150 type suggestions matched ([report](reports/damage_net.json)) |
| Which component is this? | `part-cnn-v1`, SmallCNN 24-48-96-192, 663k parameters | square crop around a part, 64×64 | 11,753 crops from 644 photos, transferred from 57 hand-drawn reference boxes | **3,614 / 3,650 (99.0%)** crops from 200 unseen photos; 28 of the 36 errors are mounting holes, 5 are pin headers ([report](reports/part_cnn.json)) |

**Board family.** With `Identify automatically`, the board CNN now chooses PCB1–PCB4, and the RGB detector of that family scores the photo. Its confidence is shown and saved with the inspection. The earlier closest-reference method remains the fallback when the CNN is missing.

**Damage type.** Our network replaces the scikit-learn Extra Trees forest by default. Set `PCB_DAMAGE_MODEL=forest` to use the forest. Training is short (30 epochs) with strong weight decay (0.1), both chosen by cross-validation. A longer first version saturated its outputs and gave a near-zero damage score to an obviously burnt demo board. On the same 500 withheld images, our network finds 86% of damaged boards with 17.75% false alarms, against the forest's 88% at 20%. It suggests a type much more often (150 alerts against 67) and gets more of them right (51 against 38), but its precision is lower (34% against 57%). Treat these as advisory, like the forest.

**Component type.** VisA has no component labels. We drew one box per part on a single reference photo of each board family ([`reference_boxes.json`](data/metadata/parts/reference_boxes.json)). We then aligned every other photo of the family to that reference with FFT phase correlation and transferred the boxes. This turned 57 hand-drawn boxes into 17,593 labelled crops, split by photo (11,753 train, 2,190 validation, 3,650 test). Classes: resistor, capacitor, IC, SMD LED, through-hole LED / IR diode, pin header, USB connector, crystal, potentiometer, ultrasonic transducer, mounting hole and background. All four board designs appear in every split, so the score measures new photos of known boards. **Components on unseen board designs are not validated.**

**What the page shows after an upload.** The verdict comes first: damage found or not, plus the likely defect type. If either the RGB detector or the damage network flags the board, the photo shows up to six numbered zones. These come from the EXP02 anomaly map. A large flagged area is split into its strongest peaks, each with a part-sized box. For each zone, the component CNN names the part underneath. Below 50% confidence, the page writes "component uncertain" and shows the best guess. The suggested defect type comes from the whole-image damage network and is shared by all zones. When a board is flagged but no map cell crosses the pixel threshold, as on the two PCB2 samples, the page asks for a full manual check. Technical details and the heatmap are collapsed below.

Under **Identify another component by clicking**, you can name any part on the photo, set the selection size with a slider, correct the answer and select **Save as training example**. The crop is stored in `data/runtime/part_labels/<type>/` and is used the next time the model is retrained. Only explicitly saved crops are retained for retraining.

Retrain (VisA data and EXP01 banks required for the damage network):

```powershell
python -m scripts.train_board_cnn     # models/board_cnn, reports/board_cnn.json (~7 min CPU)
python -m scripts.train_damage_net    # models/damage_net, reports/damage_net.json
python -m scripts.build_part_crops    # data/parts/crops.npz from reference boxes + saved labels
python -m scripts.train_part_cnn      # models/part_cnn, reports/part_cnn.json (~15 min CPU)
```

New endpoints: `POST /api/parts/classify` (image crop → component type and probabilities) and `POST /api/parts/labels` (crop + `label` → saved training example). `/api/health` reports `board_classifier` and `part_classifier`.

## Earlier Extra Trees classifier (v1.2)

With the forest fallback active, `POST /api/inspect` returns an advisory `assessment` containing `version`, `damage_detected`, `damage_score` and `suggested_type`. The score is an uncalibrated forest vote. A vote of at least 0.50 flags suspected damage. The strongest type needs at least 0.35 support, otherwise the interface shows “Type uncertain”. A negative result has no suggested type. Older records and inspections without a compatible classifier have a null assessment. Neither the model nor the “Use suggested type” button saves a review.

The multi-output Extra Trees classifier uses the normalized EXP01 score and local contrast, position and color differences from normal PCB templates. EXP02 maps remain separate. Labels come from VisA’s per-category `image_anno.csv` files. They cover melting, bent parts, missing and extra components, scratches, contamination, misplacement, burns and other damage. Some types are rare. Cracks and severity remain operator-only. Multiple annotations can be true, but the interface suggests at most one type.

Training used 360 validation normals and 299 historical anomalies. Templates use 64 normal training images per category. Unlike the original normal-only detectors, this experiment reuses part of the old test set for supervised learning. It cannot be evaluated as a new model on the original 799-image benchmark. The reserved demo images were excluded.

On the 500 historical images withheld from supervised training with known categories, the model found 88/100 damaged boards and flagged 80/400 normal boards (81.6% accuracy, 20% false positives). Of 168 alerts, 67 included a type and 38 of those matched at least one annotation (56.7%). None of the four scratch suggestions matched. Treat suggestions as experimental. See `reports/damage_assessment.json`. Independent production images are still needed.

To refit after restoring the full VisA PCB data and EXP01 banks, use `python -m scripts.train_damage` in the development environment. It replaces the numeric forest and its evaluation report. The runtime verifies the forest checksum and uses NumPy without loading pickled objects.

## Historical detector results (11 December 2026)

Historical final set: 799 real images (400 normal, 399 defective), true category supplied; this does not measure end-to-end auto-category defect performance. Three demonstration cases are excluded. Model selection and thresholds were frozen before final evaluation.

| Model | Image AUROC | Defect recall | Precision | F1 | Normal false rejection |
|---|---:|---:|---:|---:|---:|
| EXP01 RGB references | 0.895 | 68.2% | 87.7% | 0.767 | 9.5% |
| EXP02 ResNet18 patch distribution | 0.806 | 50.4% | 87.4% | 0.639 | 7.25% |

EXP02 pixel AUROC is 0.968 on resized 224x224 grids, not full-resolution masks. Its confusion matrix (TN, FP, FN, TP) is (371, 29, 198, 201). Recall by category: PCB1 61%, PCB2 27%, PCB3 23%, PCB4 90.9%. **The proposed 90% recall target is missed. Neither model supports unattended acceptance.**

Version 1.1 selects EXP01 for image decisions: observed accuracy **79.35% versus 71.59%** for EXP02 on these same 799 historical images. Recall improves from 50.38% to 68.17%; false rejection increases from 7.25% to 9.5%, within the proposed global 10% limit. EXP02 maps remain a separate visual aid. This operational selection is informed by existing results; it is not new independent validation. Evidence: `reports/accuracy_improvement.json`.

The version 1.1 automatic-category scoring check matched all 799 historical category labels and produced the same accuracy, recall and confusion matrix. This is an observed result on known VisA categories, not a guarantee for unknown objects or a new holdout measurement; its protocol is recorded in the same report.

A higher-resolution EXP03 candidate was fitted on the original normals (448x448, 56x56 grid, 100 features, max patch scoring). A deterministic 160-image development subset selected RGB/patch fusion and per-category calibration. On the remaining 639 historical images, EXP03 achieved 77.93% accuracy, 67.71% recall and 11.875% false rejection; frozen EXP01 achieved 79.19%, 68.34% and 10%. EXP03 was rejected for deployment. Initial/revised selection, calibration, predictions and the once-only comparison are retained under `reports/exp03_*`. These images had all been evaluated earlier and are not an independent holdout. Unsuccessful candidate weights remain local and are excluded from the portable deployment ZIP; its metadata, source and measured evidence are retained.

EXP02 was chosen on normal validation plus deterministic synthetic perturbations: synthetic recall 93.9% versus 82.2% for EXP01. These synthetic defects did not represent real defects well; this is a negative result, not a reason to tune on the final test. Auto-category accuracy was 360/360 only on known normal validation images.

Historical v1.1 Docker CPU HTTP benchmark: 5 warmups + 100 sequential validation requests, concurrency 1, p50 92 ms, p95 100 ms, maximum 197 ms, throughput 10.67 requests/s. Includes auto category, localization, HTTP and persistence. The current workflow remains within the 2 GiB container limit; previous EXP02-only measurements are retained in `reports/performance_exp02.json`. CPU: AMD Ryzen 5 5600H (6 cores / 12 threads). Single local Docker host; no second physical machine or industrial cadence claim. Full conditions: `reports/performance.json`.

## Reproduce and verify

Python 3.11:

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest --junitxml=reports/tests.xml
.venv/Scripts/python -m ruff check app
.venv/Scripts/python -m mypy app
```

On Linux use `.venv/bin/python`. Required tests: 29 pass, statement/branch coverage 90.08%, enforced floor 85%. Numerical and API/storage tests are separate from measured ML accuracy. GitHub Actions runs these checks and a container health check; the workflow runs on repository pushes; inspect its actual status in GitHub Actions.

For training on Windows, activate the environment first. The VisA download is 1.93 GB before extraction.

```powershell
.\.venv\Scripts\Activate.ps1
python scripts/download_visa.py  # Windows: downloader uses curl.exe
python scripts/prepare_visa.py
# Use the existing project split and keep the original experiment metadata intact.
python -m scripts.train_baseline --output tmp/rebuilt/exp01
python -c "from scripts import experiment as e; e.OUTPUT=e.ROOT / 'tmp/rebuilt/exp02'; e.fit()"
```

To serve the rebuilt models directly on Windows, use the same activated Python environment and run these PowerShell commands.

```powershell
$env:PCB_MODEL_DIR = (Resolve-Path tmp/rebuilt/exp01).Path
$env:PCB_PATCH_MODEL_DIR = (Resolve-Path tmp/rebuilt/exp02).Path
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check the training script `--help` and existing manifests before rerunning preparation; do not overwrite frozen delivery artifacts. EXP02 uses 3,254 normal training images, fixed 64 feature channels, normal-validation quantiles (image 95%, pixel 99.5%, strict greater-than flags), ResNet18 ImageNet1K_V1 features and covariance regularization 0.05. Fit took about 227 s on the local CPU. Seed 42 and artifact hashes are recorded. The current final set has already been consumed; `python -m scripts.experiment final` deliberately refuses to overwrite the existing evaluation. Future model development needs a new independent holdout. Benchmark: `python scripts/benchmark.py`; error illustrations: `python -m scripts.error_analysis`.

## API

- `POST /api/inspect`: multipart `file`, optional `category=auto|pcb1|pcb2|pcb3|pcb4`, optional `batch_id`.
- `GET /api/inspections`: limit, offset, optional category and batch_id; `GET /api/inspections/{id}` for full details.
- `POST /api/inspections/{id}/reviews`: human_decision, review_comment, expected_revision, optional defect_type/severity. GET the same path for paginated audit history.
- `POST /api/batches`: JSON name; `GET /api/batches`.
- `GET /api/quality`: optional batch_id/category, minimum (2-1000), limit and increase as fractions.
- `GET /api/health`: storage, reference categories, active detector, damage classifier and localization model.

`PCB_DB_PATH`, `PCB_MODEL_DIR`, `PCB_PATCH_MODEL_DIR` override paths for Python launches. Model checksums are checked at startup. Storage failures return 503 rather than a false success.

Set `PCB_PORT` to change the Compose host port (default 8000). Report regeneration requires the original VisA data and evidence: install `requirements-docs.txt`, then run `python scripts/build_report.py`. See `scripts/build_slides.mjs` for the slide builder requirements. You can edit the PPTX directly.

## Historical project materials (v1.1)

[French report](output/pdf/Rapport_Controle_Qualite_PCB.pdf) · [Presentation](output/presentation/Soutenance_PCB.pptx) · [Evaluation protocol](docs/PROTOCOLE_EVALUATION.md) · [Data integrity audit](reports/data_integrity.json)

## Dataset and model credits

VisA by Amazon Science is licensed CC BY 4.0. Original images/masks and derived figures retain this attribution. Dataset: https://github.com/amazon-science/spot-diff ; archive: https://amazon-visual-anomaly.s3.us-west-2.amazonaws.com/VisA_20220922.tar ; licence: https://creativecommons.org/licenses/by/4.0/ . Metadata records are under `data/metadata/visa/`.

Patch distribution implementation is inspired by PaDiM (Defard et al., 2020): https://arxiv.org/abs/2011.08785 . Frozen ResNet18 weights are torchvision ImageNet1K_V1: https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html . Torchvision software uses BSD-3-Clause; pretrained-weight/data terms remain applicable and are not a blanket commercial-use guarantee.
