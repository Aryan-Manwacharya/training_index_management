import os

import psycopg2
from alembic import command
from alembic.config import Config as AlembicConfig
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from sqlalchemy import inspect, text

from app import app
from config import Config
from models import User, db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def create_database():
    conn = psycopg2.connect(user=Config.DB_USER, password=Config.DB_PASSWORD,
                            host=Config.DB_HOST, port=Config.DB_PORT, dbname="postgres")
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (Config.DB_NAME,))
    if cur.fetchone():
        print(f"Database '{Config.DB_NAME}' already exists.")
    else:
        cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(Config.DB_NAME)))
        print(f"Database '{Config.DB_NAME}' created.")
    cur.close()
    conn.close()


def run_migrations():
    cfg = AlembicConfig(os.path.join(BASE_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BASE_DIR, "alembic"))
    with app.app_context():
        tables = inspect(db.engine).get_table_names()
        if "users" in tables and "alembic_version" not in tables:
            db.session.execute(text(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_super_admin "
                "BOOLEAN NOT NULL DEFAULT FALSE"))
            db.session.commit()
            command.stamp(cfg, "0001")
            print("Existing tables found: recorded as migration 0001 (data kept).")
        command.upgrade(cfg, "head")
        print("Database is up to date.")


def create_first_admin():
    with app.app_context():
        if not User.query.filter_by(email=Config.ADMIN_EMAIL).first():
            admin = User(name=Config.ADMIN_NAME, email=Config.ADMIN_EMAIL, role="admin")
            admin.set_password(Config.ADMIN_PASSWORD)
            db.session.add(admin)
            db.session.commit()
            print(f"First admin created -> {Config.ADMIN_EMAIL} / {Config.ADMIN_PASSWORD}")
        else:
            print("First admin already exists.")


if __name__ == "__main__":
    create_database()
    run_migrations()
    create_first_admin()
