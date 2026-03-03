# Prerequisites

Everything you need before setting up ScamShield AI.

---

## Required

### Google Cloud Platform account

You need a GCP account with **billing enabled**. ScamShield uses Cloud Functions (2nd gen), Firestore, Cloud Tasks, and Secret Manager -- all of which have generous free tiers, but billing must be active.

- Sign up at [cloud.google.com](https://cloud.google.com/)
- Create a new project or use an existing one
- Enable billing on the project

### Python 3.11

Firebase Cloud Functions 2nd gen requires Python 3.11 specifically.

=== "macOS (Homebrew)"

    ```bash
    brew install python@3.11
    ```

=== "Ubuntu / Debian"

    ```bash
    sudo add-apt-repository ppa:deadsnakes/ppa
    sudo apt update
    sudo apt install python3.11 python3.11-venv
    ```

=== "Windows"

    Download the installer from [python.org/downloads](https://www.python.org/downloads/release/python-3110/).

Verify the installation:

```bash
python3.11 --version
# Python 3.11.x
```

### Node.js (LTS)

Required for the Firebase CLI. Any LTS version (18+) works.

```bash
node --version
# v18.x or higher
```

Install via [nodejs.org](https://nodejs.org/) or your package manager.

### Firebase CLI

```bash
npm install -g firebase-tools
```

Verify:

```bash
firebase --version
# 13.x or higher
```

Log in to Firebase:

```bash
firebase login
```

!!! note "Non-interactive environments"
    If you are running in a headless environment (e.g., SSH, CI), use `firebase login --no-localhost` and follow the URL-based auth flow.

### Google Cloud CLI (gcloud)

Required for managing secrets, viewing logs, and deploying the dashboard.

=== "macOS (Homebrew)"

    ```bash
    brew install --cask google-cloud-sdk
    ```

=== "Linux / Windows"

    Follow the [official installation guide](https://cloud.google.com/sdk/docs/install).

Authenticate:

```bash
gcloud auth login
gcloud config set project your-gcp-project-id
```

### Google Gemini API key

ScamShield uses Google Gemini Flash for scam classification and response generation.

1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey)
2. Create a new API key
3. Save it -- you will need it during [Configuration](configuration.md)

---

## Optional

### Cloudflare account (dashboard proxy)

If you plan to serve the Streamlit dashboard behind a custom domain, you need a Cloudflare account with your domain's DNS managed by Cloudflare. This is optional for local development and testing.

### ruff (Python linter/formatter)

Already installed as a dev dependency, but you can also install it globally:

```bash
pip install ruff
```

### Docker (dashboard deployment)

If you want to test the dashboard Docker container locally before deploying to Cloud Run:

```bash
docker --version
# Docker 24.x or higher
```

---

## Verify your setup

Run this checklist to make sure everything is ready:

```bash
# Python
python3.11 --version          # Python 3.11.x

# Node.js
node --version                # v18.x+

# Firebase CLI
firebase --version            # 13.x+

# Google Cloud CLI
gcloud --version              # Google Cloud SDK 4xx.x.x

# Firebase auth
firebase projects:list        # Should show your projects

# gcloud auth
gcloud auth list              # Should show your account
```

!!! tip "All checks pass?"
    You are ready. Head to the [Quickstart](quickstart.md) to get running in 15 minutes, or [Configuration](configuration.md) for detailed project setup.
