# Vehicle Appraisal Tracker
[![Tests](https://github.com/The-Wellness-odyssey/appraisal-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/The-Wellness-odyssey/appraisal-tracker/actions/workflows/tests.yml)

A Django application for tracking vehicle damage evaluations and diminished value assessments.

## Getting Started
```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # then fill in DJANGO_SECRET_KEY and set DJANGO_DEBUG=1
python manage.py migrate
python seed.py                      # optional: loads sample files, valuations and tags
python manage.py createsuperuser    # see "Admin Site" below
python manage.py runserver
```
Then open http://127.0.0.1:8000/ for the site and http://127.0.0.1:8000/admin/ for the admin.

## Security & State
* **CSRF Token:** The `{% csrf_token %}` tag is included in the Django forms to generate a hidden, cryptographic token validated by the server upon submission. This prevents Cross-Site Request Forgery attacks, ensuring malicious sites cannot submit fake appraisal assignments on behalf of an authenticated user.
* **Sessions:** Django Sessions are used to store a user's "Recently Viewed Appraisals" list. When navigating between the main list and detail pages, the session persists the viewing history across page reloads without requiring a database, allowing the user to easily jump back to active files.

## Relationships
* **One-to-many (last week):** each `AppraisalFile` has many `VehicleValuation` rows (`related_name='valuations'`).
* **Many-to-many (this week):** I added a `Tag` model and a `tags = ManyToManyField(Tag, related_name='appraisal_files')` field on `AppraisalFile`.

**Why a Tag (many-to-many) instead of a third one-to-many model:** in appraisal work the same label applies to many claims at once ("Total Loss", "Diminished Value", "Structural Repair", "Negotiated"), and one claim often needs more than one label. A ForeignKey would only allow one category per file. A many-to-many lets a file carry several tags and lets a tag be shared by any number of files, which matches how the files are actually sorted.

The tag page (`/tags/<id>/`) lists its files through the related name: `{% for app in tag.appraisal_files.all %}`.

## Migration
The new migration is `appraising/migrations/0002_tag_appraisalfile_tags.py`. It creates the `Tag` table and the join table that links tags to appraisal files.

`makemigrations` did **not** ask for a default. A `ManyToManyField` adds no column to the existing `appraising_appraisalfile` table; Django stores the links in a separate join table, so the existing rows had nothing to fill in. They simply start with no tags.

## Queries
* **Search page (`/search/`):** a search box that filters with `vehicle_desc__icontains` or `claim_number__icontains`, so "lexus" finds "1998 Lexus ES300".
* **Top five:** the same page shows the five highest valuations using `order_by('-market_value')[:5]`.
* **Counts:** counts are computed in the views with `.count()` (active files on the list page, valuations on a detail page, files on a tag page, results on the search page).
* **404s:** every detail view (`detail`, `tag_detail`, and the close action) uses `get_object_or_404`.

## Admin Site
All three models (`AppraisalFile`, `VehicleValuation`, `Tag`) are registered in `appraising/admin.py`. `AppraisalFile` is customised with `list_display`, `list_filter` (status, priority, tag), `search_fields`, a date drill-down, a tag picker, and inline valuations.

**Making your own superuser:** no admin account or password is stored in this repository, and the database (`db.sqlite3`) is ignored by git. After cloning, run:
```bash
python manage.py migrate
python manage.py createsuperuser
```
Django will prompt for a username, email and password of your choosing. Log in at `/admin/` with those.

## Client-side JavaScript
All JavaScript lives in `appraising/static/appraising/app.js`, loaded once from `layout.html` with `<script src="{% static 'appraising/app.js' %}" defer>`. There is no JavaScript inside any template (the old inline `onclick` on the close button was moved into this file).

| Interaction | Page | What it does |
|---|---|---|
| Live filter | Appraisals list | A filter box (created by JS) hides rows that don't match the typed claim number, vehicle or status, and updates a "Showing X of Y files" counter, with no page reload. |
| Show / hide notes | Appraisal detail | Each valuation's notes start collapsed behind a "Show notes" button (created by JS); clicking toggles them. |
| Client-side validation | Add Appraisal | On submit, empty required fields or values over the model's `max_length` get a red outline and an inline warning; the submit is cancelled until they are fixed. |
| Confirm before closing | Appraisal detail | "Mark File Closed" asks for confirmation; Cancel stops the POST and the file stays open. |

**Without JavaScript the app still works the same way it did before:** the list shows every file, notes are visible, the form posts to Django (which still validates it, including the unique claim number), and the close button closes the file directly.

## JSON API
`GET /api/appraisals/` (view: `api_appraisals` in `appraising/views.py`) returns real rows from the database as JSON through `JsonResponse`, not a template.

| Parameter | What it filters | Example |
|---|---|---|
| `q` | claim number or vehicle description, case-insensitive (`__icontains`) | `/api/appraisals/?q=camry` |
| `status` | exact status: Open, Pending, Settled or Closed | `/api/appraisals/?status=Open` |
| `limit` | how many rows, 1 to 50 (default 20) | `/api/appraisals/?limit=2` |

The response is `{"query": {...}, "count": N, "results": [ {...}, ... ]}`. Each result is a dictionary with the claim number, vehicle, status, priority flag, date assigned, tag names, valuation count, top market value and a link to the detail page.

* **No matches** returns `200` with `"count": 0, "results": []`, which is still valid JSON.
* **Bad parameters** (`limit=abc`, `status=Lost`) return `400` with `{"error": "..."}` instead of an HTML error page.

## Live Lookup page
`/lookup/` calls the API with `fetch()` from `appraising/static/appraising/lookup.js` and builds the result cards with `createElement`, with no page reload. It searches as you type (after a 300 ms pause), when the status dropdown changes, or when Search is pressed. It shows "Loading..." while waiting, an empty-state message when nothing matches, and a plain-English error from `.catch()` if the server is down, answers with an error, or sends invalid JSON. Without JavaScript, the same form submits to the server-rendered `/search/` page.

## localStorage
The Live Lookup page saves the **last search** under the key `appraisalTracker.lastLookup`, as `{"q": "camry", "status": "Pending"}`. When the page is reloaded or revisited, the box and dropdown are filled back in and the search runs again, so an appraiser working one claim doesn't have to retype it.

**Why it's safe to store:** it is only the text the user typed and a status filter. No passwords, session tokens, or client details are saved, and the appraisal data itself is always fetched fresh from the server. localStorage stays in that one browser and is never sent to the server. If storage is blocked or the saved value is unreadable, the page simply starts with an empty search.

## Single-page Files section
The **Files** link in the nav (`/files/`) is a single-page version of the Appraisals section. It has three views that switch without a page reload:

| View | URL | Data from |
|---|---|---|
| List, 10 per page | `/files/` and `/files/?page=2` | `GET /api/appraisals/?limit=10&page=2` |
| One file | `/files/<id>/` | `GET /api/appraisals/<id>/` |
| Create form | `/files/new/` | `POST /api/appraisals/` (validated by the same `AppraisalForm`) |

How it works (`appraising/static/appraising/spa.js`):
* **One shell, three URLs.** Django serves the same template (`files_app.html`) for every `/files/` URL, so any of them can be loaded directly, bookmarked or shared. A missing file id still gets a real 404 from Django.
* **Links** inside the section are real `<a href>` links marked `data-spa-link`. A click is intercepted, `history.pushState()` changes the URL, and `render()` fetches JSON and shows the matching `<section>`. Ctrl/Cmd-click still opens a new tab.
* **Back and Forward** fire `popstate`; the handler calls the same `render()`, which reads the URL and shows that view. Scroll position is saved on each history entry and put back on Back.
* **Pagination** is done in the Django view: it counts the matches and slices only that page's rows out of the query (`[start:start + limit]`, which becomes `LIMIT/OFFSET` in SQL).
* **Transition:** views fade and slide in through the `.spa-view` / `.is-active` CSS classes; `prefers-reduced-motion` turns it off.
* **Loading and errors:** a status bar shows "Loading..." during each fetch, and a "Try again" `<button>` if the request fails.
* **Keyboard:** everything clickable is a link or `<button>`, and focus moves to the new view's heading after each change.
* After saving a new file, the URL is **replaced** rather than pushed, so Back from the new file goes to the list instead of an already-submitted form.

The classic server-rendered pages under `/appraisals/` are unchanged and still work without JavaScript.

## Security and configuration
Settings come from environment variables, read from a local `.env` file that git ignores. `.env.example` lists the names with no values:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required. Generate one with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"` |
| `DJANGO_DEBUG` | `1` only on your own machine. **Defaults to off**, so a missing setting never shows strangers a traceback |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames (default `localhost,127.0.0.1`) |
| `DJANGO_HTTPS` | `1` when served over HTTPS: secure cookies, HSTS, redirect to https |

Without `DJANGO_SECRET_KEY` the site refuses to start (unless `DJANGO_DEBUG=1`, where it uses a throwaway key). Adding or closing a file requires logging in (`python manage.py createsuperuser`, then the Log in link); browsing and searching stay public. Search text is limited to 100 characters, assignment dates must fall between 2000-01-01 and today, and valuations must be between $0 and $10,000,000.

The project's first secret key was committed in September and is still visible in the git history. It was replaced, and the key now in use has never been committed, so the old one no longer signs anything.

## Tests
```bash
python manage.py test          # add -v 2 to see every test name
```
`appraising/tests.py` has 49 tests in six groups, each with a comment saying what it protects:

| Group | Protects |
|---|---|
| Model tests | how files, tags and valuations print (`__str__`), new-file defaults, unique claim numbers, tag order |
| View tests | list, detail, stats, search, tag and add pages; 404s for missing ids; closing a file only on POST |
| Form tests | `AppraisalForm` accepts good data and rejects missing fields, duplicates, over-long text, unknown statuses and future dates |
| Relationship tests | a file's valuations through `related_name`, cascade delete, tags in both directions |
| API tests | the JSON endpoint, pagination, detail and create, and the single-page Files URLs |
| Security tests | settings (DEBUG off, no key fallback), login for writes, input limits, escaping, error pages |

**Continuous integration:** `.github/workflows/tests.yml` runs `python manage.py test` on GitHub for every push and pull request (Python 3.13, dependencies from `requirements.txt`). The badge at the top of this README shows the latest result.
