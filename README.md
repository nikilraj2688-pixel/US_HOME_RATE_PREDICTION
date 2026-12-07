# US Property Intelligence

Jurisdiction-aware US residential property valuation and market-intelligence web application covering all 50 states + DC with tiered, honest data coverage.

## Quickstart (Single Server on Port 8000)

```bash
cd us-property-intelligence
python -m venv .venv
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

- **Web App:** http://localhost:8000
- **API Docs (Swagger / OpenAPI):** http://localhost:8000/docs
- **Development Mode (hot reload):** `python run.py --dev`
- **Force Frontend Rebuild:** `python run.py --rebuild`

## Docker (Single Container)

```bash
cd us-property-intelligence
docker compose up --build
```

## Run Tests

```bash
pytest tests/test_core.py -v
```
