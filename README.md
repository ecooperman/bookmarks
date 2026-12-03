# Bookmarks

Every bookmark from every browser and Chrome profile, kept in one place outside any browser, so you can find and open any of
them from anywhere without importing them into a browser first. It is also the archive that makes it safe to clear a browser's
bookmarks and keep only the useful ones. Private to each person (`owned.OwnedMixin`); administrators only for now.

## Run it

```bash
cd bookmarks
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.main
```

Then open http://127.0.0.1:8110 (host/port are set in `app/config.py`).

The SQLite database (`bookmarks.db`) is not created by the app itself -
`alembic upgrade head` creates it. This only needs to be run once for a
fresh install; see below for how schema changes are handled from here on.

## API-first design

The backend (`app/`) is a plain JSON REST API (`/docs` for the interactive
Swagger UI) with no knowledge of the frontend. The frontend (`static/`) is a
thin vanilla-JS client with no build step, talking to the API over `fetch`.
That separation means the backend can be tested and used entirely on its
own, and the frontend can later be swapped for something richer without
touching the API.

| Endpoint | What it does |
|---|---|
| `POST /api/import` `{profile, html}` | Adds a browser's exported bookmarks file (the page reads the file and sends its text). Each address is kept once (`url_key`: case and a bare trailing slash evened out); each (profile, folder) it was found in is a `Place`. Repeating an import changes nothing. Answers counts: `links_in_file`, `new_bookmarks`, `already_had`, `new_places`, `skipped` (not web links). 400 for a file that is not bookmarks or has no web links |
| `GET /api/bookmarks?q=&profile=&folder=&show=&sort=&limit=&offset=` | `{total, items}`. `show`: all (default), undecided, keep, discard, favorite. Every word of `q` must appear in the title, the address or a folder name. `folder` includes the folders inside it; `folder=` (empty) with a profile is "not in a folder". `sort`: newest (default), oldest, title. At most 500 a page; the page asks 100 at a time |
| `PATCH /api/bookmarks/{id}` `{verdict?, favorite?}` | What you decided while cleaning up: `verdict` is `""` (not decided), `keep` or `discard`. A favorite is always a keeper: starring one keeps it, and discarding or undeciding one takes its star away. Nothing is ever deleted; discarded ones stay in the archive. A re-import never changes a decision. 404 for an id that is not yours |
| `GET /api/facets` | `{total, verdicts, profiles, folders}` for the filters (`verdicts`: undecided, keep, discard, favorite counts), each with a count; a folder's count includes the folders inside it, and a folder holding only folders is listed too |
| `GET /api/me`, `GET /api/version` | who is signed in; the deployed commit |

## Accounts

Same as every current app (see `finances/app/access.py` and `shared-python`): the person signs in on the dashboard (Auth0),
which sets a session cookie on `.evancooperman.com`; `shared_python.accounts_gate` wraps the whole app, refuses anyone without
an account, and runs each request inside that person's scope (`shared_python.owned`) so every query is filtered to them below
the routes' own code. `GET /api/me` says who you are (and the Log out address).

- **As scaffolded, only administrators have an account** (the emails in `ADMIN_EMAILS`, from the shared secrets file; made on
  first sign-in) and the dashboard tile should be `"access": "admin"`. Nobody else can be let in. That is the safe default for
  a private tool (scaffold with `--with-members` to let others in).
- **Anything a person creates uses `owned.OwnedMixin`** (see the commented example in `app/models.py`): it adds a non-null,
  indexed `owner_id`, filters every query on the table to the signed-in person, and refuses a write that would put a row in
  someone else's name. Still check, in each route, that an id you are handed belongs to the caller, so someone else's id is a
  404. **Test it:** `tests/test_access.py` shows how to play two administrators with the `person` fixture; add a test that checks
  neither can see, change or delete the other's rows on every endpoint. A missed filter is the one bug here that leaks data
  between people.
- **To let other people in** (the dashboard's Users page then adds them): give `account_for` in `app/access.py` the member
  logic from `finances/app/access.py` (an `active`/`removed` status per user, "none" for anyone not added), add a small Users
  router (`finances/app/routers/users.py`: list, add, remove, restore; the dashboard calls it as the administrator), and set the
  dashboard tile to `"access": "member"`. Do that only once every table is scoped by `owner_id` and has its two-person tests.
- **Locally** every request is `DEV_USER_EMAIL` (default `dev@localhost.test`, an administrator). To be someone else, set
  the `dev_user` cookie in the browser console (`document.cookie = "dev_user=bob@example.com; path=/"`; delete it to go back).
  Neither works in production.

Tests (`pytest`, after `pip install -r requirements-dev.txt`) run the real migrations on a throwaway database.
`tests/test_access.py` covers the sign-in rules and that no route is reachable signed out; add your own beside it.

## Schema changes (Alembic)

Schema is owned by migrations under `migrations/versions/`, not by wiping
`bookmarks.db`. To change the schema:

```bash
# 1. Edit app/models.py as usual
# 2. Generate a migration from the diff
alembic revision --autogenerate -m "short description"
# 3. Look over the generated file in migrations/versions/ - autogenerate
#    is good but not infallible (e.g. it won't detect a plain column rename
#    on its own)
# 4. Apply it
alembic upgrade head
```

This preserves existing data. Useful commands: `alembic current` (what
revision the db is at), `alembic check` (does the db match `models.py`
right now), `alembic downgrade -1` (undo the last migration).

SQLite can't `ALTER TABLE` to add a constraint directly, so
`migrations/env.py` has `render_as_batch=True` set, which makes autogenerate
wrap those changes in `op.batch_alter_table(...)` (SQLite rebuilds the table
under the hood). If autogenerate produces a `batch_op.create_foreign_key(None,
...)` / `drop_constraint(None, ...)` call, give it an explicit name in both
`upgrade()` and `downgrade()` - SQLite's batch mode needs a name to
reference, and will fail with `ValueError: Constraint must have a name`
otherwise.

Index every column you look rows up by (`index=True` on a foreign key or a column you filter or sort on); SQLite does not
index foreign keys for you.

## Upgrading to Postgres later

Everything goes through SQLAlchemy + Alembic, so moving off SQLite is mostly
a matter of swapping `DATABASE_URL` in `app/database.py` (and
`sqlalchemy.url` in `alembic.ini`) for a Postgres connection string,
installing a driver (`psycopg`), and running `alembic upgrade head` against
the new database - no application code depends on SQLite specifics.

## Deploying

Runs as a systemd service on the Digital Ocean droplet, reached through a
Cloudflare Tunnel (no inbound ports opened on the droplet). Sign-in is the
dashboard's session cookie, so nothing is configured per app in Cloudflare.

**Every step, as commands to paste, is in `DEPLOYMENT.md` ("A brand-new app, start to finish")** in the projects folder: the
GitHub repo and secrets, the sudoers line, the clone (over HTTPS, so the repo must be public), venv and `alembic upgrade head`,
`deploy/bookmarks.service`, the Cloudflare ingress and DNS, the dashboard tile and the backup line. Also add the app to
the port table there and to the "Existing apps" table in the projects folder's `CLAUDE.md`.

Ongoing deploys are automatic: `.github/workflows/deploy.yml` runs on every push to `main`. It runs the tests first (a red
suite stops the deploy), then SSHes in, pulls, reinstalls dependencies, runs `alembic upgrade head`, and restarts the service.
Needs these repo secrets set once: `DO_HOST`, `DO_USER` (the `deploy` user), `DO_SSH_KEY` (that user's private key).

## Notes

- **The file format** is the "Netscape bookmark file" HTML every browser exports and imports (`app/bookmark_file.py`, read with the
  standard library's forgiving HTML parser, since its tags are rarely closed). Folders are `<H3>` + `<DL>`; dates are seconds
  (or milli/microseconds) since 1970; Firefox's `TAGS` are read but not yet stored; favicons (`ICON`) are ignored.
- Only `http`/`https` links are kept; browser pages (`chrome://`), `javascript:` bookmarklets and Firefox `place:` folders are counted as skipped.
- A bookmark's `added_at` is the earliest date any browser gave it; its title is the first one imported (a later import fills a blank one only).
- Next, in `TODO.md` (projects folder): tags in place of folders, a link checker, export of the keepers or favorites back to a browser file, a
  per-profile Chrome extension that sends new bookmarks as they are made.
