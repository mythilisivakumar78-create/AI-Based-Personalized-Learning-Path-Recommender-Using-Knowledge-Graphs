import sqlite3
import json
import csv
import io
import os

from flask import (
    Flask, request, redirect, url_for,
    session, render_template_string, Response, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "kg_learning_portal_secret_key")

DATABASE = "kg_recommender.db"

CONCEPTS = {
    "python_basics": {
        "name": "Python Basics",
        "description": "Learn Python programming fundamentals.",
        "prerequisites": [],
        "level": 1
    },
    "probability": {
        "name": "Probability",
        "description": "Understand probability and basic statistics.",
        "prerequisites": ["python_basics"],
        "level": 2
    },
    "pandas": {
        "name": "Pandas",
        "description": "Learn data handling using Pandas.",
        "prerequisites": ["python_basics"],
        "level": 2
    },
    "machine_learning": {
        "name": "Machine Learning",
        "description": "Understand machine learning concepts.",
        "prerequisites": ["probability", "pandas"],
        "level": 3
    },
    "knowledge_graphs": {
        "name": "Knowledge Graphs",
        "description": "Learn knowledge graphs and relationships.",
        "prerequisites": ["machine_learning"],
        "level": 4
    }
}

DEFAULT_MASTERY = 0


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'Student',
            goal TEXT DEFAULT 'General Learning'
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS mastery (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            concept TEXT NOT NULL,
            score INTEGER DEFAULT 0,
            UNIQUE(user_id, concept),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


def ensure_user_mastery(user_id):
    conn = get_db()

    for concept in CONCEPTS:
        conn.execute("""
            INSERT OR IGNORE INTO mastery (user_id, concept, score)
            VALUES (?, ?, ?)
        """, (user_id, concept, DEFAULT_MASTERY))

    conn.commit()
    conn.close()


def get_user_mastery(user_id):
    conn = get_db()

    rows = conn.execute("""
        SELECT concept, score
        FROM mastery
        WHERE user_id = ?
    """, (user_id,)).fetchall()

    conn.close()

    return {row["concept"]: row["score"] for row in rows}


def compute_path_and_statuses(user_id):
    mastery = get_user_mastery(user_id)

    statuses = {}
    learning_path = []

    for concept_id, concept in CONCEPTS.items():
        prerequisites = concept["prerequisites"]

        prerequisites_completed = all(
            mastery.get(item, 0) >= 70
            for item in prerequisites
        )

        score = mastery.get(concept_id, 0)

        if score >= 70:
            status = "Completed"
        elif prerequisites_completed:
            status = "Available"
            learning_path.append(concept_id)
        else:
            status = "Locked"

        statuses[concept_id] = status

    return learning_path, statuses, mastery


def get_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    conn.close()

    return user


PAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>KG Learning Path Portal</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">

    <style>
        body {
            margin: 0;
            font-family: Arial, sans-serif;
            background: #f2f5fb;
            color: #222;
        }

        header {
            background: #263b80;
            color: white;
            padding: 20px;
            text-align: center;
        }

        .container {
            max-width: 950px;
            margin: 25px auto;
            padding: 20px;
        }

        .card {
            background: white;
            padding: 22px;
            margin-bottom: 18px;
            border-radius: 12px;
            box-shadow: 0 3px 12px #00000012;
        }

        input, select {
            width: 100%;
            padding: 12px;
            margin: 9px 0;
            border: 1px solid #ccc;
            border-radius: 6px;
            box-sizing: border-box;
        }

        button, .btn {
            background: #263b80;
            color: white;
            border: none;
            padding: 11px 18px;
            border-radius: 6px;
            cursor: pointer;
            text-decoration: none;
            display: inline-block;
            margin: 5px 3px;
        }

        button:hover, .btn:hover {
            background: #4059ad;
        }

        .concept {
            border-left: 5px solid #263b80;
            padding: 15px;
            margin: 12px 0;
            background: #f8f9ff;
            border-radius: 7px;
        }

        .Completed {
            border-left-color: green;
        }

        .Locked {
            border-left-color: #999;
        }

        .Available {
            border-left-color: orange;
        }

        .status {
            font-weight: bold;
        }

        .message {
            background: #e5f5e8;
            padding: 12px;
            border-radius: 6px;
            margin-bottom: 12px;
        }

        .error {
            background: #ffe8e8;
        }

        .progress {
            background: #ddd;
            border-radius: 10px;
            height: 15px;
        }

        .progress-bar {
            background: #263b80;
            height: 15px;
            border-radius: 10px;
        }

        a {
            color: #263b80;
        }

        footer {
            text-align: center;
            padding: 20px;
            color: #777;
        }
    </style>
</head>

<body>

<header>
    <h1>KG Learning Path Portal</h1>
    <p>AI-Based Personalized Learning Recommendation System</p>
</header>

<div class="container">

{% with messages = get_flashed_messages() %}
    {% if messages %}
        {% for message in messages %}
            <div class="message">{{ message }}</div>
        {% endfor %}
    {% endif %}
{% endwith %}

{% if not user %}

    <div class="card">
        <h2>Login</h2>

        <form method="POST" action="{{ url_for('login') }}">
            <input name="username" placeholder="Username" required>
            <input name="password" type="password"
                   placeholder="Password" required>
            <button type="submit">Login</button>
        </form>
    </div>

    <div class="card">
        <h2>Register</h2>

        <form method="POST" action="{{ url_for('register') }}">
            <input name="username" placeholder="Create Username" required>
            <input name="password" type="password"
                   placeholder="Create Password" required>

            <select name="role">
                <option value="Student">Student</option>
                <option value="Instructor">Instructor</option>
            </select>

            <button type="submit">Register</button>
        </form>
    </div>

{% else %}

    <div class="card">
        <h2>Welcome, {{ user.username }}!</h2>
        <p>Role: {{ user.role }}</p>
        <p>Learning Goal: {{ user.goal }}</p>

        <a class="btn" href="{{ url_for('preferences') }}">
            Preferences
        </a>

        <a class="btn" href="{{ url_for('export_data', fmt='csv') }}">
            Export CSV
        </a>

        <a class="btn" href="{{ url_for('export_data', fmt='json') }}">
            Export JSON
        </a>

        <a class="btn" href="{{ url_for('logout') }}">
            Logout
        </a>
    </div>

    <div class="card">
        <h2>Learning Progress</h2>

        <p>Overall Progress: {{ overall }}%</p>

        <div class="progress">
            <div class="progress-bar"
                 style="width: {{ overall }}%">
            </div>
        </div>
    </div>

    <div class="card">
        <h2>Recommended Learning Path</h2>

        {% if recommended %}
            {% for concept_id in recommended %}
                <p>⭐ {{ concepts[concept_id].name }}</p>
            {% endfor %}
        {% else %}
            <p>Complete the available concepts to unlock new topics.</p>
        {% endif %}
    </div>

    <div class="card">
        <h2>All Learning Concepts</h2>

        {% for concept_id, concept in concepts.items() %}

            <div class="concept {{ statuses[concept_id] }}">

                <h3>{{ concept.name }}</h3>

                <p>{{ concept.description }}</p>

                <p>
                    Status:
                    <span class="status">
                        {{ statuses[concept_id] }}
                    </span>
                </p>

                <p>Mastery Score: {{ mastery[concept_id] }}%</p>

                {% if statuses[concept_id] != "Locked" %}

                    <form method="POST" action="{{ url_for('feedback') }}">

                        <input type="hidden" name="concept"
                               value="{{ concept_id }}">

                        <label>Enter your quiz score (0-100)</label>

                        <input type="number" name="score"
                               min="0" max="100" required>

                        <button type="submit">Submit Score</button>

                    </form>

                {% else %}

                    <p>Complete the prerequisite concepts first.</p>

                {% endif %}

            </div>

        {% endfor %}
    </div>

{% endif %}

</div>

<footer>
    KG Learning Path Portal | Personalized Learning System
</footer>

</body>
</html>
"""


@app.route("/", methods=["GET"])
def home():
    user = get_user()

    if not user:
        return render_template_string(
            PAGE_HTML,
            user=None
        )

    user_id = user["id"]

    recommended, statuses, mastery = compute_path_and_statuses(user_id)

    overall = round(
        sum(mastery.values()) / len(CONCEPTS)
    ) if CONCEPTS else 0

    return render_template_string(
        PAGE_HTML,
        user=user,
        concepts=CONCEPTS,
        recommended=recommended,
        statuses=statuses,
        mastery=mastery,
        overall=overall
    )


@app.route("/register", methods=["POST"])
def register():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "Student")

    if not username or not password:
        flash("Please enter username and password.")
        return redirect(url_for("home"))

    if role not in ["Student", "Instructor"]:
        role = "Student"

    hashed_password = generate_password_hash(password)

    conn = get_db()

    try:
        cursor = conn.execute("""
            INSERT INTO users (username, password, role)
            VALUES (?, ?, ?)
        """, (username, hashed_password, role))

        user_id = cursor.lastrowid
        conn.commit()

    except sqlite3.IntegrityError:
        conn.close()
        flash("Username already exists. Please try another username.")
        return redirect(url_for("home"))

    conn.close()

    ensure_user_mastery(user_id)

    session["user_id"] = user_id

    flash("Registration successful!")
    return redirect(url_for("home"))


@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    conn = get_db()

    user = conn.execute("""
        SELECT * FROM users WHERE username = ?
    """, (username,)).fetchone()

    conn.close()

    if user and check_password_hash(user["password"], password):

        session["user_id"] = user["id"]

        ensure_user_mastery(user["id"])

        flash("Login successful!")
        return redirect(url_for("home"))

    flash("Invalid username or password.")
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out successfully.")
    return redirect(url_for("home"))


@app.route("/preferences", methods=["GET", "POST"])
def preferences():
    user = get_user()

    if not user:
        return redirect(url_for("home"))

    if request.method == "POST":
        goal = request.form.get("goal", "General Learning")

        conn = get_db()

        conn.execute("""
            UPDATE users SET goal = ?
            WHERE id = ?
        """, (goal, user["id"]))

        conn.commit()
        conn.close()

        flash("Preferences updated successfully!")
        return redirect(url_for("home"))

    return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Learning Preferences</title>
            <style>
                body {
                    font-family: Arial;
                    background: #f2f5fb;
                    padding: 30px;
                }
                .card {
                    background: white;
                    max-width: 500px;
                    margin: auto;
                    padding: 25px;
                    border-radius: 10px;
                }
                input, button {
                    padding: 12px;
                    width: 100%;
                    margin-top: 12px;
                    box-sizing: border-box;
                }
                button {
                    background: #263b80;
                    color: white;
                    border: none;
                    cursor: pointer;
                }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>Learning Preferences</h2>

                <form method="POST">
                    <label>Enter your learning goal</label>

                    <input name="goal"
                           value="{{ user.goal }}"
                           required>

                    <button type="submit">Save Preferences</button>
                </form>

                <p><a href="/">Back to Dashboard</a></p>
            </div>
        </body>
        </html>
    """, user=user)


@app.route("/feedback", methods=["POST"])
def feedback():
    user = get_user()

    if not user:
        return redirect(url_for("home"))

    concept = request.form.get("concept")
    score_value = request.form.get("score", "")

    if concept not in CONCEPTS:
        flash("Invalid learning concept.")
        return redirect(url_for("home"))

    try:
        score = int(score_value)
    except ValueError:
        flash("Please enter a valid score.")
        return redirect(url_for("home"))

    if score < 0 or score > 100:
        flash("Score must be between 0 and 100.")
        return redirect(url_for("home"))

    _, statuses, _ = compute_path_and_statuses(user["id"])

    if statuses[concept] == "Locked":
        flash("Complete prerequisite concepts first.")
        return redirect(url_for("home"))

    conn = get_db()

    conn.execute("""
        UPDATE mastery
        SET score = ?
        WHERE user_id = ? AND concept = ?
    """, (score, user["id"], concept))

    conn.commit()
    conn.close()

    flash("Quiz score submitted successfully!")
    return redirect(url_for("home"))


@app.route("/export/<fmt>")
def export_data(fmt):
    user = get_user()

    if not user:
        return redirect(url_for("home"))

    mastery = get_user_mastery(user["id"])

    data = []

    for concept_id, score in mastery.items():
        data.append({
            "concept": CONCEPTS[concept_id]["name"],
            "score": score,
            "status": (
                "Completed" if score >= 70 else "In Progress"
            )
        })

    if fmt == "json":
        return Response(
            json.dumps(data, indent=4),
            mimetype="application/json",
            headers={
                "Content-Disposition":
                "attachment; filename=learning_progress.json"
            }
        )

    if fmt == "csv":
        output = io.StringIO()

        writer = csv.DictWriter(
            output,
            fieldnames=["concept", "score", "status"]
        )

        writer.writeheader()
        writer.writerows(data)

        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition":
                "attachment; filename=learning_progress.csv"
            }
        )

    flash("Invalid export format.")
    return redirect(url_for("home"))


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5003, debug=True)