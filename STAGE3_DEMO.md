# Stage 3 demo script (target ~8 minutes, limit 10)

**Open in VS Code before recording:** `models.py`, `app.py`, `explain_indexes.py`, `stage3_checks.py`, `README.md`.
Terminal open in the project folder with the venv active. Browser on the running app.

## 0. Intro (0:00–0:30)
"This is Stage 3 of my CS348 workout log: Flask, SQLAlchemy and SQLite. I'll cover SQL injection protection, indexes, transactions and isolation level, and then how I used AI."

## 1. SQL injection (0:30–2:45)  — app.py
1. Scroll to `report()`. "Every filter is built with SQLAlchemy expressions like `Workout.workout_date >= start`. SQLAlchemy sends the value to SQLite as a bound parameter, so user input is never parsed as SQL. I never build a query with string concatenation or f-strings."
2. Point at `_date_or_none`, `_int_or_none`, `_float_or_none`. "Before a value reaches a query it is parsed to a date, int or float. Bad input is ignored."
3. Point at `parse_workout_form`. "Same for the form: types are checked and the exercise id is looked up in the table."
4. In the browser, open `/report?start='; DROP TABLE workouts; --`. "Page still loads, data intact."
5. In the terminal run `python stage3_checks.py`. "This sends injection payloads to every filter and as a workout title. Everything passes, and the title is stored as plain text."

## 2. Indexes (2:45–5:15)  — models.py, explain_indexes.py
1. Show `__table_args__` in `models.py`. For each index say the query it helps:
   - `workouts(workout_date)`: the report's From/To filter.
   - `workout_sets(workout_id)`: joining workouts to sets in the report and list, loading sets on edit, cascade delete.
   - `workout_sets(exercise_id)`: the report's exercise filter and per-exercise breakdown.
   - `exercises(muscle_group_id)`: the report's muscle-group filter and the dropdown.
   "SQLite indexes primary keys and unique columns automatically, but not foreign keys, which is why I add these."
2. Run `python explain_indexes.py`. "This builds a temporary database with 20,000 workouts and prints the query plan before and after." Point at `SCAN workout_sets` becoming `SEARCH ... USING INDEX`, and the timings.
3. Be honest: "The exercise_id index helps least, because there are only 16 exercises, so each value matches many rows. I kept it because the report filters and groups on it and it matters more with more exercises. I did not index title, notes, reps or weight because nothing filters on them."

## 3. Transactions and isolation (5:15–7:30)  — app.py
1. Show `save_changes()`. "Saving a workout writes the workout and several set rows. They go in one transaction. If anything fails I roll back, so you never get a half-saved workout."
2. Show `ON DELETE CASCADE` plus `PRAGMA foreign_keys=ON`. "Deleting a workout removes its sets in the same transaction."
3. Show `SQLALCHEMY_ENGINE_OPTIONS` isolation level SERIALIZABLE. "SQLite is effectively serializable, with one writer at a time. I set it explicitly. The report reads the same rows several times for the details, totals and per-exercise breakdown, and I want those to agree with each other."
4. Show WAL and `busy_timeout`. "WAL lets the report keep reading while someone saves. A second writer waits 5 seconds instead of failing."
5. Point at the rollback check in the `stage3_checks.py` output: "A workout with one valid set and one set that breaks a foreign key fails, and neither is saved."
6. Multi-user: "If two people edit the same workout, the last save wins, a lost update. I would add a version column for optimistic locking, or use SELECT FOR UPDATE on PostgreSQL."

## 4. Changes since Stage 2 (7:30–7:50)
"Since Stage 2 I added the indexes, explicit commit and rollback handling, WAL and the isolation setting. The schema and UI are unchanged."

## 5. AI usage (7:50–9:00)  — README, "AI Usage" section
Say what is true for you. Suggested truthful version (edit to match what you did):
"I used Claude. It helped design the schema, wrote most of the Flask routes, models, templates and tests in Stage 2, and in Stage 3 it suggested and wrote the indexes, the rollback handling and the check scripts. I chose the app idea, ran the app, and [say what you personally checked: ran the EXPLAIN output, read each file, checked the report numbers by hand, read SQLite and SQLAlchemy docs]. I can explain every part of this code, which is why I walked through it."
Do not claim you designed or wrote things you did not. Only say what you actually did.

## 6. Close (9:00–9:15)
"The code is on GitHub at the link in my submission."
