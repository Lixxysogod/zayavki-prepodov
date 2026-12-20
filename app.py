from datetime import date
from pathlib import Path
import sqlite3

from flask import Flask, flash, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).parent
DATABASE = BASE_DIR / "instance" / "requests.db"
app = Flask(__name__)
app.config["SECRET_KEY"] = "training-secret-key"

CATEGORIES = ["Компьютер", "Проектор и звук", "Программное обеспечение", "Мероприятие", "Интернет", "Другое"]
STATUSES = ["Новая", "В работе", "Выполнена", "Отклонена"]
PRIORITIES = ["Низкий", "Обычный", "Высокий"]


def get_db():
    DATABASE.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('teacher', 'admin'))
    );
    CREATE TABLE IF NOT EXISTS requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        teacher_id INTEGER NOT NULL REFERENCES users(id),
        category TEXT NOT NULL,
        description TEXT NOT NULL,
        room TEXT NOT NULL,
        desired_date TEXT,
        priority TEXT NOT NULL DEFAULT 'Обычный',
        status TEXT NOT NULL DEFAULT 'Новая',
        admin_comment TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.executemany("INSERT INTO users(name, role) VALUES (?, ?)", [("Иван Иванов", "teacher"), ("Администратор ИТ", "admin")])
    db.commit()
    db.close()


@app.before_request
def ensure_db():
    init_db()


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    db.close()
    return user


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


@app.route("/")
def index():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    db = get_db()
    if user["role"] == "admin":
        rows = db.execute("SELECT r.*, u.name AS teacher_name FROM requests r JOIN users u ON u.id = r.teacher_id ORDER BY r.id DESC").fetchall()
    else:
        rows = db.execute("SELECT r.*, u.name AS teacher_name FROM requests r JOIN users u ON u.id = r.teacher_id WHERE teacher_id = ? ORDER BY r.id DESC", (user["id"],)).fetchall()
    db.close()
    return render_template("index.html", requests=rows, categories=CATEGORIES, statuses=STATUSES, priorities=PRIORITIES)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        db.close()
        if user:
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
        flash("Выберите пользователя", "error")
    db = get_db()
    users = db.execute("SELECT * FROM users ORDER BY role, name").fetchall()
    db.close()
    return render_template("login.html", users=users)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.post("/requests")
def create_request():
    user = current_user()
    if not user or user["role"] != "teacher":
        flash("Создавать заявки может только преподаватель", "error")
        return redirect(url_for("index"))
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    room = request.form.get("room", "").strip()
    if category not in CATEGORIES or not description or not room:
        flash("Заполните категорию, описание и кабинет", "error")
        return redirect(url_for("index"))
    priority = request.form.get("priority", "Обычный")
    if priority not in PRIORITIES:
        priority = "Обычный"
    db = get_db()
    db.execute("INSERT INTO requests(teacher_id, category, description, room, desired_date, priority) VALUES (?, ?, ?, ?, ?, ?)", (user["id"], category, description, room, request.form.get("desired_date") or None, priority))
    db.commit()
    db.close()
    flash("Заявка создана", "success")
    return redirect(url_for("index"))


@app.post("/requests/<int:request_id>/update")
def update_request(request_id):
    user = current_user()
    if not user or user["role"] != "admin":
        flash("Недостаточно прав", "error")
        return redirect(url_for("index"))
    status = request.form.get("status")
    if status not in STATUSES:
        flash("Некорректный статус", "error")
        return redirect(url_for("index"))
    db = get_db()
    db.execute("UPDATE requests SET status = ?, admin_comment = ? WHERE id = ?", (status, request.form.get("admin_comment", "").strip(), request_id))
    db.commit()
    db.close()
    flash("Заявка обновлена", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
