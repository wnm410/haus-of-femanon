# haus of femanon

A Christmas card home for six friends: public mailing-list signup, a card archive, and a private workshop.

## Run locally

Use Python 3.13+. Create a virtual environment, then:

```sh
pip install -r requirements.lock.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export SETUP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python app.py
```

Open `/setup/<SETUP_TOKEN>` to create the first admin. That route stops working after the first account exists. From **The six of us**, create five single-use invitations. Invitations expire after seven days; six accounts are allowed total. All admins have the same permissions. Keep setup and invitation links private.

## Everyday use

- Share the homepage. Visitors submit a mailing address and can explicitly opt into future Christmases.
- After signing up, recipients receive a private management link **on screen**, not by email. It permits viewing, editing, and deleting that one address; save it privately.
- Repeat submissions are separate records, so knowing an email cannot overwrite someone else's address. Review duplicates before exporting. Admins can remove old entries.
- **Mailing list** shows the selected season plus everyone opted into future years. CSV exports match that list. Postal codes are stored as text; set postal-code columns to text in spreadsheet software to preserve leading zeroes.
- **Card archive** uploads a front and optional back, one card per year. JPG, PNG, and WebP are accepted, up to 24 MB combined. Images are converted to JPEG, stripped of metadata, and limited to 3000 pixels on the longest side. Uploads become public immediately. Delete and upload again to replace a card.
- **Season settings** controls the name, Christmas year, signup toggle, and optional UTC deadline. Change the year and reopen the list each Christmas. Future-year subscribers carry forward automatically. One-season addresses stay stored but are excluded from later lists.
- No email delivery or reminders are configured. To recover a lost recipient link, an admin can delete the old entry and ask the recipient to sign up again.

## Deployment and data

`render.yaml` defines a Starter Python web service in Ohio with a 1 GB persistent disk at `/var/data`. The app stores its SQLite database and images on that disk. A single Gunicorn process with four threads suits this annual, low-volume site. Do not scale to multiple instances without migrating storage to a shared database/object store. Render's disk snapshots protect persistent disk data; also export the mailing CSV before each mailing.

Required production environment variables: `SECRET_KEY`, `SETUP_TOKEN`, `DATA_DIR=/var/data`. Render sets `RENDER=true`; production uses Secure/HttpOnly/SameSite cookies and forwarded HTTPS. Keep the secret key stable to preserve sessions. Never commit secrets, database files, or uploaded private data.

`/healthz` checks database connectivity. `/admin` requires authentication. Address records never appear in public pages or APIs. All changes require CSRF tokens. Login and public-write endpoints are rate-limited in SQLite. Images are decoded and re-encoded, not served verbatim. CSV formula prefixes are escaped. Private routes disable caching and indexing and all pages suppress referrer headers. HTTPS is enforced by Render.

## Recovery

If all admins lose their passwords, open a Render Shell for the service and run this interactive command. It prompts rather than storing the password in command history:

```sh
python -c 'from app import app,db; from getpass import getpass; from werkzeug.security import generate_password_hash; email=input("Admin email: ").strip().lower(); password=getpass("New password (12+ characters): "); assert len(password)>=12; ctx=app.app_context(); ctx.push(); result=db().execute("UPDATE admins SET password=? WHERE email=?",(generate_password_hash(password),email)); db().commit(); print("Accounts updated:",result.rowcount)'
```

## Verification

```sh
pip install pytest
pytest -q
node tests/music-player.cjs
```

Tests use isolated temporary data and cover authentication, CSRF, six-admin limits, invitation reuse, recipient-link privacy, updates/removal, upload validation/deletion, future-year consent, season closure, CSV safety, and rate limiting.

Design: a 2005-era social-profile layout with system fonts, blue navigation, orange section headings, profile details, and six clearly labeled placeholder avatars. The profile playlist loops locally synthesized music-box arrangements of Coventry Carol, Joy to the World, and all twelve cumulative verses of The Twelve Days of Christmas, using Web Audio with no external player or audio requests. The melodies follow the public-domain scores on pages 53 and 33 of [A Victorian Carol Book](https://girlguidingstaffordshire.org.uk/wp-content/uploads/2017/10/A_Victorian_Carol_Book.pdf); the bell timbre and accompaniment are our own. Sustained melody notes, warm middle chords, bass, and quiet upper arpeggios provide a fuller arrangement at 72 and 76 BPM. A Next Song button skips tracks; stopping playback cancels the loop. Playback is attempted on arrival unless the visitor previously turned music off. Browsers can require a tap on Play; the play/stop controls remember an explicit off preference. Only the homepage plays music. Decorative canvas snow respects reduced-motion preferences, pauses in background tabs, and has a persistent pause control. The original pixel-tree illustration is in `static/profile.svg`. Legacy Fraunces and DM Sans assets remain under the SIL Open Font License but are not loaded by this theme.

The Twelve Days melody follows the traditional/Austin tune shown in the [London Philharmonic Orchestra melody sheet](https://lpo.org.uk/wp-content/uploads/2022/08/4.-Twelve-Days-of-Christmas-melody-various.pdf). Its accompaniment is original, adding layers across twelve verses and stretching the five-gold-rings phrase. Audio is scheduled one verse at a time, and the playlist repeats until stopped.

## Newsletters

Admins can publish a newsletter PDF for each year from the Newsletters tab. The original PDF is saved on the persistent disk in `DATA_DIR/newsletters` and served as a download. PDFium generates static JPEG page previews (up to 20 pages, 2200 pixels on the longest edge), plus extracted plain text for accessibility. PDFs are limited to 24 MB. Newsletter data is stored separately from cards, so both can exist for the same year. Rendering is serialized because PDFium is not thread-safe. The public archive includes newsletters in its year filter; each edition has a reading page at `/newsletters/<year>`.
