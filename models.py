from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class MuscleGroup(db.Model):
    __tablename__ = "muscle_groups"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)

    exercises = db.relationship("Exercise", back_populates="muscle_group")


class Exercise(db.Model):
    __tablename__ = "exercises"
    __table_args__ = (
        # Report filter "muscle group": find the exercises of one group quickly.
        db.Index("ix_exercises_muscle_group_id", "muscle_group_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    muscle_group_id = db.Column(
        db.Integer, db.ForeignKey("muscle_groups.id"), nullable=False
    )

    muscle_group = db.relationship("MuscleGroup", back_populates="exercises")


class Workout(db.Model):
    """Main table for Requirement 1 (add / edit / delete)."""

    __tablename__ = "workouts"
    __table_args__ = (
        # Report date-range filter (From / To) and the newest-first workouts list.
        db.Index("ix_workouts_workout_date", "workout_date"),
    )
    id = db.Column(db.Integer, primary_key=True)
    workout_date = db.Column(db.Date, nullable=False)
    title = db.Column(db.String(100), nullable=False)
    duration_min = db.Column(db.Integer, nullable=False)
    notes = db.Column(db.String(300))

    # Deleting a workout (or removing a set from the list) deletes the set rows.
    sets = db.relationship(
        "WorkoutSet",
        back_populates="workout",
        cascade="all, delete-orphan",
        order_by="WorkoutSet.id",
    )


class WorkoutSet(db.Model):
    """Supporting table: links a workout to an exercise (many-to-many)."""

    __tablename__ = "workout_sets"
    __table_args__ = (
        # Join workouts -> sets (report, workouts list), plus finding a workout's
        # sets when it is edited or deleted.
        db.Index("ix_workout_sets_workout_id", "workout_id"),
        # Report filter "exercise", and the per-exercise breakdown.
        db.Index("ix_workout_sets_exercise_id", "exercise_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    workout_id = db.Column(
        db.Integer, db.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False
    )
    exercise_id = db.Column(
        db.Integer, db.ForeignKey("exercises.id"), nullable=False
    )
    reps = db.Column(db.Integer, nullable=False)
    weight_lbs = db.Column(db.Float, nullable=False)

    workout = db.relationship("Workout", back_populates="sets")
    exercise = db.relationship("Exercise")
