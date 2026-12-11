import os
from datetime import date, datetime

from flask import Flask, flash, redirect, render_template, request, url_for
from sqlalchemy import distinct, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from models import db, Exercise, MuscleGroup, Workout, WorkoutSet
from seed import seed_lookups

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///workout.db"
)
app.config["SECRET_KEY"] = "dev-only-change-me"
# Isolation level: SQLite's strongest level. Transactions behave as if they ran
# one at a time (no dirty reads, no non-repeatable reads).
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"isolation_level": "SERIALIZABLE"}
db.init_app(app)


@event.listens_for(Engine, "connect")
def enable_sqlite_fks(dbapi_conn, _record):
    # SQLite ignores foreign keys unless this is turned on per connection.
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    # WAL mode: readers (the report) are not blocked while a writer is saving.
    cur.execute("PRAGMA journal_mode=WAL")
    # If another writer holds the lock, wait up to 5 s instead of failing at once.
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


with app.app_context():
    db.create_all()
    # create_all skips tables that already exist, so create any missing indexes
    # explicitly (safe to run every start-up: checkfirst=True).
    for table in db.metadata.sorted_tables:
        for index in table.indexes:
            index.create(bind=db.engine, checkfirst=True)
    seed_lookups()
    if os.environ.get("SEED_DEMO") == "1":   # used on the cloud deployment
        from seed import seed_demo
        seed_demo()


# ---------------------------------------------------------------- helpers
@app.context_processor
def template_helpers():
    def zip_sets(form):
        """Re-pair the submitted set fields so a failed form keeps its rows."""
        return list(zip(
            form.getlist("set_exercise"),
            form.getlist("set_reps"),
            form.getlist("set_weight"),
        ))
    return {"zip_sets": zip_sets}


def save_changes():
    """Commit the current transaction. If the database refuses any part of it,
    roll the whole transaction back so no half-saved workout is left behind."""
    try:
        db.session.commit()
        return True
    except SQLAlchemyError:
        db.session.rollback()
        return False


def exercise_choices():
    """Exercises for dropdowns, built from the database (not hard-coded)."""
    return (
        db.session.execute(
            select(Exercise, MuscleGroup.name)
            .join(MuscleGroup, Exercise.muscle_group_id == MuscleGroup.id)
            .order_by(MuscleGroup.name, Exercise.name)
        )
        .all()
    )


def parse_workout_form(form):
    """Validate the workout form. Returns (data, error)."""
    try:
        wdate = datetime.strptime(form.get("workout_date", ""), "%Y-%m-%d").date()
    except ValueError:
        return None, "Please enter a valid date."
    title = form.get("title", "").strip()
    if not title:
        return None, "Title is required."
    try:
        duration = int(form.get("duration_min", ""))
        if duration <= 0:
            raise ValueError
    except ValueError:
        return None, "Duration must be a positive whole number of minutes."

    sets = []
    ex_ids = form.getlist("set_exercise")
    reps_l = form.getlist("set_reps")
    wts = form.getlist("set_weight")
    for ex_id, reps, wt in zip(ex_ids, reps_l, wts):
        if not (ex_id or reps or wt):
            continue  # completely blank row
        try:
            ex_id, reps, wt = int(ex_id), int(reps), float(wt)
            if reps <= 0 or wt < 0:
                raise ValueError
        except ValueError:
            return None, "Each set needs an exercise, positive reps, and a weight."
        if db.session.get(Exercise, ex_id) is None:
            return None, "Unknown exercise selected."
        sets.append((ex_id, reps, wt))
    if not sets:
        return None, "Add at least one set."
    return {
        "workout_date": wdate,
        "title": title,
        "duration_min": duration,
        "notes": form.get("notes", "").strip() or None,
        "sets": sets,
    }, None


# ------------------------------------------- Requirement 1: workouts CRUD
@app.route("/")
def index():
    return redirect(url_for("workouts"))


@app.route("/workouts")
def workouts():
    rows = (
        db.session.execute(
            select(
                Workout,
                func.count(WorkoutSet.id).label("n_sets"),
            )
            .outerjoin(WorkoutSet, WorkoutSet.workout_id == Workout.id)
            .group_by(Workout.id)
            .order_by(Workout.workout_date.desc(), Workout.id.desc())
        )
        .all()
    )
    return render_template("workouts.html", rows=rows)


@app.route("/workouts/new", methods=["GET", "POST"])
def create_workout():
    if request.method == "POST":
        data, err = parse_workout_form(request.form)
        if err:
            flash(err, "error")
            return render_template(
                "workout_form.html", workout=None, form=request.form,
                choices=exercise_choices(), today=date.today().isoformat(),
            ), 400
        w = Workout(
            workout_date=data["workout_date"], title=data["title"],
            duration_min=data["duration_min"], notes=data["notes"],
        )
        for ex_id, reps, wt in data["sets"]:
            w.sets.append(WorkoutSet(exercise_id=ex_id, reps=reps, weight_lbs=wt))
        db.session.add(w)
        if not save_changes():
            flash("Could not save the workout. Nothing was changed.", "error")
            return render_template(
                "workout_form.html", workout=None, form=request.form,
                choices=exercise_choices(), today=date.today().isoformat(),
            ), 500
        flash(f"Workout '{data['title']}' added.", "ok")
        return redirect(url_for("workouts"))
    return render_template(
        "workout_form.html", workout=None, form=None,
        choices=exercise_choices(), today=date.today().isoformat(),
    )


@app.route("/workouts/<int:workout_id>/edit", methods=["GET", "POST"])
def edit_workout(workout_id):
    w = db.get_or_404(Workout, workout_id)
    if request.method == "POST":
        data, err = parse_workout_form(request.form)
        if err:
            flash(err, "error")
            return render_template(
                "workout_form.html", workout=w, form=request.form,
                choices=exercise_choices(), today=date.today().isoformat(),
            ), 400
        w.workout_date = data["workout_date"]
        w.title = data["title"]
        w.duration_min = data["duration_min"]
        w.notes = data["notes"]
        # Replace the set list; delete-orphan removes the old rows.
        w.sets = [
            WorkoutSet(exercise_id=e, reps=r, weight_lbs=wt)
            for e, r, wt in data["sets"]
        ]
        if not save_changes():
            flash("Could not save your changes. Nothing was changed.", "error")
            return render_template(
                "workout_form.html", workout=db.session.get(Workout, workout_id),
                form=request.form, choices=exercise_choices(),
                today=date.today().isoformat(),
            ), 500
        flash(f"Workout '{data['title']}' updated.", "ok")
        return redirect(url_for("workouts"))
    return render_template(
        "workout_form.html", workout=w, form=None,
        choices=exercise_choices(), today=date.today().isoformat(),
    )


@app.route("/workouts/<int:workout_id>/delete", methods=["POST"])
def delete_workout(workout_id):
    w = db.get_or_404(Workout, workout_id)
    title = w.title
    db.session.delete(w)
    if save_changes():
        flash(f"Workout '{title}' deleted.", "ok")
    else:
        flash("Could not delete the workout. Nothing was changed.", "error")
    return redirect(url_for("workouts"))


# ------------------------------------------------ Requirement 2: report
def _int_or_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _float_or_none(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _date_or_none(v):
    try:
        return datetime.strptime(v, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


@app.route("/report")
def report():
    start = _date_or_none(request.args.get("start"))
    end = _date_or_none(request.args.get("end"))
    mg_id = _int_or_none(request.args.get("muscle_group_id"))
    ex_id = _int_or_none(request.args.get("exercise_id"))
    min_wt = _float_or_none(request.args.get("min_weight"))

    # Every filter is applied through bound parameters (no string building).
    conds = []
    if start:
        conds.append(Workout.workout_date >= start)
    if end:
        conds.append(Workout.workout_date <= end)
    if mg_id:
        conds.append(Exercise.muscle_group_id == mg_id)
    if ex_id:
        conds.append(WorkoutSet.exercise_id == ex_id)
    if min_wt is not None:
        conds.append(WorkoutSet.weight_lbs >= min_wt)

    base_from = (
        select(
            Workout.id.label("workout_id"),
            Workout.workout_date,
            Workout.title,
            Exercise.name.label("exercise"),
            MuscleGroup.name.label("muscle_group"),
            WorkoutSet.reps,
            WorkoutSet.weight_lbs,
        )
        .join(WorkoutSet, WorkoutSet.workout_id == Workout.id)
        .join(Exercise, WorkoutSet.exercise_id == Exercise.id)
        .join(MuscleGroup, Exercise.muscle_group_id == MuscleGroup.id)
        .where(*conds)
    )

    detail = db.session.execute(
        base_from.order_by(Workout.workout_date.desc(), Workout.id, WorkoutSet.id)
    ).all()

    # Summary statistics over the same filtered rows.
    filtered = base_from.subquery()
    totals = db.session.execute(
        select(
            func.count().label("n_sets"),
            func.count(distinct(filtered.c.workout_id)).label("n_workouts"),
            func.coalesce(
                func.sum(filtered.c.reps * filtered.c.weight_lbs), 0
            ).label("volume"),
            func.max(filtered.c.weight_lbs).label("max_weight"),
        )
    ).one()

    # Average duration must be taken over *distinct* workouts: a workout with
    # 5 matching sets appears 5 times in the joined rows (fan-out).
    avg_duration = db.session.execute(
        select(func.avg(Workout.duration_min)).where(
            Workout.id.in_(select(filtered.c.workout_id))
        )
    ).scalar()

    by_exercise = db.session.execute(
        select(
            filtered.c.exercise,
            filtered.c.muscle_group,
            func.count().label("n_sets"),
            func.sum(filtered.c.reps * filtered.c.weight_lbs).label("volume"),
            func.max(filtered.c.weight_lbs).label("max_weight"),
        )
        .group_by(filtered.c.exercise, filtered.c.muscle_group)
        .order_by(func.sum(filtered.c.reps * filtered.c.weight_lbs).desc())
    ).all()

    stats = {
        "n_workouts": totals.n_workouts,
        "n_sets": totals.n_sets,
        "volume": totals.volume,
        "max_weight": totals.max_weight,
        "avg_sets": (totals.n_sets / totals.n_workouts) if totals.n_workouts else None,
        "avg_duration": avg_duration,
    }

    # Dropdown contents come from the database.
    muscle_groups = db.session.scalars(select(MuscleGroup).order_by(MuscleGroup.name)).all()
    return render_template(
        "report.html",
        detail=detail,
        stats=stats,
        by_exercise=by_exercise,
        muscle_groups=muscle_groups,
        choices=exercise_choices(),
        f={
            "start": request.args.get("start", ""),
            "end": request.args.get("end", ""),
            "muscle_group_id": mg_id,
            "exercise_id": ex_id,
            "min_weight": request.args.get("min_weight", ""),
        },
    )


if __name__ == "__main__":
    app.run(debug=True)
