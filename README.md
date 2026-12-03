# FitSense

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flet](https://img.shields.io/badge/UI-Flet-7C4DFF)](https://flet.dev/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Pydantic](https://img.shields.io/badge/Validation-Pydantic-E92063)](https://docs.pydantic.dev/)
[![Google GenAI](https://img.shields.io/badge/AI-Google%20GenAI-4285F4?logo=google&logoColor=white)](https://ai.google.dev/gemini-api/docs)
[![Tests](https://img.shields.io/badge/Tests-Pytest-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)

FitSense is a local-first desktop app for organizing clothing and planning outfits. Add a clothing photo to receive structured AI tags, browse and filter your wardrobe, and get outfit suggestions tailored to an occasion and the weather.

## Features

- **Multimodal auto-tagging:** Gemini analyzes clothing photos and returns `name`, `category`, `color`, `season`, and `formality`. Pydantic validates structured results before they enter the wardrobe.
- **Context-aware outfit recommendations:** Get two or three distinct outfit ideas based on your clothing inventory, occasion, weather, and temperature.
- **Zero-config Local Mock Mode:** Run and explore the app without an API key. Add `GEMINI_API_KEY` to `.env` to enable Gemini.
- **Local persistence:** Clothing images are copied into `data/images/`; metadata is stored in SQLite.

## Screenshots

Add these screenshots to the `assets/` directory before publishing:

![FitSense wardrobe view](assets/wardrobe.png)

![FitSense outfit recommendations](assets/outfits.png)

## Architecture

The Flet interface in `app/ui.py` talks only to the `Wardrobe` business service. `app/wardrobe.py` coordinates image storage, database operations, and AI requests. `app/database.py` owns SQLite persistence, while `app/ai_service.py` encapsulates Gemini integration and local mock responses. `app/schemas.py` defines the validated Pydantic data models, and `app/config.py` loads environment settings and project paths.

```text
fitsense/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── schemas.py
│   ├── database.py
│   ├── ai_service.py
│   ├── wardrobe.py
│   └── ui.py
├── tests/
│   └── test_wardrobe.py
├── data/
│   └── images/          # Created as needed; local uploads are gitignored
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

### Technology

- Python 3.11+
- Flet desktop UI
- SQLite
- Pydantic
- Google GenAI SDK (`gemini-3.5-flash-lite` by default)
- Pytest

## Quickstart

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install the project dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Optionally configure Gemini. Copy `.env.example` to `.env` and set your API key:

   ```bash
   cp .env.example .env
   ```

   Set `GEMINI_API_KEY` in `.env` to enable Live Gemini AI Mode. Without a key, the app uses Local Mock Mode.

4. Launch the desktop app from the project root:

   ```bash
   python -m app.ui
   ```

5. Run the tests:

   ```bash
   pytest
   ```
