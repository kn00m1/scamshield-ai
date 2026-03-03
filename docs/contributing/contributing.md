# Contributing to ScamShield AI

Thank you for your interest in contributing to ScamShield AI. This guide covers the workflow for submitting changes, from setting up your development environment to getting your pull request merged.

## Code of Conduct

We follow the [Contributor Covenant Code of Conduct](https://www.contributor-covenant.org/version/2/1/code_of_conduct/). Be respectful, constructive, and inclusive.

## Development Setup

### Prerequisites

- Python 3.11
- Node.js (for Firebase CLI)
- Git
- A GCP project (for integration testing only; unit tests run offline)

### Quick Start

```bash
# Clone the repository
git clone https://github.com/your-org/scam-detection.git
cd scam-detection

# Install Firebase CLI
npm install -g firebase-tools

# Set up Python environment for functions
cd functions/
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install pytest ruff
cd ..

# Run tests to verify setup
pytest tests/ -v

# Run linter
ruff check functions/ dashboard/ tests/
```

### Local Environment Variables

Copy the example env file and fill in values for local testing:

```bash
cp .env.example .env.local
```

For the dashboard, create a local secrets file:

```bash
cat > dashboard/.streamlit/secrets.toml <<EOF
DASHBOARD_PIN = "123456"

[api]
SCAMSHIELD_API_KEY = "your-local-api-key"
EOF
```

## How to Contribute

### 1. Find or Create an Issue

- Browse [open issues](https://github.com/your-org/scam-detection/issues) for something to work on
- If you want to add a feature or fix a bug not yet tracked, create an issue first
- Wait for confirmation before starting large changes

### Issue Labels

| Label | Meaning |
|-------|---------|
| `good first issue` | Suitable for newcomers |
| `enhancement` | New feature or improvement |
| `bug` | Something is broken |
| `extractors` | Related to regex/keyword extractors |
| `personas` | Related to honeypot personas |
| `dashboard` | Related to the Streamlit dashboard |
| `ci-cd` | Related to CI/CD pipeline |

### 2. Fork and Branch

```bash
# Fork the repository on GitHub, then:
git clone https://github.com/YOUR-USERNAME/scam-detection.git
cd scam-detection
git remote add upstream https://github.com/your-org/scam-detection.git

# Create a feature branch from main
git checkout -b feature/your-feature-name main
```

**Branch naming conventions:**

| Prefix | Use |
|--------|-----|
| `feature/` | New features |
| `fix/` | Bug fixes |
| `refactor/` | Code restructuring |
| `docs/` | Documentation changes |
| `test/` | Test additions or fixes |

### 3. Make Your Changes

Follow the project's coding standards:

- [Coding Standards](coding-standards.md) -- Python style, imports, type hints
- [Testing Guide](testing-guide.md) -- How to write and run tests
- [Adding Personas](adding-personas.md) -- Tutorial for new honeypot personas
- [Adding Extractors](adding-extractors.md) -- Tutorial for new evidence extractors

### 4. Test Your Changes

```bash
# Run the full test suite
pytest tests/ -v

# Run linter
ruff check functions/ dashboard/ tests/

# Run formatter
ruff format functions/ dashboard/ tests/
```

All tests must pass before submitting a PR. The CI pipeline runs the same checks.

### 5. Commit Your Changes

Write clear, descriptive commit messages:

```bash
git add functions/extractors/regex_patterns.py tests/guvi/test_extractors.py
git commit -m "Add GSTIN extraction pattern for tax-related scams

Adds regex pattern to extract GST Identification Numbers (GSTIN)
from scammer messages. Includes parametrized tests covering
valid formats, edge cases, and false positive prevention."
```

**Commit message guidelines:**

- First line: imperative mood, under 72 characters
- Blank line, then longer description if needed
- Reference the issue number: `Fixes #42`

### 6. Push and Create a Pull Request

```bash
git push origin feature/your-feature-name
```

Then create a PR on GitHub. Use this template:

```markdown
## Summary
- Brief description of what changed and why

## Changes
- List of specific changes made

## Test Plan
- [ ] All existing tests pass (`pytest tests/ -v`)
- [ ] New tests added for new functionality
- [ ] Linter passes (`ruff check functions/ dashboard/ tests/`)
- [ ] Tested locally with sample scam messages (if applicable)

Fixes #ISSUE_NUMBER
```

## PR Review Process

1. **Automated checks** -- CI runs tests and linting on every PR
2. **Code review** -- At least one maintainer reviews the code
3. **Feedback** -- Address review comments and push updates
4. **Merge** -- After approval and passing CI, the PR is merged to `main`
5. **Deploy** -- Merging to `main` triggers automatic deployment

### What Reviewers Look For

- Tests for new functionality
- Type hints on public functions
- Google-style docstrings on public functions
- No hardcoded secrets or API keys
- Structured logging (not `print()`)
- `httpx` (not `requests`) for HTTP calls in `functions/`
- Firestore reads through `dashboard/utils/firestore_client.py` (not direct queries in pages)
- `require_auth()` called in every dashboard page

## Areas for Contribution

### High-Impact Areas

- **New extractor patterns** -- Support additional evidence types (see [Adding Extractors](adding-extractors.md))
- **New personas** -- Create culturally authentic personas for different scam types (see [Adding Personas](adding-personas.md))
- **Dashboard pages** -- Build out the "Coming Soon" pages (Persona Analytics, Campaigns, Engagement)
- **Test coverage** -- Add parametrized tests for edge cases in extractors

### Good First Issues

- Add test cases for existing extractor patterns (false positives, edge cases)
- Add new suspicious keywords to `functions/extractors/keywords.py`
- Improve persona prompts with more natural dialogue examples
- Fix typos or improve documentation

## Getting Help

- Open a [discussion](https://github.com/your-org/scam-detection/discussions) for questions
- Tag maintainers in issues for guidance
- Review existing PRs and tests for patterns to follow
