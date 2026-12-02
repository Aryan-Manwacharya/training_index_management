from datetime import date
from functools import wraps

from flask import (Flask, flash, redirect, render_template, request,
                   session, url_for)

from config import Config
from models import Enrollment, Training, User, db

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)


@app.after_request
def no_cache(response):
    """Stop the browser from showing old pages (e.g. via the Back button after logout)."""
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# ---------- helpers ----------
def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user.role != role:
                flash("Please log in to continue.", "error")
                return redirect(url_for("home"))
            return f(*args, **kwargs)
        return wrapper
    return decorator


def parse_training_form(form, is_new=False, enrolled=0):
    """Return (data, error)."""
    try:
        data = {
            "title": form["title"].strip(),
            "description": form.get("description", "").strip(),
            "trainer": form.get("trainer", "").strip(),
            "location": form.get("location", "").strip(),
            "start_date": date.fromisoformat(form["start_date"]),
            "end_date": date.fromisoformat(form["end_date"]),
            "capacity": int(form.get("capacity") or 30),
            "status": form.get("status", "Active"),
        }
    except (KeyError, ValueError):
        return None, "Please fill in the title, valid dates and a numeric capacity."
    if not data["title"]:
        return None, "Title is required."
    if data["end_date"] < data["start_date"]:
        return None, "End date cannot be before the start date."
    if data["capacity"] < 1:
        return None, "Capacity must be at least 1."
    if data["capacity"] < enrolled:
        return None, f"Capacity cannot be lower than the {enrolled} people already enrolled."
    return data, None


# ---------- user side (home page) ----------
@app.route("/")
def home():
    user = current_user()
    if not user:
        return render_template("login.html")
    if user.role == "admin":
        return redirect(url_for("admin_dashboard"))

    q = request.args.get("q", "").strip()
    query = Training.query.filter_by(status="Active").filter(Training.end_date >= date.today())
    if q:
        query = query.filter(Training.title.ilike(f"%{q}%"))
    trainings = query.order_by(Training.start_date).all()
    enrolled_ids = {e.training_id: e.attendance_status for e in user.enrollments}
    return render_template("home.html", trainings=trainings,
                           enrolled_ids=enrolled_ids, q=q)


@app.route("/login", methods=["POST"])
def user_login():
    email = request.form.get("email", "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and user.check_password(request.form.get("password", "")):
        session.clear()
        session["user_id"] = user.id
        return redirect(url_for("home"))
    flash("Incorrect email or password.", "error")
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        employee_id = request.form.get("employee_id", "").strip()
        department = request.form.get("department", "").strip()
        designation = request.form.get("designation", "").strip()
        if not all([name, email, employee_id, department, designation]) or len(password) < 6:
            flash("Fill in all fields. The password needs at least 6 characters.", "error")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered. Log in instead.", "error")
        elif User.query.filter_by(employee_id=employee_id).first():
            flash("That Employee ID is already registered.", "error")
        else:
            user = User(name=name, email=email, role="user", employee_id=employee_id,
                        department=department, designation=designation)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Account created. You can log in now.", "success")
            return redirect(url_for("home"))
    return render_template("register.html")


@app.route("/enroll/<int:training_id>", methods=["POST"])
@role_required("user")
def enroll(training_id):
    user = current_user()
    training = db.get_or_404(Training, training_id)
    if training.status != "Active" or training.end_date < date.today():
        flash("This training is closed or already completed.", "error")
    elif Enrollment.query.filter_by(user_id=user.id, training_id=training.id).first():
        flash("You are already enrolled.", "error")
    elif training.seats_left <= 0:
        flash("No seats left in this training.", "error")
    else:
        db.session.add(Enrollment(user_id=user.id, training_id=training.id))
        db.session.commit()
        flash(f"Enrolled in {training.title}.", "success")
    return redirect(url_for("home"))


@app.route("/unenroll/<int:training_id>", methods=["POST"])
@role_required("user")
def unenroll(training_id):
    user = current_user()
    Enrollment.query.filter_by(user_id=user.id, training_id=training_id).delete()
    db.session.commit()
    flash("Enrollment cancelled.", "success")
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------- admin side ----------
@app.route("/admin/login")
def admin_login():
    """Old bookmark: everyone now uses the one login page."""
    return redirect(url_for("home"))


@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    trainings = Training.query.order_by(Training.start_date.desc()).all()
    stats = {
        "trainings": len(trainings),
        "active": sum(1 for t in trainings if t.display_status in ("Upcoming", "Ongoing")),
        "users": User.query.filter_by(role="user").count(),
        "enrollments": Enrollment.query.count(),
    }
    return render_template("admin_dashboard.html", trainings=trainings, stats=stats)


@app.route("/admin/trainings/new", methods=["GET", "POST"])
@role_required("admin")
def training_new():
    if request.method == "POST":
        data, error = parse_training_form(request.form, is_new=True)
        if error:
            flash(error, "error")
        else:
            db.session.add(Training(**data))
            db.session.commit()
            flash("Training added.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("training_form.html", training=None)


@app.route("/admin/trainings/<int:training_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def training_edit(training_id):
    training = db.get_or_404(Training, training_id)
    if request.method == "POST":
        data, error = parse_training_form(request.form, enrolled=len(training.enrollments))
        if error:
            flash(error, "error")
        else:
            for key, value in data.items():
                setattr(training, key, value)
            db.session.commit()
            flash("Training updated.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("training_form.html", training=training, today=None)


@app.route("/admin/trainings/<int:training_id>/delete", methods=["POST"])
@role_required("admin")
def training_delete(training_id):
    db.session.delete(db.get_or_404(Training, training_id))
    db.session.commit()
    flash("Training deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/trainings/<int:training_id>")
@role_required("admin")
def training_detail(training_id):
    training = db.get_or_404(Training, training_id)
    enrolled_user_ids = {e.user_id for e in training.enrollments}
    available_users = [u for u in User.query.filter_by(role="user").order_by(User.name).all()
                       if u.id not in enrolled_user_ids]
    return render_template("training_detail.html", training=training,
                           available_users=available_users)


@app.route("/admin/enrollments/<int:enrollment_id>/attendance", methods=["POST"])
@role_required("admin")
def set_attendance(enrollment_id):
    enrollment = db.get_or_404(Enrollment, enrollment_id)
    status = request.form.get("attendance_status")
    if status in ("Pending", "Present", "Absent"):
        enrollment.attendance_status = status
        db.session.commit()
        flash("Attendance updated.", "success")
    return redirect(url_for("training_detail", training_id=enrollment.training_id))


@app.route("/admin/trainings/<int:training_id>/participants", methods=["POST"])
@role_required("admin")
def participant_add(training_id):
    training = db.get_or_404(Training, training_id)
    uid = request.form.get("user_id")
    user = db.session.get(User, int(uid)) if uid and uid.isdigit() else None
    status = request.form.get("attendance_status", "Pending")
    if status not in ("Pending", "Present", "Absent"):
        status = "Pending"
    if not user or user.role != "user":
        flash("Choose a registered user.", "error")
    elif Enrollment.query.filter_by(user_id=user.id, training_id=training.id).first():
        flash("That user is already a participant.", "error")
    elif training.seats_left <= 0:
        flash("No seats left in this training. Increase the capacity first.", "error")
    else:
        db.session.add(Enrollment(user_id=user.id, training_id=training.id,
                                  attendance_status=status))
        db.session.commit()
        flash(f"{user.name} added as a participant.", "success")
    return redirect(url_for("training_detail", training_id=training_id))


@app.route("/admin/enrollments/<int:enrollment_id>/delete", methods=["POST"])
@role_required("admin")
def participant_remove(enrollment_id):
    enrollment = db.get_or_404(Enrollment, enrollment_id)
    training_id = enrollment.training_id
    db.session.delete(enrollment)
    db.session.commit()
    flash("Participant removed.", "success")
    return redirect(url_for("training_detail", training_id=training_id))


@app.route("/admin/users")
@role_required("admin")
def admin_users():
    users = User.query.filter_by(role="user").order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=users)


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def user_delete(user_id):
    user = db.get_or_404(User, user_id)
    if user.role == "user":
        db.session.delete(user)
        db.session.commit()
        flash("User removed.", "success")
    return redirect(url_for("admin_users"))


if __name__ == "__main__":
    app.run(debug=True)
