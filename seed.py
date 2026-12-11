"""Seed data. Lookup data loads automatically on first run;
run `python seed.py` to also add sample workouts for the demo."""
from datetime import date

from models import db, MuscleGroup, Exercise, Workout, WorkoutSet

LOOKUPS = {
    "Chest": ["Bench Press", "Incline Dumbbell Press", "Cable Fly"],
    "Back": ["Deadlift", "Barbell Row", "Lat Pulldown", "Pull-Up"],
    "Legs": ["Back Squat", "Romanian Deadlift", "Leg Press"],
    "Shoulders": ["Overhead Press", "Lateral Raise"],
    "Arms": ["Barbell Curl", "Triceps Pushdown"],
    "Core": ["Plank Weighted", "Cable Crunch"],
}


def seed_lookups():
    if MuscleGroup.query.first():
        return
    for group, names in LOOKUPS.items():
        mg = MuscleGroup(name=group)
        db.session.add(mg)
        db.session.flush()
        for n in names:
            db.session.add(Exercise(name=n, muscle_group_id=mg.id))
    db.session.commit()


def seed_demo():
    if Workout.query.first():
        return
    ex = {e.name: e.id for e in Exercise.query.all()}

    def add(d, title, dur, notes, sets):
        w = Workout(workout_date=d, title=title, duration_min=dur, notes=notes)
        for name, reps, wt in sets:
            w.sets.append(WorkoutSet(exercise_id=ex[name], reps=reps, weight_lbs=wt))
        db.session.add(w)

    add(date(2026, 11, 2), "Push Day", 70, "Felt strong",
        [("Bench Press", 8, 185), ("Bench Press", 8, 185), ("Bench Press", 6, 195),
         ("Overhead Press", 8, 115), ("Overhead Press", 8, 115),
         ("Triceps Pushdown", 12, 60)])
    add(date(2026, 11, 4), "Pull Day", 65, "",
        [("Deadlift", 5, 275), ("Deadlift", 5, 275), ("Barbell Row", 8, 155),
         ("Lat Pulldown", 10, 130), ("Barbell Curl", 10, 70)])
    add(date(2026, 11, 6), "Leg Day", 80, "Squats were heavy",
        [("Back Squat", 5, 225), ("Back Squat", 5, 225), ("Back Squat", 5, 235),
         ("Romanian Deadlift", 8, 185), ("Leg Press", 12, 360)])
    add(date(2026, 11, 9), "Push Day", 75, "",
        [("Bench Press", 8, 190), ("Bench Press", 7, 190),
         ("Incline Dumbbell Press", 10, 70), ("Lateral Raise", 15, 20)])
    db.session.commit()


if __name__ == "__main__":
    from app import app

    with app.app_context():
        seed_lookups()
        seed_demo()
        print("Seeded.")
