
from getpass import getpass
from werkzeug.security import generate_password_hash
from app import query, execute

email = input("Enter admin email: ").strip().lower()

admin = query(
    "SELECT id FROM users WHERE email=%s AND role='admin'",
    (email,),
    one=True
)

if not admin:
    print("Admin account not found!")
else:
    password = getpass("Enter new password: ")
    confirm = getpass("Confirm new password: ")

    if len(password) < 8:
        print("Password must be at least 8 characters.")
    elif password != confirm:
        print("Passwords do not match.")
    else:
        execute(
            "UPDATE users SET password_hash=%s WHERE id=%s",
            (generate_password_hash(password), admin['id'])
        )
        print("Admin password changed successfully!")
