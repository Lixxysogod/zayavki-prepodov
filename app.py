from pathlib import Path
import sqlite3

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).parent
DATABASE = BASE_DIR / "instance" / "requests.db"
app = Flask(__name__)
app.config["SECRET_KEY"] = __import__("os").environ.get("SECRET_KEY", "training-secret-key")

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
        role TEXT NOT NULL CHECK(role IN ('teacher', 'admin')),
        username TEXT,
        password_hash TEXT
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
    columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    if "username" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN username TEXT")
    if "password_hash" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.executemany("INSERT INTO users(name, role, username, password_hash) VALUES (?, ?, ?, ?)", [
            ("Иван Иванов", "teacher", "paklin_306", generate_password_hash("asdqwezxc123")),
            ("Администратор ИТ", "admin", "Admin", generate_password_hash("Admin123")),
        ])
    else:
        db.execute("UPDATE users SET username = ?, password_hash = ? WHERE id = 1 AND role = 'teacher' AND (username IS NULL OR username = '')", ("paklin_306", generate_password_hash("asdqwezxc123")))
        db.execute("UPDATE users SET username = ?, password_hash = ? WHERE id = 2 AND role = 'admin' AND (username IS NULL OR username = '')", ("Admin", generate_password_hash("Admin123")))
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
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        db.close()
        if user and user["password_hash"] and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
        flash("Неверный логин или пароль", "error")
    return render_template("login.html")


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
    db.execute("INSERT INTO requests(teacher_id, category, description, room, priority) VALUES (?, ?, ?, ?, ?)", (user["id"], category, description, room, priority))
    db.commit()
    db.close()
    flash("Заявка создана", "success")
    return redirect(url_for("index"))


@app.get("/admin")
def admin_panel():
    user = current_user()
    if not user or user["role"] != "admin":
        flash("Раздел доступен только администраторам", "error")
        return redirect(url_for("index"))
    db = get_db()
    users = db.execute("SELECT id, name, username, role FROM users ORDER BY role, name").fetchall()
    db.close()
    return render_template("admin.html", users=users)


@app.post("/users/<int:user_id>/update")
def update_user(user_id):
    admin = current_user()
    if not admin or admin["role"] != "admin":
        flash("Раздел доступен только администраторам", "error")
        return redirect(url_for("index"))
    name = request.form.get("name", "").strip()
    username = request.form.get("username", "").strip()
    role = request.form.get("role", "teacher")
    new_password = request.form.get("password", "")
    if not name or not username or role not in {"teacher", "admin"}:
        flash("Имя, логин и роль обязательны", "error")
        return redirect(url_for("admin_panel"))
    db = get_db()
    duplicate = db.execute("SELECT id FROM users WHERE username = ? AND id != ?", (username, user_id)).fetchone()
    if duplicate:
        db.close()
        flash("Такой логин уже используется", "error")
        return redirect(url_for("admin_panel"))
    if new_password:
        if len(new_password) < 6:
            db.close()
            flash("Новый пароль должен содержать минимум 6 символов", "error")
            return redirect(url_for("admin_panel"))
        db.execute("UPDATE users SET name = ?, username = ?, role = ?, password_hash = ? WHERE id = ?", (name, username, role, generate_password_hash(new_password), user_id))
    else:
        db.execute("UPDATE users SET name = ?, username = ?, role = ? WHERE id = ?", (name, username, role, user_id))
    db.commit()
    db.close()
    flash("Данные пользователя обновлены", "success")
    return redirect(url_for("admin_panel"))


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


@app.post("/users")
def create_user():
    user = current_user()
    if not user or user["role"] != "admin":
        flash("Создавать пользователей может только администратор", "error")
        return redirect(url_for("index"))
    name = request.form.get("name", "").strip()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "teacher")
    if not name or not username or len(password) < 6 or role not in {"teacher", "admin"}:
        flash("Заполните имя, логин и пароль не короче 6 символов", "error")
        return redirect(url_for("index"))
    db = get_db()
    try:
        db.execute("INSERT INTO users(name, role, username, password_hash) VALUES (?, ?, ?, ?)", (name, role, username, generate_password_hash(password)))
        db.commit()
        flash("Пользователь создан", "success")
    except sqlite3.IntegrityError:
        flash("Такой логин уже используется", "error")
    finally:
        db.close()
    return redirect(url_for("admin_panel"))


if __name__ == "__main__":
    app.run(debug=True)
