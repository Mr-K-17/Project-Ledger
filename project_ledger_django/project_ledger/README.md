# Project Ledger — CSE Project Evaluation System (Django + PostgreSQL)

A real, server-backed rebuild of the offline HTML version — one shared database
accessible from any browser/computer, real authentication, and server-side
email/SMS sending (no CORS issues, no browser-storage limitations).

## What's included in this version
- Faculty accounts (Django auth) with Employee Code as username
- Django Admin (`/admin/`) gives the coordinator full CRUD for Faculty, Batches,
  Students, and Review Assignments — no custom UI needed for this, it's secure
  and built-in
- Faculty-facing **Evaluation Sheet**, scoped so each faculty member only sees
  batches/reviews they're actually assigned to (Guide = all reviews of their
  batch automatically; Evaluator = only the specific Review 1/Review 2 they were
  assigned)
- Per-batch **Freeze/Unfreeze** (via Django Admin batch actions — admin-only by
  definition, since only staff can access `/admin/`)
- **Consolidated** and **Individual** printable reports with the ATME letterhead
- Automatic registration email (SMTP) and SMS (Fast2SMS) sent from the server

## Not yet migrated from the HTML version (tell me if you want these next)
- The OneDrive-file-sync feature (not needed here — the database *is* the shared
  store now, that whole problem goes away)
- A polished "Add Faculty" / "Add Batch" custom form (Django Admin covers this
  functionally today; a nicer custom UI can be added later)

---

## 1. Push this to GitHub
1. Create a new **private** GitHub repository.
2. Upload/push everything in this `project_ledger/` folder to it.

## 2. Deploy on Render
1. Go to **render.com** → sign up / log in → **New +** → **Blueprint**.
2. Connect your GitHub repo. Render will detect `render.yaml` automatically and
   create both the web service and a free PostgreSQL database for you.
3. If you'd rather set it up manually instead of using the Blueprint:
   - **New + → PostgreSQL** → free plan → note the **Internal Database URL**.
   - **New + → Web Service** → connect your repo →
     - Build Command: `./build.sh`
     - Start Command: `gunicorn config.wsgi:application`
   - Add environment variables (see below).

## 3. Required environment variables (Render dashboard → your service → Environment)
| Variable | Value |
|---|---|
| `SECRET_KEY` | any long random string (Render can auto-generate this) |
| `DEBUG` | `False` |
| `ALLOWED_HOSTS` | `.onrender.com` (or your custom domain) |
| `DATABASE_URL` | the Internal Database URL from your Render Postgres instance |
| `EMAIL_HOST_USER` | your sending Gmail address |
| `EMAIL_HOST_PASSWORD` | a Gmail **App Password** (not your normal password — generate one at myaccount.google.com/apppasswords) |
| `DEFAULT_FROM_EMAIL` | same as `EMAIL_HOST_USER` |
| `FAST2SMS_API_KEY` | your Fast2SMS Dev API authorization key (optional — SMS just won't send if omitted) |

## 4. First deploy
Render runs `build.sh` automatically, which installs dependencies, generates and
applies database migrations, and collects static files.

> **Note on migrations:** since Django isn't available in the environment this
> code was written in, `build.sh` runs `makemigrations` automatically on every
> deploy as a safety net. Once you have Django running locally (or via Render's
> shell), the standard best practice is to run `python manage.py makemigrations`
> yourself, commit the generated files in `ledger/migrations/`, and remove that
> line from `build.sh`. This keeps migration history explicit and reviewable
> instead of being regenerated on every deploy.

## 5. Create your first administrator account
After the first successful deploy, open a shell for your service (Render
dashboard → your service → **Shell**) and run:
```
python manage.py createsuperuser
```
Follow the prompts. This account can log in at `/admin/` (full Faculty/Batch
management) and also at the regular login page (as an Administrator with full
dashboard access).

## 6. Register faculty
Log into `/admin/` → **Faculty** → **Add Faculty**. Fill in name, email, Employee
Code, mobile, designation, and roles. A temporary password is generated
automatically and emailed/texted to them. They log in at the normal site URL
using their Employee Code as the username.

## 7. Set up batches
`/admin/` → **Batches** → **Add Batch**. Add students inline, assign a Guide, and
use the **Review Assignments** inline section to assign Evaluator 1 / Evaluator 2
separately for Review 1 and Review 2.

## 8. Freeze final marks
`/admin/` → **Batches** → select batch(es) → Action dropdown → **Freeze selected
batches**. This immediately locks the Evaluation Sheet for everyone (including
admins) until unfrozen the same way.

## Local development (optional, needs internet to `pip install`)
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations ledger
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Then visit `http://127.0.0.1:8000/`.
