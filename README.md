# Workout Log — CS348 Project

A Flask + SQLAlchemy + SQLite web app for logging workouts and reporting on them.

## Run it
```bash
cd cs348-stage1
source venv/bin/activate
pip install -r requirements.txt
python seed.py        # optional: adds 4 sample workouts for the demo
python app.py         # http://127.0.0.1:5000 (or set the port, e.g. 5001 if 5000 is taken on macOS)
```
Lookup data (muscle groups, exercises) is created automatically on first start.

## Database design
| Table | Columns | Keys |
|---|---|---|
| `muscle_groups` | id, name (unique) | PK `id` |
| `exercises` | id, name (unique), muscle_group_id | PK `id`; FK `muscle_group_id → muscle_groups.id` |
| `workouts` | id, workout_date, title, duration_min, notes | PK `id` |
| `workout_sets` | id, workout_id, exercise_id, reps, weight_lbs | PK `id`; FK `workout_id → workouts.id` (ON DELETE CASCADE); FK `exercise_id → exercises.id` |

`workout_sets` is the link table that makes workouts ↔ exercises many-to-many.
Foreign keys are enforced (`PRAGMA foreign_keys=ON` in `app.py`).

## Where the requirements live
**Requirement 1 – add / edit / delete a workout** (`workouts` main table, `workout_sets` supporting table)
- `app.py`: `create_workout`, `edit_workout`, `delete_workout`, `parse_workout_form`
- `templates/workout_form.html`, `templates/workouts.html`
- Saving a workout also adds/replaces/removes its `workout_sets` rows. Deleting a workout cascades to its sets.

**Requirement 2 – filterable report**
- `app.py`: `report`
- Filters: date range, muscle group, exercise, minimum weight (all optional, combinable).
- Report shows matching sets, a per-exercise breakdown, and statistics: workouts, sets, total volume,
  average sets per workout, average duration, heaviest set.
- Average duration is computed over *distinct* workouts (a workout with several matching sets would
  otherwise be counted several times by the joins).

**Interface built from the database**
- `exercise_choices()` in `app.py` queries `exercises JOIN muscle_groups`; used for the exercise
  dropdown on both the workout form and the report.
- The report's muscle-group dropdown is a `SELECT` on `muscle_groups`. Nothing is hard-coded.

## Stage 3

### SQL injection protection
- **No SQL is built from strings.** Every query uses SQLAlchemy's ORM / Core expressions
  (`select(...).where(Workout.workout_date >= start)`), which send user values to SQLite as
  *bound parameters*. The database never parses user input as SQL.
- **Inputs are parsed to types first.** In `report()` the date filters, `muscle_group_id`, `exercise_id`
  and `min_weight` go through `_date_or_none`, `_int_or_none`, `_float_or_none`; anything that is not a
  valid date/int/float is ignored. In `parse_workout_form()` dates, durations, reps and weights are
  parsed the same way and the exercise id is checked against the `exercises` table.
- **Text fields** (title, notes) are stored as plain text through bound parameters, and Jinja2
  auto-escapes them on output (also protects against XSS).
- **Proof:** `python stage3_checks.py` sends payloads such as `'; DROP TABLE workouts; --` to every
  report filter and as a workout title; the tables survive and the title is stored as ordinary text.

### Indexes (`models.py`, `__table_args__`)
SQLite indexes primary keys and UNIQUE columns automatically, but **not foreign-key columns**, so these
are added explicitly:

| Index | Queries / pages that benefit |
|---|---|
| `ix_workouts_workout_date` on `workouts(workout_date)` | Report date-range filter (From / To) – turns a full scan into a range search; also the "newest first" ordering |
| `ix_workout_sets_workout_id` on `workout_sets(workout_id)` | Join workouts → sets in the report and workouts list; loading a workout's sets for Edit; `ON DELETE CASCADE` when deleting a workout |
| `ix_workout_sets_exercise_id` on `workout_sets(exercise_id)` | Report "exercise" filter and the per-exercise breakdown; also lets the muscle-group filter reach sets through exercises |
| `ix_exercises_muscle_group_id` on `exercises(muscle_group_id)` | Report "muscle group" filter (find the exercises of one group) and the dropdown ordering by group |

**Evidence:** `python explain_indexes.py` builds a throw-away database with 20,000 workouts / 80,000 sets
and prints `EXPLAIN QUERY PLAN` and timings before and after. Example: the "sets of one workout" lookup
goes from `SCAN workout_sets` (≈2.2 ms) to `SEARCH ... USING INDEX ix_workout_sets_workout_id` (≈0.01 ms),
and the June date-range report from ≈8 ms to ≈1.6 ms. The `exercise_id` index helps least because there are
only 16 exercises (low selectivity); it is kept because the report filters and groups on it and it
grows more useful with more exercises.
No indexes were added for columns that are never filtered or joined on (title, notes, reps, weight).

### Transactions and isolation level
- Creating, editing or deleting a workout touches several rows (`workouts` plus its `workout_sets`).
  They are written in **one transaction**: `save_changes()` in `app.py` does `commit()`, and on any database
  error does `rollback()` and shows an error, so a workout is never left half-saved. Foreign keys are
  enforced, and `ON DELETE CASCADE` removes a workout's sets in the same transaction as the workout.
- **Isolation level: SERIALIZABLE** (`SQLALCHEMY_ENGINE_OPTIONS` in `app.py`). SQLite already gives
  serializable behavior (one writer at a time, readers see a consistent snapshot); we state it explicitly.
  Why: the report reads the same rows several times (detail rows, totals, per-exercise breakdown). At a
  weaker level a concurrent edit could change data between those reads and make the report's numbers
  disagree with each other.
- **WAL mode + `busy_timeout`** are enabled so the report can still be read while someone is saving, and a
  second writer waits up to 5 s instead of failing.
- **Multi-user discussion:** with two users editing the same workout, the later save wins (a "lost update").
  A fuller version would add a `version` column to `workouts` (optimistic locking: `UPDATE ... WHERE id=? AND version=?`),
  or, on PostgreSQL, use `SELECT ... FOR UPDATE` at READ COMMITTED / REPEATABLE READ.
- **Proof:** `python stage3_checks.py` tries to save a workout whose second set breaks a foreign key; the
  commit fails and neither the workout nor its first (valid) set is saved.

### Live deployment (Google App Engine)
https://cs348project-517500.uc.r.appspot.com  (Python 3.12 runtime, gunicorn, single instance, SQLite on the instance disk; demo data is re-seeded on start-up, so data added on the live site resets when the instance restarts.)

### Code
GitHub: https://github.com/pgopalabhatla/cs348-workout-log

## AI Usage
- **Tools:** Claude (Anthropic) via chat and Claude Code.
- **Tasks it assisted with:** proposing the schema, generating the Flask routes, SQLAlchemy models,
  Jinja templates, seed data and tests (Stage 2); suggesting and writing the indexes, transaction /
  rollback handling, the index benchmark script and the injection/rollback checks (Stage 3).
- **How output was verified / modified:** I ran the app and hand-tested the create, edit, delete and report, and compared the numbers in the report to what I had entered to ensure proper add/subtract. I also ran the check scripts myself and examined the EXPLAIN QUERY PLAN output to confirm that the queries do indeed switch over to index searches. I also read the models and routes files so that I can explain and understand them, and reviewed the SQLite docs on indexes and the WAL mode.
