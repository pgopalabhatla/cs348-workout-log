"""Stage 3 - proof that the indexes help.

Builds a throw-away copy of the schema with ~20,000 workouts, then prints
EXPLAIN QUERY PLAN and timing for the app's real queries WITHOUT and WITH the
indexes defined in models.py.  Run:  python explain_indexes.py
(It never touches instance/workout.db.)
"""
import os, random, sqlite3, tempfile, time
from datetime import date, timedelta

os.environ["DATABASE_URL"] = "sqlite://"          # in-memory, so app import is harmless
import app as appmod                              # noqa: E402
from models import db                             # noqa: E402

INDEX_NAMES = [
    "ix_workouts_workout_date", "ix_workout_sets_workout_id",
    "ix_workout_sets_exercise_id", "ix_exercises_muscle_group_id",
]

QUERIES = {
    "Report: date range  (Workouts.workout_date)":
        ("SELECT w.id, w.workout_date, e.name, s.reps, s.weight_lbs "
         "FROM workouts w JOIN workout_sets s ON s.workout_id = w.id "
         "JOIN exercises e ON s.exercise_id = e.id "
         "WHERE w.workout_date >= '2026-06-01' AND w.workout_date <= '2026-06-30' "
         "ORDER BY w.workout_date DESC", ()),
    "Report: one exercise  (workout_sets.exercise_id)":
        ("SELECT w.workout_date, s.reps, s.weight_lbs "
         "FROM workout_sets s JOIN workouts w ON s.workout_id = w.id "
         "WHERE s.exercise_id = 3", ()),
    "Report: one muscle group  (exercises.muscle_group_id)":
        ("SELECT e.name, COUNT(*) FROM workout_sets s "
         "JOIN exercises e ON s.exercise_id = e.id "
         "WHERE e.muscle_group_id = 2 GROUP BY e.name", ()),
    "Edit / delete / list: sets of ONE workout  (workout_sets.workout_id)":
        ("SELECT * FROM workout_sets WHERE workout_id = 12345", ()),
}


def build(path):
    from sqlalchemy import create_engine
    eng = create_engine(f"sqlite:///{path}")
    db.metadata.create_all(eng)
    eng.dispose()
    con = sqlite3.connect(path)
    con.executemany("INSERT INTO muscle_groups(id,name) VALUES(?,?)",
                    [(i, f"MG{i}") for i in range(1, 7)])
    con.executemany("INSERT INTO exercises(id,name,muscle_group_id) VALUES(?,?,?)",
                    [(i, f"Ex{i}", (i % 6) + 1) for i in range(1, 17)])
    random.seed(1)
    d0 = date(2024, 1, 1)
    wk, st = [], []
    for w in range(1, 20001):
        wk.append((w, f"W{w}", (d0 + timedelta(days=w % 900)).isoformat(), 45, ""))
        for _ in range(4):
            st.append((w, random.randint(1, 16), random.randint(5, 12),
                       random.choice([45, 95, 135, 185, 225])))
    con.executemany("INSERT INTO workouts(id,title,workout_date,duration_min,notes) VALUES(?,?,?,?,?)", wk)
    con.executemany("INSERT INTO workout_sets(workout_id,exercise_id,reps,weight_lbs) VALUES(?,?,?,?)", st)
    con.commit()
    return con


def show(con, label):
    print(f"\n==================== {label} ====================")
    for name, (sql, params) in QUERIES.items():
        plan = [r[3] for r in con.execute("EXPLAIN QUERY PLAN " + sql, params)]
        t = time.perf_counter()
        for _ in range(20):
            con.execute(sql, params).fetchall()
        ms = (time.perf_counter() - t) / 20 * 1000
        print(f"\n{name}\n   time: {ms:8.2f} ms")
        for p in plan:
            print("   plan:", p)


if __name__ == "__main__":
    tmp = os.path.join(tempfile.mkdtemp(), "bench.db")
    con = build(tmp)
    # build() created the indexes from models.py; drop them for the "before" run.
    present = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'ix_%'")]
    print("Indexes defined in models.py:", sorted(present))
    for n in present:
        con.execute(f"DROP INDEX {n}")
    con.commit()
    show(con, "BEFORE (no indexes)")
    for n in present:
        pass
    # recreate
    from sqlalchemy import create_engine
    eng = create_engine(f"sqlite:///{tmp}")
    for t in db.metadata.sorted_tables:
        for ix in t.indexes:
            ix.create(bind=eng, checkfirst=True)
    eng.dispose()
    con.close(); con = sqlite3.connect(tmp)
    show(con, "AFTER (with indexes)")
