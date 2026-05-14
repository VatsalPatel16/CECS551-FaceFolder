# FaceFolder

Organize event photos by individual faces using AI. A locally hosted Flask web application that uses RetinaFace detection and ArcFace embeddings to cluster photos by person.

## Features

- Face detection via InsightFace (buffalo_l model — RetinaFace + ArcFace)
- DBSCAN clustering to group photos by person
- Real-time progress via Server-Sent Events
- Rename, merge, and ignore person clusters
- Export photos into named subfolders
- Optional AI name suggestions via Claude (Anthropic API)
- Dark/light theme, fully local, no cloud uploads

## Setup

```bash
# 1. Create virtual environment
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python app.py
```

The app will open at http://localhost:5000 automatically.

## Usage

1. Paste the path to your photo folder in the input box and click Validate
2. Adjust DBSCAN settings if needed (eps controls similarity threshold)
3. Click "Analyze Photos" — progress is shown in real time
4. Review detected people in the gallery
5. Click any person to see their photos, rename them, or merge duplicates
6. Go to Export to copy photos into named folders

## AI Name Suggestions (optional)

Set your Anthropic API key to enable smart cluster naming:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python app.py
```

Then click "AI Name Suggestions" in the gallery view.

## Configuration

Edit `config.py` to change:

- `DETECTOR_THRESHOLD` — face detection confidence cutoff (default 0.5)
- `DBSCAN_EPS` — clustering distance threshold (default 0.5, lower = stricter)
- `DBSCAN_MIN_SAMPLES` — minimum faces to form a cluster (default 2)
- `BATCH_SIZE` — images processed per batch (default 50)

## Running Tests

```bash
pip install pytest
pytest tests/test_pipeline.py -v
```

## Supported Image Formats

JPG, JPEG, PNG, HEIC, HEIF, WEBP, BMP

## Notes

- First run downloads the buffalo_l model (~500 MB) to the `models/` directory
- All processing happens locally — no photos leave your machine
- CPU inference is used by default (ctx_id=-1); GPU requires CUDA setup
