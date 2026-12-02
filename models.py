from datetime import date, datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="user")  # 'admin' or 'user'
    employee_id = db.Column(db.String(30), unique=True)
    department = db.Column(db.String(100))
    designation = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    enrollments = db.relationship("Enrollment", back_populates="user",
                                  cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Training(db.Model):
    __tablename__ = "trainings"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    trainer = db.Column(db.String(100))
    location = db.Column(db.String(150))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    capacity = db.Column(db.Integer, default=30)
    status = db.Column(db.String(10), nullable=False, default="Active")  # Active / Closed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    enrollments = db.relationship("Enrollment", back_populates="training",
                                  cascade="all, delete-orphan")

    @property
    def display_status(self):
        """Status shown to people: follows the dates unless the admin closed it."""
        today = date.today()
        if self.end_date < today:
            return "Completed"
        if self.status == "Closed":
            return "Closed"
        if self.start_date > today:
            return "Upcoming"
        return "Ongoing"

    @property
    def seats_left(self):
        return max((self.capacity or 0) - len(self.enrollments), 0)


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    __table_args__ = (db.UniqueConstraint("user_id", "training_id", name="uq_user_training"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    training_id = db.Column(db.Integer, db.ForeignKey("trainings.id"), nullable=False)
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)
    attendance_status = db.Column(db.String(10), nullable=False, default="Pending")  # Pending / Present / Absent

    user = db.relationship("User", back_populates="enrollments")
    training = db.relationship("Training", back_populates="enrollments")
