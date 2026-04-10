# Incident Fusion MVP

## Run locally

1. Install dependencies:
   `pip install -r requirements.txt`
2. Start API:
   `uvicorn app.main:app --reload`
3. Run tests:
   `pytest`

## Implemented endpoints

- `POST /api/reports/text`
- `POST /api/reports/image`
- `POST /api/reports/voice`
- `GET /api/incidents`
- `GET /api/reports/{id}`
- `GET /health`

## Multimodal limitation

Image classification depends on CLIP predictions. Incorrect visual classification may prevent multimodal fusion despite correct spatial and temporal alignment.
