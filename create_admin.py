from getpass import getpass
from app import execute, query
from werkzeug.security import generate_password_hash
import pymysql

print("PetConnect AI - Create administrator account")
name = input("Admin full name: ").strip()
email = input("Admin email: ").strip().lower()
password = getpass("Admin password (minimum 8 characters): ")
if not name or not email or len(password) < 8:
    raise SystemExit("Name/email are required and password must be at least 8 characters.")
if query("SELECT id FROM users WHERE email=%s", (email,), one=True):
    raise SystemExit("An account with this email already exists. Use another email or contact your database administrator.")
try:
    new_id = execute(
        "INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'admin')",
        (name, email, generate_password_hash(password))
    )
    print(f"Admin account created successfully (user ID: {new_id}). Log in at /login.")
except pymysql.err.IntegrityError:
    raise SystemExit("That email is already registered.")
