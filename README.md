# FitSense

FitSense is a cross-platform desktop wardrobe manager and context-aware outfit
planner built with Python and Flet. Catalog clothing locally, refine item
details, and get outfit suggestions for an occasion and the current weather.

## Screenshots

<table>
  <tr>
    <td align="center">
      <img src="assets/waredrobe.png" alt="FitSense wardrobe view" width="100%">
      <br><strong>Wardrobe</strong>
    </td>
    <td align="center">
      <img src="assets/outfits.png" alt="FitSense outfit planner" width="100%">
      <br><strong>Outfit Planner</strong>
    </td>
  </tr>
</table>

## Features

- **Local wardrobe catalog:** Store clothing photos locally and filter SQLite
  records by category, season, color, and formality.
- **Photo-based item details:** Gemini's multimodal API can suggest an item's
  name, category, color, season, and formality. Pydantic validates the response,
  and every field can be edited before or after saving.
- **Plain-background cleanup:** Uploads with a plain, evenly lit background are
  saved as transparent PNGs. A contrasting background is recommended for pale
  clothing; busy backgrounds are rejected rather than silently kept.
- **Outfit planner:** Get two or three suggestions based on your wardrobe,
  occasion, weather, and temperature.
- **Local Mock Mode:** If `GEMINI_API_KEY` is unset, the app runs without an API
  key. You can try the catalog, metadata form, filters, and deterministic outfit
  suggestions without configuring a cloud service.

## Architecture

The Flet interface in `app/ui.py` calls the `Wardrobe` service in
`app/wardrobe.py`; it does not execute SQL or call Gemini directly. The service
coordinates `app/database.py` for SQLite, `app/ai_service.py` for Gemini and
mock responses, and `app/image_processing.py` for local image cleanup.
`app/schemas.py` contains the validated data models, and `app/config.py` loads
environment settings and project paths.

```text
fitsense/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── schemas.py
│   ├── database.py
│   ├── ai_service.py
│   ├── image_processing.py
│   ├── wardrobe.py
│   └── ui.py
├── assets/
│   ├── outfits.png
│   └── waredrobe.png
├── data/
│   └── images/                 # Created as needed; local data is gitignored
├── tests/
│   ├── test_ui.py
│   └── test_wardrobe.py
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Tech Stack

- Python 3.11+
- Flet desktop UI
- SQLite
- Pydantic
- Google GenAI SDK (`google-genai`)
- Pillow for local image processing
- Pytest

## Quickstart

Clone the repository and create an environment:

```bash
git clone https://github.com/DomiJaskula/fitsense.git
cd fitsense
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The app runs in Local Mock Mode without setup. To enable Gemini, copy the
example environment file and add your API key:

```bash
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. The configured default model is
`gemini-3.5-flash-lite`.

Run the app from the repository root:

```bash
python -m app.ui
```

Run the tests:

```bash
pytest
```
