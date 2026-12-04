# PetConnect AI — Pet Adoption, Sitter Booking & Community

A Flask + MySQL college-project application based on the supplied pet adoption synopsis and PetConnect AI research paper.

## Included features

- Three account roles: pet owner/adopter, shelter and pet sitter.
- Secure password hashing and role-protected actions.
- Pet profiles with photos, health/vaccination details and availability.
- Pet search by keyword, species, size and location.
- Saved pets and adoption applications with household information.
- Shelter application review and adoption status workflow.
- Pet sitter profiles, date-based booking requests and inclusive day-total calculation.
- Sitter booking status updates and one review per completed booking.
- Community events, RSVP and capacity checks using a database row lock.
- AI assistant modes for training, general health information and app help; server-side Anthropic integration with a safe fallback.
- Responsive layout intended to work on mobile and desktop.

## Requirements

- Python 3.10+
- MySQL 8.0+ (MariaDB 10.11 should also work for the schema features used)
- Windows, macOS or Linux

## Run on Windows (VS Code)

1. Extract the ZIP and open the `petconnect_ai_app` folder in VS Code.
2. Open a terminal in that folder.
3. Create and activate a virtual environment:

   ```powershell
   py -3 -m venv .venv
   .venv\Scripts\activate
   ```

4. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

5. Start MySQL Server. Open MySQL Workbench or the MySQL command line and run the full contents of `schema.sql`. The script creates the `petconnect_ai` database and its tables.
6. Copy `.env.example` to `.env` and enter your MySQL password and a long random `SECRET_KEY`:

   ```powershell
   Copy-Item .env.example .env
   ```

   Example database settings:

   ```env
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=your_actual_mysql_password
   DB_NAME=petconnect_ai
   ```

7. Start the app:

   ```powershell
   python app.py
   ```

8. Open **http://127.0.0.1:5000** in Chrome.

## First-time demo flow

1. Register an account with role **Shelter** and add one or more pet listings from Dashboard.
2. Register another account with role **Pet owner / adopter**. Browse pets, save one and submit an adoption application.
3. Log back in as the shelter to review and update the application.
4. Register a third account with role **Pet sitter**, update its profile and price.
5. Log in as the owner, open Pet Sitters and request a booking.
6. As the sitter, accept and complete the booking. As the owner, submit a review.
7. Sign in and create a community event, then RSVP from another account.

## Enable live AI responses

The assistant works with a safe fallback without an API key. To enable the Claude API, add a valid Anthropic API key to `.env`:

```env
ANTHROPIC_API_KEY=your_key_here
CLAUDE_MODEL=claude-3-5-haiku-latest
```

Restart the Flask app. The key is read only by the server and is never sent to browser JavaScript. API usage may incur charges. If the configured model is unavailable to your account, set `CLAUDE_MODEL` to a model ID enabled for your Anthropic account.

## Important project boundaries

- The app does not process payments.
- The match-score concept from the research paper is a discovery aid only, not an adoption approval decision. Shelter staff must assess applicants.
- The assistant is not a veterinarian, does not diagnose or prescribe, and directs emergency symptoms to immediate veterinary care.
- Email notifications, identity verification, real shelter verification and production hosting are not included in this local prototype.
- Do not deploy publicly with the example secret key or Flask debug mode. Use HTTPS, a strong secret, a production WSGI server, backups and proper operational security before real-world use.

## Troubleshooting

- **Access denied for MySQL user:** verify `DB_USER` and `DB_PASSWORD` in `.env`.
- **Unknown database petconnect_ai:** run `schema.sql` in MySQL Workbench.
- **Can't connect to MySQL:** ensure MySQL Server is running and port 3306 is available.
- **No photos appear:** use JPG, PNG or WebP files smaller than 2 MB.
- **AI says not configured:** the rest of the app works; add `ANTHROPIC_API_KEY` to enable live responses.

## Test

Run the lightweight import/syntax checks with:

```powershell
python -m compileall .
```

The project includes no claim of having passed the research paper's reported 16 API tests or load test. Those results belong to the paper's implementation and must not be attributed to this code without running equivalent tests here.

## Database initialization shortcut

You can also initialize the schema from the app after MySQL is running and the `.env` connection settings are correct:

```powershell
$env:INIT_DB="1"
python app.py
```

The app connects to the MySQL server without selecting a database, executes `schema.sql`, and then starts. Alternatively, use MySQL Workbench as described above.

For production deployment, set `COOKIE_SECURE=1` behind HTTPS. The app uses same-origin checks on browser write requests and `SameSite=Lax` session cookies; still review the full security posture before handling real adopter data.


## Admin dashboard setup (existing database)
1. Open `admin_migration.sql` in MySQL Workbench and execute it once.
2. In the project terminal, activate your existing virtual environment and run `python create_admin.py`.
3. Enter the admin name, email and password when prompted. The password is hidden while typing.
4. Start the app and log in at `http://127.0.0.1:5000/login`.
5. Open Dashboard. The admin can add pets, edit all listings, review adoption applications and view registered accounts.

Admin accounts cannot be created through the public registration form. Keep the admin password private.
