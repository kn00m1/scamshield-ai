# ScamShield AI Dashboard

Real-time monitoring dashboard for the ScamShield AI honeypot system.

## Setup

```bash
# Install dependencies
pip install -r dashboard/requirements.txt

# Authenticate with GCP (for Firestore access)
gcloud auth application-default login
```

## Run

```bash
streamlit run dashboard/app.py
```

Opens at `http://localhost:8501`.

## Pages

| Page | Description |
|------|-------------|
| Live Sessions | Real-time session feed with auto-refresh (10s) |
| Evidence Explorer | Search/filter extracted UPIs, bank accounts, phones |
| Analytics | Scam type distribution, confidence histograms, timelines |
| Intelligence | Cross-session scammer network view |

## Data Sources

Reads from two Firestore collections (read-only):

- **`honeypot_sessions`** — Session state, evidence, strategy, callback status
- **`evidence_index`** — Cross-session evidence tracking

## Authentication

Uses Application Default Credentials (ADC):

- **Local dev:** `gcloud auth application-default login`
- **Cloud Run:** Automatic via attached service account
