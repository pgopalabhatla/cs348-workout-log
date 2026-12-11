"""Stage 3 checks: SQL-injection safety and transaction rollback.
Run:  python stage3_checks.py     (uses a temporary database, not instance/workout.db)
"""
import os, sys, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "check.db")
from app import app, db, save_changes
from seed import seed_lookups, seed_demo
from models import Workout, WorkoutSet
from sqlalchemy import text, func, select

def ok(cond, msg):
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond: sys.exit(1)

with app.app_context():
    seed_lookups(); seed_demo()
c = app.test_client()

# ---- 1. SQL injection ---------------------------------------------------
payloads = ["'; DROP TABLE workouts; --", "1 OR 1=1", "2026-01-01' OR '1'='1", "1; DELETE FROM workout_sets"]
for p in payloads:
    for field in ["start", "end", "muscle_group_id", "exercise_id", "min_weight"]:
        r = c.get("/report", query_string={field: p})
        ok(r.status_code == 200, f"report ?{field}={p!r} -> 200 (treated as bad value, ignored)")
with app.app_context():
    ok(db.session.scalar(select(func.count()).select_from(Workout)) == 4, "workouts table intact after report attacks")

evil = "x'); DROP TABLE workouts; --"
r = c.post("/workouts/new", data={"title": evil, "workout_date": "2026-12-01", "duration_min": "30",
           "set_exercise": ["1"], "set_reps": ["5"], "set_weight": ["100"]}, follow_redirects=True)
with app.app_context():
    w = db.session.scalar(select(Workout).where(Workout.title == evil))
    ok(w is not None, "malicious title stored as plain text (never executed)")
    ok(db.session.scalar(select(func.count()).select_from(Workout)) == 5, "workouts table still exists")
    print("      stored title =", repr(w.title))

# ---- 2. Transactions: all-or-nothing -------------------------------------
with app.app_context():
    before_w = db.session.scalar(select(func.count()).select_from(Workout))
    before_s = db.session.scalar(select(func.count()).select_from(WorkoutSet))
    # a workout with one good set and one set that violates NOT NULL / FK
    w = Workout(title="Half saved?", workout_date=__import__("datetime").date(2026,12,2), duration_min=20)
    w.sets.append(WorkoutSet(exercise_id=1, reps=5, weight_lbs=100))
    w.sets.append(WorkoutSet(exercise_id=9999, reps=5, weight_lbs=100))   # no such exercise -> FK error
    db.session.add(w)
    saved = save_changes()
    ok(saved is False, "bad set makes the commit fail")
    ok(db.session.scalar(select(func.count()).select_from(Workout)) == before_w, "rollback: no workout row left behind")
    ok(db.session.scalar(select(func.count()).select_from(WorkoutSet)) == before_s, "rollback: the good set was undone too (atomic)")
    iso = db.session.execute(text("PRAGMA journal_mode")).scalar()
    print("      journal_mode =", iso, "| engine isolation_level =", db.engine.dialect.default_isolation_level if False else app.config["SQLALCHEMY_ENGINE_OPTIONS"]["isolation_level"])
print("ALL PASSED")
