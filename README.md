# Visual quality control for PCB images

Repository: [BdTaha/pcb-visual-quality-control](https://github.com/BdTaha/pcb-visual-quality-control). Runnable package: [release v1.1.0](https://github.com/BdTaha/pcb-visual-quality-control/releases/tag/v1.1.0).

Academic prototype for three students. FastAPI, SQLite and a frozen RGB image detector and separately identified ResNet18 patch maps support human inspection of VisA PCB1-PCB4 images. No camera or sorting hardware is connected.

## Start locally

Download and extract `PCB_Project_Delivery.zip` from the release above (it includes the frozen models). With Docker Desktop's Linux engine running, run from the extracted directory:

```sh
docker compose up --build -d --wait
```

Open http://localhost:8000 or http://localhost:8000/docs. Stop with `docker compose down`. SQLite persists in the `inspection-data` volume; do not remove that volume unless its history is disposable. The app binds only to localhost and has no authenticated inspector accounts. CPU inference needs no GPU or API key. First build requires Internet access. Container memory limit: 2 GiB.

Models are mounted read-only from `models/exp01` and `models/exp02`; large `.npz` and `.pt` files are excluded from Git. The delivery ZIP includes these frozen artifacts, code and three reserved demonstration images. A source-only clone must first reproduce training or obtain the delivery artifacts; a clone alone does not provide predictions. Invalid/missing artifacts are disclosed in `/api/health`, with baseline fallback or image-validation-only mode. Check `active_detector: exp01` and `localization_detector: exp02`: version 1.1 uses the better-performing RGB image decision with separate patch maps.

To run RGB scoring alone, without localization, in PowerShell:

```powershell
$env:PCB_DETECTOR='baseline'
docker compose up -d --force-recreate --wait
```

Unset that variable and recreate to return to the default EXP01 image decision plus EXP02 visualization. Set `PCB_DETECTOR=exp02` only to reproduce the older patch-scoring workflow. Baseline mode has no localization. Thresholds and models must not be modified using final-test results.

## What the app does

1. Validates JPEG/PNG content (5 MiB, 16 million pixels maximum), previews the image in memory and estimates PCB1-PCB4; a manual category override is available.
2. Computes the frozen EXP01 RGB anomaly score and threshold flag, with an independently identified EXP02 patch map/regions. The map neither determines nor explains the RGB decision; the API and interface disclose this separation. Scores are not probabilities. Every inspection requires human review, including scores below threshold.
3. Persists results, derived maps, model identity and simulated batch membership in SQLite. Uploaded original images and filenames are not retained; saved maps are derived image information. History is paginated and filterable.
4. Records accepted/rejected/further-review decisions, optional operator defect type and severity, comments and dated audit revisions. Conflicting edits return HTTP 409.
5. Creates simulated batches and shows per-category totals, human rejection rates and model alert rates separately. Minimum-sample guards and configurable rate/rise thresholds apply; these are simulation alerts, not evidence of real production drift.

Human rejection rate = rejected / (accepted + rejected). Model alert rate = flagged / scored inspections. Pending/further-review cases do not enter final human-decision denominators. Repeated uploads count as inspections, not unique physical pieces. Model-rise comparisons require matching model versions. Limits default to 10 samples/category, 20% rate and 10 percentage-point increase.

No automatic defect-type classification, validated severity, unknown-object rejection, industrial certification, physical sorting, causal diagnosis, multi-user identity assurance or proven lighting robustness is provided.

## Measured results (11 December 2026)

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

Docker CPU HTTP benchmark: 5 warmups + 100 sequential validation requests, concurrency 1, p50 92 ms, p95 100 ms, maximum 197 ms, throughput 10.67 requests/s. Includes auto category, localization, HTTP and persistence. The current workflow remains within the 2 GiB container limit; previous EXP02-only measurements are retained in `reports/performance_exp02.json`. CPU: AMD Ryzen 5 5600H (6 cores / 12 threads). Single local Docker host; no second physical machine or industrial cadence claim. Full conditions: `reports/performance.json`.

## Reproduce and verify

Python 3.11:

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest --junitxml=reports/tests.xml
.venv/Scripts/python -m ruff check app
.venv/Scripts/python -m mypy app
```

On Linux use `.venv/bin/python`. Required tests: 22 pass; statement/branch coverage 88.01%, enforced floor 85%. Numerical and API/storage tests are separate from measured ML accuracy. GitHub Actions runs these checks and a container health check; the workflow runs on repository pushes; inspect its actual status in GitHub Actions.

Data/training (download is large; keep free disk space):

```sh
python scripts/download_visa.py  # Windows: downloader uses curl.exe
python scripts/prepare_visa.py
python scripts/split_pcb.py
python scripts/train_baseline.py
python -m scripts.experiment fit
python -m scripts.experiment validate
python -m scripts.experiment freeze
```

Check the training script `--help` and existing manifests before rerunning preparation; do not overwrite frozen delivery artifacts. EXP02 uses 3,254 normal training images, fixed 64 feature channels, normal-validation quantiles (image 95%, pixel 99.5%, strict greater-than flags), ResNet18 ImageNet1K_V1 features and covariance regularization 0.05. Fit took about 227 s on the local CPU. Seed 42 and artifact hashes are recorded. The current final set has already been consumed; `python -m scripts.experiment final` deliberately refuses to overwrite the existing evaluation. Future model development needs a new independent holdout. Benchmark: `python scripts/benchmark.py`; error illustrations: `python -m scripts.error_analysis`.

## API

- `POST /api/inspect`: multipart `file`, optional `category=auto|pcb1|pcb2|pcb3|pcb4`, optional `batch_id`.
- `GET /api/inspections`: limit, offset, optional category and batch_id; `GET /api/inspections/{id}` for full details.
- `POST /api/inspections/{id}/reviews`: human_decision, review_comment, expected_revision, optional defect_type/severity. GET the same path for paginated audit history.
- `POST /api/batches`: JSON name; `GET /api/batches`.
- `GET /api/quality`: optional batch_id/category, minimum (2-1000), limit and increase as fractions.
- `GET /api/health`: storage, reference categories and active detector.

`PCB_DB_PATH`, `PCB_MODEL_DIR`, `PCB_PATCH_MODEL_DIR` override paths for Python launches. Model checksums are checked at startup. Storage failures return 503 rather than a false success.

Set `PCB_PORT` to change the Compose host port (default 8000). Report regeneration requires the original VisA data and evidence: install `requirements-docs.txt`, then run `python scripts/build_report.py`. The slide builder uses the installed Codex Artifact Tool runtime; its environment paths are documented at the top of `scripts/build_slides.mjs`. The delivered PPTX is directly editable without that runtime.

## Deliverables and remaining external steps

French report and editable presentation are under `output/`. Evidence: `reports/data_integrity.json` (no exact byte duplicates among 4,416 images; no perceptual-dedup claim), `reports/delivery_check.json` (fresh directory and database on this host), `reports/final_evaluation.json`, `final_predictions.csv`, `freeze.json`, `error_examples.png`, `performance.json`, `deployment.json`, `coverage.json`, `tests.xml`. See `docs/Journal_Avancement_Projet_IA.md`, `FICHE_CADRAGE.md`, `PROTOCOLE_EVALUATION.md` and `SOUTENANCE.md`.

Team names/class, actual student contributions and peer reviews, checkpoint dates, deadline, teacher approval and second-machine acceptance remain to complete. Roles are proposals until the students review and own the work. Do not invent three weekly checkpoints from work performed on one day. The supplied rubric has conflicting report limits (6 versus 30 pages); the prepared six-page report requires teacher confirmation. Deliver all files 48 hours before the confirmed presentation date.

## Attribution and AI disclosure

VisA by Amazon Science is licensed CC BY 4.0. Original images/masks and derived figures retain this attribution. Dataset: https://github.com/amazon-science/spot-diff ; archive: https://amazon-visual-anomaly.s3.us-west-2.amazonaws.com/VisA_20220922.tar ; licence: https://creativecommons.org/licenses/by/4.0/ . Metadata records are under `data/metadata/visa/`.

Patch distribution implementation is inspired by PaDiM (Defard et al., 2020): https://arxiv.org/abs/2011.08785 . Frozen ResNet18 weights are torchvision ImageNet1K_V1: https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html . Torchvision software uses BSD-3-Clause; pretrained-weight/data terms remain applicable and are not a blanket commercial-use guarantee.

Implementation, experiment execution and draft deliverables were prepared with an AI assistant. Students must review, understand and verify them, cite assistance as required, and record their own actual contributions. No human contribution or teacher approval is asserted by generated materials.
