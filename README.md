# FreshRoute

## Database configuration

Local development uses `db.sqlite3` by default. Production must use a persistent
database: create a PostgreSQL database with your hosting provider and set the
app's `DATABASE_URL` environment variable to its connection URL. Also set
`SECRET_KEY` and `ALLOWED_HOSTS` in the hosting environment. The build runs
`python manage.py migrate` to apply schema changes.

The app intentionally refuses to start in production without `DATABASE_URL`
instead of silently storing products in a temporary SQLite file. Products in an
existing deployment database are not copied automatically when switching
databases; export and import them before changing the production database.
