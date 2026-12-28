# Calorie Tracker (AI Literacy prototype)

A small Streamlit app for logging meals by **photo** or **text**, looking up
calories/macros in a food database, and tracking a daily total against a goal.
Built for a university AI-literacy course (5–7 test users, laptop only).

**Design rule:** the LLM only extracts *food names + grams*. All calorie and
macro numbers come from a food database (`nutrition/`), never from the model.

---

## Status

| Milestone | What | State |
|---|---|---|
| M0 | Skeleton, config, model check | ✅ done |
| M1 | SQLite + baseline (no-AI) logger | ✅ done |
| M2 | Text logging via LLM | ⬜ next |
| M3 | Photo logging via vision model | ⬜ |
| M4 | Corrections, summary page, goal | ⬜ |
| M5 | Evaluation instrumentation + batch script | ⬜ |
| M6 | Polish, README, seed data | ⬜ |

---

## 1. Setup

```bash
cd calorie-tracker
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create your secrets file:

```bash
cp .env.example .env
```

Then edit `.env`:

```
CHATAI_BASE_URL=https://<your-chatai-host>/v1
CHATAI_API_KEY=sk-...
TEXT_MODEL=<paste id from check_models.py>
VISION_MODEL=<paste id from check_models.py>
DEFAULT_GOAL_KCAL=2000
```

**Where to get the key / base URL:** log in to the ChatAI web interface and look
for *API Keys* / *Developer* / *API Docs* in your profile menu. The base URL
usually ends in `/v1`. If you can't find it, ask your course instructor or the
platform admin — university projects normally get keys that way.

`.env` is git-ignored. Never commit it.

---

## 2. M0 — check the models

```bash
python check_models.py
```

This prints every model **id** available on the platform. The web UI shows
display names ("Gemma 4 31B Instruct"); the API needs ids ("gemma-4-31b-instruct").
Copy the ids into `.env`.

Confirm a model really works:

```bash
python check_models.py --test-text   <text_model_id>
python check_models.py --test-vision <vision_model_id>
```

`--test-vision` sends a small pizza image. If it answers "pizza", that model
accepts images. If you get a 400/404 about content types, try the next candidate.

---

## 3. M1 — run the app

```bash
streamlit run app.py
```

Open http://localhost:8501.

**Test checklist**

1. Sidebar: type a name (e.g. "Alex"), set a goal, click **Save goal**.
2. Sidebar → **Baseline logger**.
3. Pick "Chicken breast, cooked", grams 150 → **Add to meal**.
4. Change the grams in the cart to 200 → the kcal updates (this counts as 1 correction).
5. Add "White rice, cooked" 180 g.
6. **Save meal** → you should see a success line with time and correction count.
7. Go back to **Home** → today's totals and the meal appear; **Delete this meal** works.

Data lives in `data/app.db` (SQLite). Delete that file to start fresh.

---

## 4. Project layout

```
calorie-tracker/
├── app.py                  # home page (summary + delete)
├── config.py               # .env loading, paths, model names
├── check_models.py         # M0: list/test models
├── db.py                   # SQLite: meals, items, goals, events
├── nutrition/
│   ├── lookup.py           # name+grams -> kcal/macros (fallback + OFF)
│   └── fallback_table.csv  # ~90 curated generic foods (USDA values)
├── pages/
│   └── 3_Baseline.py       # M1: no-AI form
├── llm/                    # M2/M3: prompts + parsers (empty for now)
├── eval/                   # M5: batch runner + test inputs
└── data/app.db             # created on first run
```

---

## 5. How calories are looked up

`nutrition.lookup.lookup_item(name, grams)`:

1. **Curated fallback table** (`fallback_table.csv`) — fast, offline, good for
   generic foods ("rice", "egg", "chicken breast").
2. **Open Food Facts** — only if the fallback misses; good for branded/packaged
   products. Needs internet; failures are silent (returns `None`).

Calories are rounded to the nearest 5 kcal, macros to 0.1 g. The `source` field
on each item records where the number came from (`fallback`, `openfoodfacts`,
`manual`).

---

## 6. Evaluation data

Every save writes a row to the `events` table: `event_type`, `input_type`,
`duration_s`, `corrections`, `detail`. The baseline page measures time from
first opening the page to pressing **Save meal**, and counts corrections as
cart edits/removals. M5 will add a dashboard and the batch script.

---

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `Missing credentials` | `.env` not created or not in the project root |
| `Could not list models` | base URL must end in `/v1`; key invalid |
| Vision test returns 400 | model doesn't accept images — try another id |
| `ModuleNotFoundError: config` | run commands from the `calorie-tracker/` folder |
| Port already in use | `streamlit run app.py --server.port 8502` |
