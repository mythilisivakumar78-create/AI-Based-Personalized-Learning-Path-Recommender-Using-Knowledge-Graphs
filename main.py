import sqlite3
import json
import csv
import io

from typing import Dict, List, Set

from flask import (
    Flask,
    request,
    redirect,
    url_for,
    session,
    render_template_string,
    Response
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

app = Flask(__name__)
app.secret_key = "kg_learning_portal_secret_key"

DATABASE = "kg_recommender.db"
CONCEPTS = {
    "python_basics": {
        "title": "Python & Data Basics",
        "course": "Python Programming",
        "hours": 4,
        "format": "Video",
        "prereqs": []
    },

    "probability": {
        "title": "Probability & Statistics",
        "course": "Mathematics",
        "hours": 3,
        "format": "Reading",
        "prereqs": []
    },

    "pandas": {
        "title": "Pandas & Data Wrangling",
        "course": "Data Science",
        "hours": 4,
        "format": "Video",
        "prereqs": ["python_basics"]
    },

    "machine_learning": {
        "title": "Machine Learning Core",
        "course": "Artificial Intelligence",
        "hours": 5,
        "format": "Interactive",
        "prereqs": ["python_basics", "probability", "pandas"]
    },

    "knowledge_graphs": {
        "title": "Knowledge Graphs & AI",
        "course": "Artificial Intelligence",
        "hours": 4,
        "format": "Reading",
        "prereqs": ["machine_learning"]
    }
}

DEFAULT_MASTERY = {
    "python_basics": 20,
    "probability": 10,
    "pandas": 0,
    "machine_learning": 0,
    "knowledge_graphs": 0
}
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'Student',
            target TEXT DEFAULT 'knowledge_graphs',
            pref_format TEXT DEFAULT 'Video',
            weekly_hours REAL DEFAULT 10
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS user_mastery (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            concept_id TEXT NOT NULL,
            mastery INTEGER DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id),
            UNIQUE(user_id, concept_id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS feedback_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            concept_id TEXT NOT NULL,
            quiz_score INTEGER,
            difficulty_fb TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.commit()
    db.close()
def seed_demo_users():
    db = get_db()

    demo_users = [
        ("Karthik", "karthik@edu.in", "Student"),
        ("Divya", "divya@edu.in", "Student"),
        ("Meena", "meena@edu.in", "Instructor"),
        ("Admin", "admin@edu.in", "Admin")
    ]

    for name, email, role in demo_users:

        existing_user = db.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing_user is None:

            db.execute(
                """
                INSERT INTO users
                (name, email, password_hash, role)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    email,
                    generate_password_hash("1234"),
                    role
                )
            )

    db.commit()
    db.close()


def ensure_user_mastery(user_id):

    db = get_db()

    for cid in CONCEPTS:

        db.execute(
            """
            INSERT OR IGNORE INTO user_mastery
            (user_id, concept_id, mastery)
            VALUES (?, ?, ?)
            """,
            (
                user_id,
                cid,
                DEFAULT_MASTERY.get(cid, 0)
            )
        )

    db.commit()

    rows = db.execute(
        """
        SELECT concept_id, mastery
        FROM user_mastery
        WHERE user_id = ?
        """,
        (user_id,)
    ).fetchall()

    db.close()

    return {
        row["concept_id"]: row["mastery"]
        for row in rows
    }
def compute_path_and_statuses(user_row, mastery: Dict[str, int]):

    target = user_row["target"]
    pref_format = user_row["pref_format"]
    weekly_hours = float(user_row["weekly_hours"])

    needed: Set[str] = set()
    stack = [target]

    while stack:

        curr = stack.pop()

        if curr in needed or mastery.get(curr, 0) >= 80:
            continue

        needed.add(curr)

        for p in CONCEPTS[curr]["prereqs"]:
            stack.append(p)

    ordered_ids: List[str] = []
    remaining = list(needed)
    guard = 0

    while remaining and guard < 50:

        guard += 1

        ready = [
            cid for cid in remaining
            if all(
                p not in remaining
                for p in CONCEPTS[cid]["prereqs"]
            )
        ]

        if not ready:
            ready = remaining[:1]

        ready.sort(
            key=lambda cid: (
                0 if CONCEPTS[cid]["format"] == pref_format else 1,
                CONCEPTS[cid]["hours"]
            )
        )

        for cid in ready:
            ordered_ids.append(cid)
            remaining.remove(cid)

    recommended_path = []
    used_hours = 0.0

    for cid in ordered_ids:

        h = CONCEPTS[cid]["hours"]

        if used_hours + h <= weekly_hours:
            recommended_path.append(cid)
            used_hours += h

    statuses = {}

    for cid in CONCEPTS:

        m = mastery.get(cid, 0)

        if m >= 80:
            statuses[cid] = "completed"

        elif cid in recommended_path:
            statuses[cid] = "recommended"

        elif m > 0:
            statuses[cid] = "in-progress"

        else:
            prereqs_ok = all(
                mastery.get(p, 0) >= 70
                for p in CONCEPTS[cid]["prereqs"]
            )

            statuses[cid] = (
                "available" if prereqs_ok else "locked"
            )

    return recommended_path, round(used_hours, 1), statuses
PAGE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">

    <title>KG Learning Path Portal</title>

    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
            font-family: Arial, sans-serif;
        }

        body {
            background: #f1f5f9;
            color: #1e293b;
        }

        .container {
            width: 90%;
            max-width: 1100px;
            margin: 40px auto;
        }

        .header {
            text-align: center;
            margin-bottom: 30px;
        }

        .header h1 {
            color: #2563eb;
            font-size: 32px;
            margin-bottom: 10px;
        }

        .header p {
            color: #64748b;
        }

        .auth-container {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 25px;
        }

        .card {
            background: white;
            padding: 30px;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.08);
        }

        .card h2 {
            margin-bottom: 20px;
            color: #1d4ed8;
        }

        label {
            display: block;
            margin: 12px 0 6px;
            font-weight: bold;
        }

        input, select {
            width: 100%;
            padding: 12px;
            border: 1px solid #cbd5e1;
            border-radius: 8px;
            outline: none;
        }

        button {
            width: 100%;
            padding: 12px;
            margin-top: 18px;
            border: none;
            border-radius: 8px;
            background: #2563eb;
            color: white;
            font-size: 16px;
            cursor: pointer;
        }

        button:hover {
            background: #1d4ed8;
        }

        .error {
            color: #dc2626;
            margin-bottom: 12px;
        }

        .success {
            color: #16a34a;
            margin-bottom: 12px;
        }

        .dashboard {
            background: white;
            padding: 25px;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.08);
        }

        .topbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 15px;
            margin-bottom: 25px;
        }

        .topbar a {
            color: #2563eb;
            text-decoration: none;
            font-weight: bold;
        }

        .concept {
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 18px;
            margin-top: 15px;
        }

        .concept h3 {
            margin-bottom: 8px;
        }

        .status {
            display: inline-block;
            padding: 5px 10px;
            border-radius: 20px;
            background: #dbeafe;
            color: #1d4ed8;
            font-size: 13px;
            margin-top: 8px;
        }

        .actions {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-top: 20px;
        }

        .actions a {
            text-decoration: none;
            background: #2563eb;
            color: white;
            padding: 10px 15px;
            border-radius: 7px;
        }

        @media(max-width: 600px) {
            .container {
                width: 95%;
                margin: 20px auto;
            }

            .header h1 {
                font-size: 25px;
            }
        }
    </style>
</head>

<body>

<div class="container">

    <div class="header">
        <h1>KG Learning Path Portal</h1>
        <p>AI-Based Personalized Learning Recommendation System</p>
    </div>

    {% if not user %}

    <div class="auth-container">

        <div class="card">
            <h2>Login</h2>

            {% if error %}
                <p class="error">{{ error }}</p>
            {% endif %}

            <form action="/login" method="POST">

                <label>Email</label>
                <input type="email" name="email" required>

                <label>Password</label>
                <input type="password" name="password" required>

                <button type="submit">Login</button>

            </form>
        </div>

        <div class="card">
            <h2>Register</h2>

            {% if reg_error %}
                <p class="error">{{ reg_error }}</p>
            {% endif %}

            {% if reg_ok %}
                <p class="success">{{ reg_ok }}</p>
            {% endif %}

            <form action="/register" method="POST">

                <label>Name</label>
                <input type="text" name="name" required>

                <label>Email</label>
                <input type="email" name="email" required>

                <label>Password</label>
                <input type="password" name="password" required>

                <label>Role</label>
                <select name="role">
                    <option value="Student">Student</option>
                    <option value="Instructor">Instructor</option>
                    <option value="Admin">Admin</option>
                </select>

                <button type="submit">Register</button>

            </form>
        </div>

    </div>

    {% else %}
"""
<div class="dashboard">

        <div class="topbar">
            <div>
                <h2>Welcome, {{ user["name"] }}!</h2>
                <p>Role: {{ user["role"] }}</p>
            </div>

            <a href="/logout">Logout</a>
        </div>

        <hr>

        <h2 style="margin-top:20px;">Your Learning Dashboard</h2>

        <p style="margin-top:10px;">
            Target:
            <strong>{{ concepts[user["target"]]["title"] }}</strong>
        </p>

        <p style="margin-top:8px;">
            Weekly Study Hours:
            <strong>{{ user["weekly_hours"] }}</strong>
        </p>

        <p style="margin-top:8px;">
            Recommended Study Hours:
            <strong>{{ used_hours }}</strong>
        </p>

        <h2 style="margin-top:25px;">Learning Concepts</h2>

        {% for cid, concept in concepts.items() %}

        <div class="concept">

            <h3>{{ concept["title"] }}</h3>

            <p>Course: {{ concept["course"] }}</p>

            <p>Study Hours: {{ concept["hours"] }}</p>

            <p>
                Mastery:
                {{ mastery.get(cid, 0) }}%
            </p>

            <span class="status">
                {{ statuses[cid] }}
            </span>

            <form action="/feedback" method="POST">

                <input type="hidden"
                       name="concept_id"
                       value="{{ cid }}">

                <label>Quiz Score</label>

                <input type="number"
                       name="quiz_score"
                       min="0"
                       max="100"
                       value="70"
                       required>

                <label>Difficulty Feedback</label>

                <select name="difficulty_fb">
                    <option value="Easy">Easy</option>
                    <option value="Just Right">Just Right</option>
                    <option value="Hard">Hard</option>
                </select>

                <button type="submit">
                    Submit Quiz Feedback
                </button>

            </form>

        </div>

        {% endfor %}

        <h2 style="margin-top:25px;">
            Update Learning Preferences
        </h2>

        <form action="/preferences" method="POST">

            <label>Learning Target</label>

            <select name="target">

                {% for cid, concept in concepts.items() %}
                <option value="{{ cid }}"
                    {% if user["target"] == cid %}selected{% endif %}>
                    {{ concept["title"] }}
                </option>
                {% endfor %}

            </select>

            <label>Preferred Learning Format</label>

            <select name="pref_format">
                <option value="Video">Video</option>
                <option value="Reading">Reading</option>
                <option value="Interactive">Interactive</option>
            </select>

            <label>Weekly Study Hours</label>

            <input type="number"
                   name="weekly_hours"
                   min="1"
                   max="40"
                   step="1"
                   value="{{ user['weekly_hours'] }}">

            <button type="submit">
                Update Preferences
            </button>

        </form>

        <div class="actions">

            <a href="/export/csv">Export CSV</a>

            <a href="/export/json">Export JSON</a>

        </div>

    </div>

    {% endif %}

</div>

</body>
</html>
"""
def get_current_user():

    uid = session.get("user_id")

    if not uid:
        return None

    db = get_db()

    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (uid,)
    ).fetchone()

    db.close()

    return user


@app.route("/", methods=["GET"])
def index():

    user = get_current_user()

    if not user:
        return render_template_string(
            PAGE_HTML,
            user=None,
            error=None,
            reg_error=None,
            reg_ok=None
        )

    mastery = ensure_user_mastery(user["id"])

    recommended_path, used_hours, statuses = (
        compute_path_and_statuses(user, mastery)
    )

    db = get_db()

    all_users = db.execute(
        """
        SELECT name, role, target, weekly_hours
        FROM users
        ORDER BY id
        """
    ).fetchall()

    db.close()

    return render_template_string(
        PAGE_HTML,
        user=user,
        concepts=CONCEPTS,
        mastery=mastery,
        recommended_path=recommended_path,
        used_hours=used_hours,
        statuses=statuses,
        all_users=all_users
    )


@app.route("/login", methods=["POST"])
def login():

    email = request.form.get(
        "email", ""
    ).strip().lower()

    password = request.form.get("password", "")

    db = get_db()

    row = db.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    db.close()

    if row and check_password_hash(
        row["password_hash"], password
    ):

        session["user_id"] = row["id"]

        return redirect(url_for("index"))

    return render_template_string(
        PAGE_HTML,
        user=None,
        error="Invalid email or password.",
        reg_error=None,
        reg_ok=None
    )
@app.route("/register", methods=["POST"])
def register():

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("role", "Student")

    if role not in ("Student", "Instructor", "Admin"):
        role = "Student"

    if not name or not email or not password:

        return render_template_string(
            PAGE_HTML,
            user=None,
            error=None,
            reg_error="All fields are required.",
            reg_ok=None
        )

    db = get_db()

    existing_user = db.execute(
        "SELECT id FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    if existing_user:

        db.close()

        return render_template_string(
            PAGE_HTML,
            user=None,
            error=None,
            reg_error="Email already registered.",
            reg_ok=None
        )

    db.execute(
        """
        INSERT INTO users
        (name, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        """,
        (
            name,
            email,
            generate_password_hash(password),
            role
        )
    )

    uid = db.execute(
        "SELECT id FROM users WHERE email = ?",
        (email,)
    ).fetchone()["id"]

    for cid in CONCEPTS:

        db.execute(
            """
            INSERT INTO user_mastery
            (user_id, concept_id, mastery)
            VALUES (?, ?, ?)
            """,
            (
                uid,
                cid,
                DEFAULT_MASTERY.get(cid, 0)
            )
        )

    db.commit()
    db.close()

    session["user_id"] = uid

    return redirect(url_for("index"))


@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("index"))


@app.route("/preferences", methods=["POST"])
def update_preferences():

    user = get_current_user()

    if not user:
        return redirect(url_for("index"))

    target = request.form.get(
        "target", user["target"]
    )

    pref_format = request.form.get(
        "pref_format", user["pref_format"]
    )

    weekly_hours = float(
        request.form.get(
            "weekly_hours",
            user["weekly_hours"]
        )
    )

    db = get_db()

    db.execute(
        """
        UPDATE users
        SET target = ?,
            pref_format = ?,
            weekly_hours = ?
        WHERE id = ?
        """,
        (
            target,
            pref_format,
            weekly_hours,
            user["id"]
        )
    )

    db.commit()
    db.close()

    return redirect(url_for("index"))
@app.route("/feedback", methods=["POST"])
def submit_feedback():

    user = get_current_user()

    if not user:
        return redirect(url_for("index"))

    cid = request.form.get("concept_id")

    score = int(
        request.form.get("quiz_score", 70)
    )

    fb = request.form.get(
        "difficulty_fb", "Just Right"
    )

    mastery = ensure_user_mastery(user["id"])

    if cid in mastery:

        prev_decayed = mastery[cid] * 0.92

        updated = max(
            0,
            min(
                100,
                int(round(
                    0.4 * prev_decayed + 0.6 * score
                ))
            )
        )

        db = get_db()

        db.execute(
            """
            UPDATE user_mastery
            SET mastery = ?
            WHERE user_id = ?
            AND concept_id = ?
            """,
            (
                updated,
                user["id"],
                cid
            )
        )

        db.execute(
            """
            INSERT INTO feedback_logs
            (user_id, concept_id, quiz_score, difficulty_fb)
            VALUES (?, ?, ?, ?)
            """,
            (
                user["id"],
                cid,
                score,
                fb
            )
        )

        db.commit()
        db.close()

    return redirect(url_for("index"))
@app.route("/export/<fmt>")
def export_data(fmt: str):

    user = get_current_user()

    if not user:
        return redirect(url_for("index"))

    mastery = ensure_user_mastery(user["id"])

    recommended_path, used_hours, statuses = (
        compute_path_and_statuses(user, mastery)
    )

    if fmt == "csv":

        buf = io.StringIO()

        writer = csv.writer(buf)

        writer.writerow([
            "Step",
            "Concept ID",
            "Concept Title",
            "Course",
            "Hours"
        ])

        for i, cid in enumerate(recommended_path):

            writer.writerow([
                i + 1,
                cid,
                CONCEPTS[cid]["title"],
                CONCEPTS[cid]["course"],
                CONCEPTS[cid]["hours"]
            ])

        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition":
                f"attachment; filename=learning_path_{user['id']}.csv"
            }
        )

    if fmt == "json":

        payload = {
            "user": user["name"],
            "role": user["role"],
            "target": user["target"],
            "weekly_hours": user["weekly_hours"],
            "used_hours": used_hours,

            "recommended_path": [
                {
                    "step": i + 1,
                    "concept_id": cid,
                    "title": CONCEPTS[cid]["title"]
                }
                for i, cid in enumerate(recommended_path)
            ],

            "mastery": mastery,
            "statuses": statuses
        }

        return Response(
            json.dumps(payload, indent=2),
            mimetype="application/json",
            headers={
                "Content-Disposition":
                f"attachment; filename=learning_path_{user['id']}.json"
            }
        )

    return "Invalid export format", 400


if __name__ == "__main__":

    init_db()
    seed_demo_users()

    app.run(
        host="0.0.0.0",
        debug=True,
        port=5003
    )