# ScamShield AI

[![Tests](https://github.com/kn00m1/scamshield-ai/actions/workflows/test.yml/badge.svg)](https://github.com/kn00m1/scamshield-ai/actions/workflows/test.yml)
[![Deploy](https://github.com/kn00m1/scamshield-ai/actions/workflows/deploy.yml/badge.svg)](https://github.com/kn00m1/scamshield-ai/actions/workflows/deploy.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/downloads/release/python-3110/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**AI-powered honeypot system that engages scammers with culturally-authentic Indian personas to extract intelligence.**

ScamShield AI autonomously detects scam messages, classifies them, responds using AI-generated personas rooted in Indian culture, extracts evidence (UPI IDs, bank accounts, phone numbers), and reports intelligence — all in real-time.

## How It Works

```
Scam Message → Classify → Select Persona → Generate Response → Extract Evidence → Report
```

```mermaid
sequenceDiagram
    participant S as Scammer
    participant H as ScamShield AI
    participant E as Evidence Store

    S->>H: "Your KYC has expired, send Aadhaar"
    H->>H: Classify: KYC_BANKING (95%)
    H->>H: Select: Sharma Uncle persona
    H->>S: "Haan beta, KYC? Let me check... Which bank?"
    S->>H: "SBI. Send to verify@fraud.com, UPI: scam@oksbi"
    H->>H: Extract: UPI ID, email, phishing link
    H->>E: Store evidence + report intelligence
    H->>S: "One minute, getting my reading glasses..."
```

## Key Features

**3 Culturally-Authentic Personas**

| Persona | Profile | Best For |
|---------|---------|----------|
| Sharma Uncle | 67yo retired banker, Delhi — Hinglish, demands employee ID | KYC/Banking scams |
| Lakshmi Aunty | 55yo homemaker, Chennai — Tamil expressions, tangential delays | Lottery/Prize scams |
| Vikram | 35yo IT professional, Bangalore — tech-skeptic, demands FIR numbers | Digital Arrest, Job scams |

**11 Evidence Extraction Types** — UPI IDs (40+ handles), bank accounts, phone numbers, IFSC codes, Aadhaar (Verhoeff validated), PAN, emails, URLs, crypto wallets, suspicious keywords, amounts

**Strategy State Machine** — Dynamically adjusts approach: BUILDING_TRUST → EXTRACTING → DIRECT_PROBE → PIVOTING

**Production Security** — Prompt injection sanitization, OIDC-verified callbacks, rate limiting, constant-time API key validation

## Quick Start

```bash
# Clone and set up
git clone https://github.com/kn00m1/scamshield-ai.git
cd scamshield-ai
cd functions && python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Configure secrets
firebase functions:secrets:set GEMINI_API_KEY
firebase functions:secrets:set SCAMSHIELD_API_KEY

# Deploy
firebase deploy --only functions

# Test
curl -X POST \
  https://asia-south1-YOUR_PROJECT_ID.cloudfunctions.net/guvi_honeypot \
  -H "Content-Type: application/json" \
  -H "x-api-key: $SCAMSHIELD_API_KEY" \
  -d '{
    "sessionId": "test-001",
    "message": {"sender": "scammer", "text": "Your KYC has expired", "timestamp": 123},
    "conversationHistory": [],
    "metadata": {"channel": "SMS", "language": "English", "locale": "IN"}
  }'
```

See the [full setup guide](docs/getting-started/quickstart.md) for detailed instructions.

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | Firebase Cloud Functions (Python 3.11, 2nd gen) |
| LLM | Google Gemini Flash (with automatic fallback) |
| Database | Cloud Firestore (sessions, evidence index, rate limits) |
| Dashboard | Streamlit on Cloud Run (9 pages) |
| CI/CD | GitHub Actions + Workload Identity Federation (keyless) |
| Proxy | Cloudflare Workers |
| Security | OIDC verification, prompt injection sanitizer, rate limiter |

## Architecture

```
functions/
├── main.py                          # Entry point — exports guvi_honeypot
├── guvi/
│   ├── handler.py                   # Webhook handler (auth + request parsing)
│   ├── models.py                    # Pydantic models (request/response/session)
│   └── callback.py                  # Intelligence reporting with retries
├── engine/
│   ├── orchestrator.py              # Pipeline: classify → persona → extract
│   └── context.py                   # Dynamic prompt assembly
├── gemini/
│   ├── client.py                    # Gemini Flash client with fallback
│   └── prompts/
│       ├── classifier.py            # Scam type classification
│       └── personas/                # 3 Indian personas + selection logic
├── extractors/
│   ├── regex_patterns.py            # 11 evidence types (UPI, bank, phone, etc.)
│   └── keywords.py                  # 11 keyword categories, weighted scoring
├── firestore/
│   └── sessions.py                  # Session storage with batch updates
├── tasks/
│   └── callback_scheduler.py        # Cloud Tasks delayed callback
└── utils/
    ├── sanitizer.py                 # Prompt injection defense
    ├── oidc.py                      # Cloud Tasks token verification
    ├── rate_limiter.py              # Per-session rate limiting
    └── logging.py                   # Structured JSON logging

dashboard/                           # Streamlit dashboard (9 pages)
tests/                               # Test suite mirroring source structure
```

## Beyond the Problem Statement

ScamShield AI was built for the GUVI India AI Impact Buildathon, but goes significantly beyond the requirements:

- **Cross-session intelligence** — Links evidence across conversations to build scammer profiles
- **Strategy state machine** — Self-correcting conversation approach, not just static responses
- **Cultural authenticity** — Personas with real Indian speech patterns, family references, and cultural context
- **Production hardening** — Security audit, prompt injection defense, OIDC verification
- **Full CI/CD** — Keyless deploys via Workload Identity Federation
- **Interactive dashboard** — Session replay, evidence search, analytics, network graphs

## Documentation

- **[Getting Started](docs/getting-started/quickstart.md)** — Clone to running in 15 minutes
- **[Architecture](docs/architecture/overview.md)** — System design with diagrams
- **[Building ScamShield](docs/building-scamshield/00-prologue.md)** — Educational series on how it was built
- **[API Reference](docs/api-reference/request-response.md)** — Full endpoint spec
- **[Deployment](docs/deployment/firebase-functions.md)** — Deploy to your own GCP project
- **[Contributing](docs/contributing/contributing.md)** — Add personas, extractors, and more

## Contributing

We welcome contributions! See [CONTRIBUTING.md](CONTRIBUTING.md) for the quick guide, or the [full contributing docs](docs/contributing/contributing.md) for details.

Good first contributions:
- Add a new persona (see [tutorial](docs/contributing/adding-personas.md))
- Add a new evidence extractor (see [tutorial](docs/contributing/adding-extractors.md))
- Improve regex patterns for Indian financial identifiers
- Add support for regional languages

## License

[MIT](LICENSE)
