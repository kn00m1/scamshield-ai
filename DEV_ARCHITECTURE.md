# ScamShield AI: Development Quick Reference

> For comprehensive documentation, see the [docs site](docs/index.md).

## Quick Commands

```bash
# Setup
cd functions && python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Tests
PYTHONPATH=functions pytest tests/ -v

# Lint
ruff check functions/ dashboard/ tests/

# Deploy
firebase deploy --only functions

# Logs
gcloud logging read 'resource.type="cloud_run_revision"' --project=your-gcp-project-id --limit=50

# Dashboard (local)
cd dashboard && streamlit run app.py
```

## Key Files

| What | Where |
|------|-------|
| Entry point | `functions/main.py` |
| Handler | `functions/guvi/handler.py` |
| Models | `functions/guvi/models.py` |
| Orchestrator | `functions/engine/orchestrator.py` |
| Gemini client | `functions/gemini/client.py` |
| Personas | `functions/gemini/prompts/personas/` |
| Extractors | `functions/extractors/regex_patterns.py` |
| Tests | `tests/` (mirrors source structure) |

## Processing Flow

```
Request → Auth → Parse → Classify → Select Persona → Generate Response → Extract Evidence → Update Session → Callback (if triggered) → Return Response
```

## Scam Types

KYC_BANKING, DIGITAL_ARREST, JOB_SCAM, SEXTORTION, LOTTERY_PRIZE, TECH_SUPPORT, INVESTMENT_SCAM, INSURANCE_SCAM, ROMANCE_SCAM, LOAN_SCAM, CUSTOM_DUTY, CRYPTO_INVESTMENT

## Personas

| Persona | Scam Types | Profile |
|---------|-----------|---------|
| sharma_uncle | KYC, Insurance, Custom Duty | 67yo retired banker, Delhi |
| lakshmi_aunty | Lottery, Romance | 55yo homemaker, Chennai |
| vikram_professional | Digital Arrest, Sextortion, Crypto | 35yo IT pro, Bangalore |

## Documentation

- [Getting Started](docs/getting-started/quickstart.md) — Setup and first deploy
- [Architecture](docs/architecture/overview.md) — System design
- [API Reference](docs/api-reference/request-response.md) — Endpoint spec
- [Contributing](docs/contributing/contributing.md) — How to contribute
