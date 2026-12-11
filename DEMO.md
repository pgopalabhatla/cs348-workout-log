# Stage 2 demo script (aim for ~8–10 min)

**Setup:** `python seed.py` on a fresh DB, then `python app.py`. Open VS Code next to the browser.

## 1. Database design (1–2 min)
- Open `models.py`. Walk the 4 tables: PKs, the two FKs on `workout_sets`, why it is a link table.
- Mention `ON DELETE CASCADE` and the foreign-key PRAGMA in `app.py`.

## 2. Requirement 1 — add / edit / delete (3 min)
- **Add:** Workouts → "New workout". Add a title, date, duration, 3 sets (two exercises).
  Show it in the list. In code: `create_workout` → one `Workout` + several `WorkoutSet` rows.
- **Edit:** change the title and swap one set's exercise. In code: `edit_workout`
  (`w.sets = [...]` with `delete-orphan` removing old rows).
- **Delete:** delete it. In code: `delete_workout` and the cascade in `models.py`.
- (Optional) Show a validation error (blank sets) → `parse_workout_form`.

## 3. Requirement 2 — filtered report (3 min)
- Open Report, run with **no filters**, note the numbers (workouts / volume / avg sets).
- Filter: date range + muscle group + min weight. Show the matching sets and summary.
- **Before/after:** with a filter on, note a stat → go edit a workout (change a weight) → rerun the
  same filter → show the number changed.
- In code: `report` in `app.py` — `conds` list, bound parameters, the stats query, and why average
  duration uses a distinct-workouts subquery.

## 4. UI built from the DB (1 min)
- Show `exercise_choices()` and the muscle-group `SELECT` in `report()`.
- Prove it: add a new exercise row in the DB (`sqlite3 instance/workout.db`) and refresh — it appears
  in the dropdowns with no code change.
- Acknowledge a minor limitation if you like (e.g. no login yet, exercises can't be added from the UI).
