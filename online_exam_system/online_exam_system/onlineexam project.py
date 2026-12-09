"""
Online Examination System - Flask + SQLite
Run with:  python app.py
Default admin login:  admin@exam.com / admin123   (change after first login!)
"""
import json, os, random, sqlite3
from datetime import datetime
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, g, abort)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "exam.db")
PASS_PERCENT = 40                      # pass mark used on the result page
FMT = "%Y-%m-%d %H:%M:%S"

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------
def get_db():
    """One SQLite connection per request (stored in Flask's `g`)."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row            # access columns by name
        g.db.execute("PRAGMA foreign_keys = ON")  # enable ON DELETE CASCADE
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables, a default admin and one sample exam (first run only)."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS exams(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        duration INTEGER NOT NULL,          -- minutes
        total_marks INTEGER NOT NULL,
        created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS questions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        option_a TEXT NOT NULL, option_b TEXT NOT NULL,
        option_c TEXT NOT NULL, option_d TEXT NOT NULL,
        correct TEXT NOT NULL);             -- 'A' | 'B' | 'C' | 'D'
    CREATE TABLE IF NOT EXISTS attempts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
        question_order TEXT NOT NULL,       -- JSON list of shuffled question ids
        started_at TEXT NOT NULL,
        submitted_at TEXT,
        score REAL, total INTEGER, percentage REAL,
        correct_count INTEGER, question_count INTEGER,
        UNIQUE(user_id, exam_id));          -- one attempt per student per exam
    CREATE TABLE IF NOT EXISTS answers(
        attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        selected TEXT NOT NULL,
        PRIMARY KEY(attempt_id, question_id));
    """)
    if not db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        db.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                   ("Administrator", "admin@exam.com", generate_password_hash("admin123"),
                    "admin", datetime.now().strftime(FMT)))
        cur = db.execute("INSERT INTO exams(title,description,duration,total_marks,created_at) VALUES(?,?,?,?,?)",
                         ("General Knowledge Quiz", "A short sample exam to try the system.", 5, 10,
                          datetime.now().strftime(FMT)))
        sample = [
            ("What is the capital of France?", "Berlin", "Madrid", "Paris", "Rome", "C"),
            ("Which planet is known as the Red Planet?", "Mars", "Venus", "Jupiter", "Saturn", "A"),
            ("How many continents are there on Earth?", "5", "6", "7", "8", "C"),
            ("Which language runs inside a web browser?", "Python", "JavaScript", "C++", "Java", "B"),
            ("What does HTML stand for?", "Hyper Text Markup Language", "High Tech Modern Language",
             "Hyper Transfer Markup Logic", "Home Tool Markup Language", "A"),
        ]
        db.executemany("INSERT INTO questions(exam_id,text,option_a,option_b,option_c,option_d,correct) "
                       "VALUES(?,?,?,?,?,?,?)", [(cur.lastrowid, *q) for q in sample])
    db.commit()
    db.close()


# ----------------------------------------------------------------------------
# Auth decorators
# ----------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper


def student_required(f):
    @wraps(f)
    @login_required
    def wrapper(*a, **kw):
        if session.get("role") != "student":
            return redirect(url_for("admin_dashboard"))
        return f(*a, **kw)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if session.get("role") != "admin":
            flash("Admin access only. Please log in.", "warning")
            return redirect(url_for("admin_login"))
        return f(*a, **kw)
    return wrapper


# ----------------------------------------------------------------------------
# Public / authentication routes
# ----------------------------------------------------------------------------
@app.route("/")
def index():
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    if session.get("role") == "student":
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        pw, pw2 = request.form.get("password", ""), request.form.get("confirm", "")
        if not name or not email or len(pw) < 6:
            flash("Fill all fields. Password needs at least 6 characters.", "danger")
        elif pw != pw2:
            flash("Passwords do not match.", "danger")
        elif get_db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            flash("That email is already registered.", "danger")
        else:
            db = get_db()
            db.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                       (name, email, generate_password_hash(pw), "student", datetime.now().strftime(FMT)))
            db.commit()
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


def do_login(required_role, template):
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and user["role"] == required_role and \
                check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("index"))
        flash("Invalid email or password.", "danger")
    return render_template(template)


@app.route("/login", methods=["GET", "POST"])
def login():
    return do_login("student", "login.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    return do_login("admin", "admin_login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ----------------------------------------------------------------------------
# Student panel
# ----------------------------------------------------------------------------
@app.route("/dashboard")
@student_required
def dashboard():
    exams = get_db().execute("""
        SELECT e.*, (SELECT COUNT(*) FROM questions q WHERE q.exam_id=e.id) AS qcount,
               a.id AS attempt_id, a.submitted_at, a.score, a.percentage
        FROM exams e LEFT JOIN attempts a ON a.exam_id=e.id AND a.user_id=?
        ORDER BY e.id DESC""", (session["user_id"],)).fetchall()
    done = sum(1 for e in exams if e["submitted_at"])
    return render_template("dashboard.html", exams=exams, done=done)


@app.route("/exam/<int:exam_id>/instructions")
@student_required
def instructions(exam_id):
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone() or abort(404)
    qcount = db.execute("SELECT COUNT(*) c FROM questions WHERE exam_id=?", (exam_id,)).fetchone()["c"]
    att = db.execute("SELECT * FROM attempts WHERE user_id=? AND exam_id=?",
                     (session["user_id"], exam_id)).fetchone()
    return render_template("instructions.html", exam=exam, qcount=qcount, att=att)


@app.route("/exam/<int:exam_id>/start", methods=["POST"])
@student_required
def start_exam(exam_id):
    db = get_db()
    att = db.execute("SELECT * FROM attempts WHERE user_id=? AND exam_id=?",
                     (session["user_id"], exam_id)).fetchone()
    if att:   # already started or finished -> never create a second attempt
        return redirect(url_for("result", attempt_id=att["id"]) if att["submitted_at"]
                        else url_for("take_exam", attempt_id=att["id"]))
    ids = [r["id"] for r in db.execute("SELECT id FROM questions WHERE exam_id=?", (exam_id,))]
    if not ids:
        flash("This exam has no questions yet.", "warning")
        return redirect(url_for("dashboard"))
    random.shuffle(ids)                                   # randomize questions
    cur = db.execute("INSERT INTO attempts(user_id,exam_id,question_order,started_at) VALUES(?,?,?,?)",
                     (session["user_id"], exam_id, json.dumps(ids), datetime.now().strftime(FMT)))
    db.commit()
    return redirect(url_for("take_exam", attempt_id=cur.lastrowid))


def get_attempt(attempt_id):
    """Fetch an attempt that belongs to the logged-in student (or 404)."""
    att = get_db().execute("SELECT * FROM attempts WHERE id=? AND user_id=?",
                           (attempt_id, session["user_id"])).fetchone()
    return att or abort(404)


def seconds_left(att, exam):
    started = datetime.strptime(att["started_at"], FMT)
    return int(exam["duration"] * 60 - (datetime.now() - started).total_seconds())


def finalize(att):
    """Calculate and store the result for an attempt."""
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (att["exam_id"],)).fetchone()
    qs = db.execute("SELECT id, correct FROM questions WHERE exam_id=?", (att["exam_id"],)).fetchall()
    chosen = {r["question_id"]: r["selected"] for r in
              db.execute("SELECT question_id, selected FROM answers WHERE attempt_id=?", (att["id"],))}
    n = len(qs)
    right = sum(1 for q in qs if chosen.get(q["id"]) == q["correct"])
    score = round(right * exam["total_marks"] / n, 2) if n else 0
    pct = round(right * 100 / n, 2) if n else 0
    db.execute("""UPDATE attempts SET submitted_at=?, score=?, total=?, percentage=?,
                  correct_count=?, question_count=? WHERE id=? AND submitted_at IS NULL""",
               (datetime.now().strftime(FMT), score, exam["total_marks"], pct, right, n, att["id"]))
    db.commit()


@app.route("/attempt/<int:attempt_id>")
@student_required
def take_exam(attempt_id):
    db = get_db()
    att = get_attempt(attempt_id)
    if att["submitted_at"]:
        return redirect(url_for("result", attempt_id=attempt_id))
    exam = db.execute("SELECT * FROM exams WHERE id=?", (att["exam_id"],)).fetchone()
    left = seconds_left(att, exam)
    if left <= 0:                         # time already over -> auto-submit
        finalize(att)
        flash("Time expired. Your exam was submitted automatically.", "info")
        return redirect(url_for("result", attempt_id=attempt_id))
    rows = {r["id"]: r for r in db.execute("SELECT * FROM questions WHERE exam_id=?", (exam["id"],))}
    order = [i for i in json.loads(att["question_order"]) if i in rows]
    # NOTE: the correct answer is deliberately NOT sent to the browser
    questions = [{"id": i, "text": rows[i]["text"],
                  "options": {"A": rows[i]["option_a"], "B": rows[i]["option_b"],
                              "C": rows[i]["option_c"], "D": rows[i]["option_d"]}} for i in order]
    saved = {str(r["question_id"]): r["selected"] for r in
             db.execute("SELECT question_id, selected FROM answers WHERE attempt_id=?", (attempt_id,))}
    data = {"questions": questions, "answers": saved, "remaining": left,
            "saveUrl": url_for("save_answer", attempt_id=attempt_id)}
    return render_template("exam.html", exam=exam, attempt=att, data=data)


@app.route("/api/attempt/<int:attempt_id>/answer", methods=["POST"])
@student_required
def save_answer(attempt_id):
    """Called by JavaScript every time a student picks an option."""
    att = get_attempt(attempt_id)
    exam = get_db().execute("SELECT * FROM exams WHERE id=?", (att["exam_id"],)).fetchone()
    if att["submitted_at"] or seconds_left(att, exam) < -5:     # 5s grace for slow networks
        return jsonify(ok=False, error="Exam closed"), 400
    body = request.get_json(silent=True) or {}
    qid, sel = body.get("question_id"), body.get("selected")
    valid = get_db().execute("SELECT 1 FROM questions WHERE id=? AND exam_id=?",
                             (qid, att["exam_id"])).fetchone()
    if sel not in ("A", "B", "C", "D") or not valid:
        return jsonify(ok=False, error="Bad data"), 400
    get_db().execute("""INSERT INTO answers(attempt_id,question_id,selected) VALUES(?,?,?)
                        ON CONFLICT(attempt_id,question_id) DO UPDATE SET selected=excluded.selected""",
                     (attempt_id, qid, sel))
    get_db().commit()
    return jsonify(ok=True)


@app.route("/attempt/<int:attempt_id>/submit", methods=["POST"])
@student_required
def submit_exam(attempt_id):
    att = get_attempt(attempt_id)
    if not att["submitted_at"]:
        finalize(att)
    return redirect(url_for("result", attempt_id=attempt_id))


@app.route("/result/<int:attempt_id>")
@login_required
def result(attempt_id):
    db = get_db()
    att = db.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone() or abort(404)
    if session["role"] != "admin" and att["user_id"] != session["user_id"]:
        abort(403)
    if not att["submitted_at"]:
        return redirect(url_for("take_exam", attempt_id=attempt_id))
    exam = db.execute("SELECT * FROM exams WHERE id=?", (att["exam_id"],)).fetchone()
    student = db.execute("SELECT name,email FROM users WHERE id=?", (att["user_id"],)).fetchone()
    rows = db.execute("""SELECT q.*, a.selected FROM questions q
                         LEFT JOIN answers a ON a.question_id=q.id AND a.attempt_id=?
                         WHERE q.exam_id=? ORDER BY q.id""", (attempt_id, exam["id"])).fetchall()
    return render_template("result.html", att=att, exam=exam, student=student, rows=rows,
                           passed=att["percentage"] >= PASS_PERCENT, pass_percent=PASS_PERCENT)


# ----------------------------------------------------------------------------
# Admin panel
# ----------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    one = lambda sql: db.execute(sql).fetchone()[0]
    stats = {"students": one("SELECT COUNT(*) FROM users WHERE role='student'"),
             "exams": one("SELECT COUNT(*) FROM exams"),
             "questions": one("SELECT COUNT(*) FROM questions"),
             "attempts": one("SELECT COUNT(*) FROM attempts WHERE submitted_at IS NOT NULL")}
    recent = db.execute(RESULTS_SQL + " ORDER BY a.submitted_at DESC LIMIT 5").fetchall()
    return render_template("admin_dashboard.html", stats=stats, recent=recent)


@app.route("/admin/exams")
@admin_required
def admin_exams():
    exams = get_db().execute("""SELECT e.*, (SELECT COUNT(*) FROM questions WHERE exam_id=e.id) AS qcount,
                                (SELECT COUNT(*) FROM attempts WHERE exam_id=e.id) AS acount
                                FROM exams e ORDER BY e.id DESC""").fetchall()
    return render_template("admin_exams.html", exams=exams)


def read_exam_form():
    f = request.form
    try:
        duration, marks = int(f["duration"]), int(f["total_marks"])
        title = f["title"].strip()
        if not title or duration < 1 or marks < 1:
            raise ValueError
    except (KeyError, ValueError):
        return None
    return title, f.get("description", "").strip(), duration, marks


@app.route("/admin/exams/add", methods=["GET", "POST"])
@admin_required
def add_exam():
    if request.method == "POST":
        vals = read_exam_form()
        if vals:
            db = get_db()
            db.execute("INSERT INTO exams(title,description,duration,total_marks,created_at) VALUES(?,?,?,?,?)",
                       (*vals, datetime.now().strftime(FMT)))
            db.commit()
            flash("Exam created. Now add some questions.", "success")
            return redirect(url_for("admin_exams"))
        flash("Please enter a title, and positive numbers for duration and marks.", "danger")
    return render_template("exam_form.html", exam=None)


@app.route("/admin/exams/<int:exam_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_exam(exam_id):
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone() or abort(404)
    if request.method == "POST":
        vals = read_exam_form()
        if vals:
            db.execute("UPDATE exams SET title=?, description=?, duration=?, total_marks=? WHERE id=?",
                       (*vals, exam_id))
            db.commit()
            flash("Exam updated.", "success")
            return redirect(url_for("admin_exams"))
        flash("Invalid values.", "danger")
    return render_template("exam_form.html", exam=exam)


@app.route("/admin/exams/<int:exam_id>/delete", methods=["POST"])
@admin_required
def delete_exam(exam_id):
    db = get_db()
    db.execute("DELETE FROM exams WHERE id=?", (exam_id,))   # questions/attempts cascade
    db.commit()
    flash("Exam and all related records deleted.", "info")
    return redirect(url_for("admin_exams"))


@app.route("/admin/exams/<int:exam_id>/questions")
@admin_required
def admin_questions(exam_id):
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone() or abort(404)
    qs = db.execute("SELECT * FROM questions WHERE exam_id=? ORDER BY id", (exam_id,)).fetchall()
    return render_template("admin_questions.html", exam=exam, questions=qs)


def read_question_form():
    f = request.form
    vals = [f.get(k, "").strip() for k in ("text", "option_a", "option_b", "option_c", "option_d")]
    correct = f.get("correct", "")
    return (*vals, correct) if all(vals) and correct in ("A", "B", "C", "D") else None


@app.route("/admin/exams/<int:exam_id>/questions/add", methods=["GET", "POST"])
@admin_required
def add_question(exam_id):
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone() or abort(404)
    if request.method == "POST":
        vals = read_question_form()
        if vals:
            db.execute("INSERT INTO questions(exam_id,text,option_a,option_b,option_c,option_d,correct) "
                       "VALUES(?,?,?,?,?,?,?)", (exam_id, *vals))
            db.commit()
            flash("Question added.", "success")
            return redirect(url_for("admin_questions", exam_id=exam_id))
        flash("Fill the question, all four options and choose the correct answer.", "danger")
    return render_template("question_form.html", exam=exam, q=None)


@app.route("/admin/questions/<int:qid>/edit", methods=["GET", "POST"])
@admin_required
def edit_question(qid):
    db = get_db()
    q = db.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone() or abort(404)
    exam = db.execute("SELECT * FROM exams WHERE id=?", (q["exam_id"],)).fetchone()
    if request.method == "POST":
        vals = read_question_form()
        if vals:
            db.execute("UPDATE questions SET text=?,option_a=?,option_b=?,option_c=?,option_d=?,correct=? "
                       "WHERE id=?", (*vals, qid))
            db.commit()
            flash("Question updated.", "success")
            return redirect(url_for("admin_questions", exam_id=exam["id"]))
        flash("All fields are required.", "danger")
    return render_template("question_form.html", exam=exam, q=q)


@app.route("/admin/questions/<int:qid>/delete", methods=["POST"])
@admin_required
def delete_question(qid):
    db = get_db()
    q = db.execute("SELECT exam_id FROM questions WHERE id=?", (qid,)).fetchone() or abort(404)
    db.execute("DELETE FROM questions WHERE id=?", (qid,))
    db.commit()
    flash("Question deleted.", "info")
    return redirect(url_for("admin_questions", exam_id=q["exam_id"]))


@app.route("/admin/students")
@admin_required
def admin_students():
    students = get_db().execute("""SELECT u.*, (SELECT COUNT(*) FROM attempts a
                WHERE a.user_id=u.id AND a.submitted_at IS NOT NULL) AS taken
                FROM users u WHERE role='student' ORDER BY u.id DESC""").fetchall()
    return render_template("admin_students.html", students=students)


@app.route("/admin/students/<int:uid>/delete", methods=["POST"])
@admin_required
def delete_student(uid):
    db = get_db()
    db.execute("DELETE FROM users WHERE id=? AND role='student'", (uid,))
    db.commit()
    flash("Student and their results removed.", "info")
    return redirect(url_for("admin_students"))


RESULTS_SQL = """SELECT a.*, u.name AS student, u.email, e.title AS exam_title
                 FROM attempts a JOIN users u ON u.id=a.user_id JOIN exams e ON e.id=a.exam_id
                 WHERE a.submitted_at IS NOT NULL"""


@app.route("/admin/results")
@admin_required
def admin_results():
    rows = get_db().execute(RESULTS_SQL + " ORDER BY a.submitted_at DESC").fetchall()
    return render_template("admin_results.html", rows=rows, pass_percent=PASS_PERCENT)


@app.route("/admin/results/<int:attempt_id>/delete", methods=["POST"])
@admin_required
def delete_result(attempt_id):
    db = get_db()
    db.execute("DELETE FROM attempts WHERE id=?", (attempt_id,))
    db.commit()
    flash("Result record deleted (student may retake the exam).", "info")
    return redirect(url_for("admin_results"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
