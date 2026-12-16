# PulseTrack — Fitness Tracker App

A clean, full-stack Fitness Tracker application built with Python, SQLite (`sqlite3`), and a responsive HTML/CSS/JS dashboard.

## Features

- **Track Daily Fitness Activities**: Log daily steps, workouts, duration, and calories burned.
- **Manual Entry & Calorie Estimator**: Add workouts or steps manually, with one-click calorie estimation and optional notes.
- **Daily & Weekly Dashboard**: View daily progress bars against customizable goals, rolling 7-day interactive SVG charts (Steps / Calories / Minutes), and workout breakdowns by exercise type.
- **Activity History**: Search, filter by category or date, edit, or delete any record.
- **SQLite Persistence**: All activities and goals are stored locally in `fitness.db`.

## Run the App

```powershell
python app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## Run Tests

```powershell
python -m unittest discover -s tests -v
```
