# Contributing to ScamShield AI

Thanks for your interest in contributing! This guide covers the essentials. For detailed docs, see the [full contributing guide](docs/contributing/contributing.md).

## Quick Setup

```bash
git clone https://github.com/kn00m1/scamshield-ai.git
cd scamshield-ai

# Set up Python environment
cd functions && python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
pip install pytest ruff
cd ..

# Run tests
PYTHONPATH=functions pytest tests/ -v

# Lint
ruff check functions/ dashboard/ tests/
```

## Development Workflow

1. Fork the repo and create a feature branch from `main`
2. Make your changes
3. Write tests (mirror the source structure in `tests/`)
4. Run tests: `PYTHONPATH=functions pytest tests/ -v`
5. Run linter: `ruff check functions/ dashboard/ tests/`
6. Commit with a descriptive message
7. Open a PR against `main`

## Key Conventions

- **Python 3.11** with type hints on all public functions
- **Google-style docstrings** on public functions
- **Pydantic models**: `camelCase` for API-facing, `snake_case` for internal
- **httpx** for HTTP calls (not requests)
- **Structured logging**: `logging.getLogger(__name__)`, never `print()`
- **100 char** max line length (enforced by ruff)

## Good First Contributions

- **[Add a persona](docs/contributing/adding-personas.md)** — Create a new culturally-authentic character
- **[Add an extractor](docs/contributing/adding-extractors.md)** — Add regex patterns for new evidence types
- **Improve tests** — Add edge cases to existing parametrized tests
- **Regional languages** — Improve Hindi/Tamil/Telugu support

## Code of Conduct

Be respectful, constructive, and inclusive. We're building technology to fight scams — let's keep the community positive.
