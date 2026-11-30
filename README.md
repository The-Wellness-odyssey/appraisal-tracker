# Vehicle Appraisal Tracker
[![Tests](https://github.com/The-Wellness-odyssey/appraisal-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/The-Wellness-odyssey/appraisal-tracker/actions/workflows/tests.yml)

A Django web app for keeping track of vehicle damage appraisal files: the claim, the vehicle, its status, and every market value and diminished value estimate made on it. It is built for an independent appraiser or a small law office handling auto claims, as a replacement for a spreadsheet and an email folder.

![A file's detail page with its valuations and the Edit and Delete buttons](docs/screenshots/detail.png)

## What it does
* **Appraisal files**: list (20 per page), detail, add, edit, delete (with a confirmation page) and close.
* **Valuations**: every file keeps a history of market value and diminished value estimates; add one from the file's page.
* **Tags** such as Total Loss, Diminished Value and Negotiated, shared by many files.
* **Search** by claim number or vehicle, plus the top five valuations by market value, and a Statistics page.
* **Quick Browse** (`/files/`): the same files in a single-page section that never reloads, with working back button and shareable URLs.
* **Live Lookup** (`/lookup/`): search-as-you-type against the JSON API.
* Works on a phone: the nav collapses into a Menu button and every page fits a 390 px screen.

## Run it from a clean clone
You need Python 3.12 or newer.

```bash
git clone https://github.com/The-Wellness-odyssey/appraisal-tracker.git
cd appraisal-tracker
python -m venv venv
source venv/bin/activate              # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                  # Windows: copy .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```
Open `.env` and paste the printed key after `DJANGO_SECRET_KEY=`, and set `DJANGO_DEBUG=1` (on your own machine only). Then:

```bash
python manage.py migrate
python seed.py                        # sample data: 25 files, 27 valuations, 4 tags
python manage.py createsuperuser      # your own login; choose any username and password
python manage.py runserver
```
Open http://127.0.0.1:8000/. Browsing and searching work without logging in; adding, editing, deleting, closing and adding valuations need the **Log in** link (the admin is at `/admin/`).

`seed.py` replaces all data, so it refuses to run on a database that already has files. Use `python seed.py --reset` if you really mean it.

No username or password is stored in this repository, and `.env` and `db.sqlite3` are ignored by git.

## Models and how they relate
```
Tag  >---------<  AppraisalFile  ----------<  VehicleValuation
     many-to-many                 one-to-many
     (related_name='appraisal_files')         (related_name='valuations')
```
| Model | Fields | Relationship |
|---|---|---|
| `AppraisalFile` | claim_number (unique), vehicle_desc, date_assigned, is_priority, status (Open / Pending / Settled / Closed) | has many valuations; has many tags |
| `VehicleValuation` | market_value, diminished_value (0 to $10,000,000), negotiation_notes (up to 2,000 characters) | belongs to one file (`ForeignKey`, deleted with its file) |
| `Tag` | name (unique) | shared by many files (`ManyToManyField` on `AppraisalFile`) |

Where a user sees them: a file's page lists its valuations through `appraisal.valuations.all`, and a tag's page lists every file with that tag through `tag.appraisal_files`.

**Why a Tag (many-to-many):** in appraisal work the same label applies to many claims at once, and one claim often needs more than one label. A ForeignKey would only allow one category per file. Adding the many-to-many did not make `makemigrations` ask for a default, because it adds a separate join table rather than a column on existing rows.

## My own feature: editing and deleting files
Before this, a typo in a claim number or vehicle could only be fixed in the admin site, and a duplicate file could not be removed from the app at all.

* **Edit** (`/appraisals/<id>/edit/`) opens the same form as Add with the file's current values filled in. It uses the same validation, so a claim number already used by another file is refused, while keeping a file's own claim number is fine.
* **Delete** (`/appraisals/<id>/delete/`) never deletes on the first click. It shows a confirmation page that names the file, says how many valuations will be deleted with it, and suggests closing the file instead if the claim is only finished. Only the "Yes, delete it" button (a POST) deletes.
* Both need a login, show a message after saving or deleting ("Saved changes to CLM-003", "Deleted CLM-003 and its valuations"), and return 404 for a file that doesn't exist.

![The delete confirmation page](docs/screenshots/delete-confirmation.png)

Also new in the final week: adding a valuation from a file's page (a diminished value bigger than the market value is refused), pagination on the list, tag and search pages, closing a file from Quick Browse, a home page with counts, and the phone layout.

## Pages and routes
| URL | Page |
|---|---|
| `/` | Home: counts and newest files |
| `/appraisals/` | Active files, 20 per page, with a live filter for the page |
| `/appraisals/<id>/` | One file, its tags and valuations |
| `/appraisals/add/` | Add a file (login) |
| `/appraisals/<id>/edit/`, `/delete/`, `/close/`, `/valuations/add/` | Edit, delete, close a file, add a valuation (login) |
| `/search/?q=` | Search by claim or vehicle, plus top five valuations |
| `/tags/`, `/tags/<id>/` | Tags and the files that use each one |
| `/stats/` | Open files and total diminished value |
| `/files/`, `/files/<id>/`, `/files/new/` | Quick Browse, the single-page section |
| `/lookup/` | Live Lookup |
| `/api/appraisals/` | JSON API (below) |

## JSON API
`GET /api/appraisals/` returns `{"query": {...}, "count": N, "total": N, "page": N, "num_pages": N, "has_next": bool, "has_previous": bool, "results": [...]}`, where each result is a dictionary with the claim number, vehicle, status, priority flag, date assigned, tag names, valuation count, top market value and links.

| Parameter | Filters |
|---|---|
| `q` | claim number or vehicle, case-insensitive (`__icontains`), at most 100 characters |
| `status` | Open, Pending, Settled or Closed |
| `limit`, `page` | page size (1 to 50, default 20) and page number; the slicing happens in the Django view |

No matches return `200` with an empty `results` list. Bad parameters return `400` with `{"error": "..."}`. `GET /api/appraisals/<id>/` returns one file with its valuations; `POST /api/appraisals/` creates a file and `POST /api/appraisals/<id>/close/` closes one (both need a login and the CSRF token, and answer `401` otherwise).

## Front end
All JavaScript is in `appraising/static/appraising/` (`app.js`, `lookup.js`, `spa.js`), loaded from `layout.html`; no template contains inline script. Everything still works without JavaScript except Quick Browse and Live Lookup, which point to the classic pages instead.

* **app.js:** live filter on the list page, show/hide valuation notes, form warnings before submit (Django still validates), a confirm step before closing, and the phone Menu button.
* **lookup.js:** fetches the API as you type, with Loading, empty and error states. The last search is saved in localStorage (`appraisalTracker.lastLookup`, just the search text and status filter, so nothing private) and restored after a reload.
* **spa.js (Quick Browse):** list, detail and create views switch without reloading. Links call `history.pushState`, the back button fires `popstate` and the same `render()` reads the URL, and Django serves the same shell for every `/files/` URL so any of them can be opened directly. Views fade in through CSS classes, and focus moves to the new heading.

![The phone layout](docs/screenshots/phone-list.png)

## Security and configuration
Settings come from environment variables, read from `.env` (ignored by git); `.env.example` lists the names with no values.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required. Without it the site refuses to start (unless `DJANGO_DEBUG=1`, where it uses a throwaway key) |
| `DJANGO_DEBUG` | `1` only on your own machine. Defaults to off, so a missing setting never shows strangers a traceback |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames (default `localhost,127.0.0.1`) |
| `DJANGO_HTTPS` | `1` when served over HTTPS: secure cookies, HSTS, redirect to https |

Every POST form has `{% csrf_token %}`, all queries go through the ORM, and templates never use `|safe`. Changing data needs a login. The project's first secret key was committed in September and is still visible in the git history; it has been replaced, and the key in use has never been committed.

## Tests
```bash
python manage.py test          # add -v 2 to see every test name
```
`appraising/tests.py` has 67 tests, each with a comment saying what it protects: models, views, forms, relationships, the API and Quick Browse, security fixes, and the final-week features (edit, delete, valuations, pagination). GitHub Actions (`.github/workflows/tests.yml`) runs them on every push and pull request; the badge at the top shows the latest result.

## Known limitations
* With `DJANGO_DEBUG` off, `runserver` does not serve the CSS and JavaScript; a real deployment needs `collectstatic` and a static file server (for example WhiteNoise). Keep `DJANGO_DEBUG=1` for local use.
* Files belong to the whole office, not to individual users: any logged-in user can edit or delete any file.
* Quick Browse can close files but not edit or delete them; it links to the full page for that.
* Searches use `LIKE '%text%'`, which reads the whole table; fine for thousands of files, slow for millions.
