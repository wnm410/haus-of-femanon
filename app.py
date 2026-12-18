import csv
import hashlib
import io
import json
import threading
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, send_from_directory, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
import pypdfium2 as pdfium
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
production = os.environ.get('RENDER') == 'true'
app.config.update(SECRET_KEY=os.environ.get('SECRET_KEY') or (None if production else 'local-development-only'), MAX_CONTENT_LENGTH=24*1024*1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=production, PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
if not app.secret_key:
    raise RuntimeError('SECRET_KEY is required')
if production:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
DATA = Path(os.environ.get('DATA_DIR', 'data'))
DATA.mkdir(parents=True, exist_ok=True)
(DATA / 'uploads').mkdir(exist_ok=True)
(DATA / 'newsletters').mkdir(exist_ok=True)
HAUS_MEMBERS = ('Jesse', 'Detroit', 'Mr. He', 'Mac', 'Magdalena', 'Muffy')
PDF_LOCK = threading.Lock()
Image.MAX_IMAGE_PIXELS = 40_000_000


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATA / 'haus.sqlite3', timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    if 'db' in g:
        g.db.close()


with app.app_context():
    db().executescript('''
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS admins (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS invites (id INTEGER PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, created INTEGER NOT NULL, used INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS recipients (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, line1 TEXT NOT NULL, line2 TEXT NOT NULL, city TEXT NOT NULL, region TEXT NOT NULL, postal TEXT NOT NULL, country TEXT NOT NULL, future INTEGER NOT NULL, year INTEGER NOT NULL, token_hash TEXT UNIQUE NOT NULL, updated TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS cards (id INTEGER PRIMARY KEY, year INTEGER UNIQUE NOT NULL, title TEXT NOT NULL, caption TEXT NOT NULL, front TEXT NOT NULL, back TEXT, created_by INTEGER REFERENCES admins(id), created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS newsletters (id INTEGER PRIMARY KEY, year INTEGER UNIQUE NOT NULL, title TEXT NOT NULL, pdf TEXT NOT NULL, pages TEXT NOT NULL, created_by INTEGER REFERENCES admins(id), created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS limits (key TEXT PRIMARY KEY, count INTEGER NOT NULL, reset INTEGER NOT NULL);
    ''')
    # Preserve existing mailing details when adding the optional sender preference.
    db().execute('BEGIN IMMEDIATE')
    if 'preferred_member' not in {row['name'] for row in db().execute('PRAGMA table_info(recipients)')}:
        db().execute("ALTER TABLE recipients ADD COLUMN preferred_member TEXT NOT NULL DEFAULT ''")
    for key, value in {'name':'haus of femanon','year':str(datetime.now(timezone.utc).year),'open':'1','deadline':''}.items():
        db().execute('INSERT OR IGNORE INTO settings VALUES (?,?)',(key,value))
    db().commit()


if production:
    from archive_imports import import_2019
    with app.app_context():
        import_2019(db(), DATA)


def settings():
    return dict(db().execute('SELECT key,value FROM settings').fetchall())


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def rate_limit(kind, maximum, seconds=3600):
    now = int(time.time())
    key = digest(kind + ':' + (request.remote_addr or 'unknown'))
    db().execute('DELETE FROM limits WHERE reset < ?', (now,))
    db().execute('INSERT INTO limits VALUES (?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1',(key,now+seconds))
    db().commit()
    if db().execute('SELECT count FROM limits WHERE key=?',(key,)).fetchone()['count'] > maximum:
        abort(429, 'A few too many attempts. Please try again later.')


@app.before_request
def protect():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    if request.method == 'POST':
        if not secrets.compare_digest(session['csrf'], request.form.get('csrf','')):
            abort(400, 'This form has expired. Reload the page and try again.')


@app.after_request
def headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; font-src 'self'; frame-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    if production:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    if not request.path.startswith(('/static/','/media/')):
        response.headers['Cache-Control'] = 'no-store'
    if request.path.startswith(('/admin','/manage','/joined','/setup','/invite')):
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response


@app.context_processor
def context():
    return {'haus_members':HAUS_MEMBERS, 'site':settings(),'csrf':session.get('csrf'), 'admin':db().execute('SELECT id,name,email FROM admins WHERE id=?',(session.get('admin_id'),)).fetchone()}


def require_admin(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not db().execute('SELECT id FROM admins WHERE id=?',(session.get('admin_id'),)).fetchone():
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped


def collection_open():
    s = settings()
    return s['open']=='1' and (not s['deadline'] or datetime.now(timezone.utc).date().isoformat() <= s['deadline'])


def address_fields():
    fields = {k:request.form.get(k,'').strip() for k in ['name','email','line1','line2','city','region','postal','country']}
    if any(not fields[k] for k in ['name','email','line1','city','country']):
        raise ValueError('Please fill in your name, email, street address, city, and country.')
    if any(len(v)>200 for v in fields.values()) or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',fields['email']):
        raise ValueError('Please check your email and keep each field under 200 characters.')
    fields['email'] = fields['email'].lower()
    fields['future'] = int(request.form.get('future')=='yes')
    fields['preferred_member'] = request.form.get('preferred_member','').strip()
    if fields['preferred_member'] and fields['preferred_member'] not in HAUS_MEMBERS:
        raise ValueError('Please choose a Haus member from the list, or select no preference.')
    return fields


@app.get('/')
def home():
    cards = db().execute('SELECT * FROM cards ORDER BY year DESC').fetchall()
    newsletters = [dict(row) for row in db().execute('SELECT * FROM newsletters ORDER BY year DESC')]
    for newsletter in newsletters: newsletter['pages'] = json.loads(newsletter['pages'])
    years = sorted({item['year'] for item in [*cards, *newsletters]}, reverse=True)
    return render_template('home.html', cards=cards, newsletters=newsletters, archive_years=years, collecting=collection_open())


@app.post('/join')
def join():
    rate_limit('join',15)
    if not collection_open():
        flash('The mailing list is closed for this season. Please check back next Christmas.','error')
        return redirect(url_for('home',_anchor='list'))
    if request.form.get('website'):
        abort(400)
    try:
        fields = address_fields()
    except ValueError as e:
        return render_template('address.html', title='One little thing…', error=str(e), values=request.form, mode='join'),400
    token = secrets.token_urlsafe(32)
    added=datetime.now(timezone.utc).isoformat()
    db().execute('INSERT INTO recipients (name,email,line1,line2,city,region,postal,country,future,preferred_member,year,token_hash,updated,added_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*fields.values(),int(settings()['year']),digest(token),added,added))
    db().commit()
    return redirect(url_for('joined',token=token))


@app.get('/joined/<token>')
def joined(token):
    person=db().execute('SELECT * FROM recipients WHERE token_hash=?',(digest(token),)).fetchone()
    if not person: abort(404)
    return render_template('joined.html', person=person, token=token)


@app.route('/manage/<token>',methods=['GET','POST'])
def manage(token):
    person=db().execute('SELECT * FROM recipients WHERE token_hash=?',(digest(token),)).fetchone()
    if not person: abort(404)
    if request.method=='POST':
        rate_limit('manage',30)
        if request.form.get('action')=='delete':
            db().execute('DELETE FROM recipients WHERE id=?',(person['id'],))
            db().commit()
            flash('Your address has been removed from our mailing list.')
            return redirect(url_for('home'))
        try:
            fields=address_fields()
        except ValueError as e:
            return render_template('address.html',title='Your spot on the list',values=request.form,error=str(e),mode='manage',token=token),400
        year=int(settings()['year']) if collection_open() else person['year']
        db().execute('UPDATE recipients SET name=?,email=?,line1=?,line2=?,city=?,region=?,postal=?,country=?,future=?,preferred_member=?,year=?,updated=? WHERE id=?',(*fields.values(),year,datetime.now(timezone.utc).isoformat(),person['id']))
        db().commit()
        flash('Your mailing details are saved. Thanks for keeping us in the loop!')
        return redirect(url_for('manage',token=token))
    return render_template('address.html',title='Your spot on the list',values=person,mode='manage',token=token)


@app.get('/media/<filename>')
def media(filename):
    if filename != 'christmas-2019-original.png' and not re.fullmatch(r'[a-f0-9]{32}\.jpg',filename): abort(404)
    return send_from_directory(DATA / 'uploads',filename,max_age=86400)


@app.route('/admin/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        rate_limit('login',10,900)
        user=db().execute('SELECT * FROM admins WHERE email=?',(request.form.get('email','').strip().lower(),)).fetchone()
        password=request.form.get('password','')
        if user and len(password)<=256 and check_password_hash(user['password'],password):
            session.clear()
            session['admin_id']=user['id']
            session['csrf']=secrets.token_urlsafe(32)
            session.permanent=True
            return redirect(url_for('dashboard'))
        flash('That email and password didn’t match. Please try again.','error')
    return render_template('login.html')


@app.post('/admin/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/setup/<token>',methods=['GET','POST'])
@app.route('/invite/<token>',methods=['GET','POST'])
def setup(token):
    initial=request.path.startswith('/setup/')
    rate_limit('setup',30,900)
    total=db().execute('SELECT count(*) FROM admins').fetchone()[0]
    invite=None
    if initial:
        expected=os.environ.get('SETUP_TOKEN','')
        if total or not expected or not secrets.compare_digest(token,expected): abort(404)
    else:
        invite=db().execute('SELECT * FROM invites WHERE token_hash=? AND used=0 AND created>?',(digest(token),int(time.time())-7*86400)).fetchone()
        if not invite or total>=6: abort(404)
    if request.method=='POST':
        name=request.form.get('name','').strip()
        email=request.form.get('email','').strip().lower()
        password=request.form.get('password','')
        if not name or len(name)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>200 or not 12<=len(password)<=256:
            flash('Add your name, a valid email, and a password with 12–256 characters.','error')
        else:
            try:
                db().execute('BEGIN IMMEDIATE')
                count=db().execute('SELECT count(*) FROM admins').fetchone()[0]
                if count>=6 or (initial and count): abort(404)
                if invite and db().execute('UPDATE invites SET used=1 WHERE id=? AND used=0',(invite['id'],)).rowcount!=1: abort(404)
                cursor=db().execute('INSERT INTO admins (name,email,password) VALUES (?,?,?)',(name,email,generate_password_hash(password)))
                db().commit()
                session.clear()
                session['admin_id']=cursor.lastrowid
                session['csrf']=secrets.token_urlsafe(32)
                session.permanent=True
                return redirect(url_for('dashboard'))
            except sqlite3.IntegrityError:
                db().rollback()
                flash('An admin already uses that email. Try signing in.','error')
    return render_template('setup.html',initial=initial)


@app.get('/admin')
@require_admin
def dashboard():
    if request.args.get('tab','addresses')=='addresses':
        return redirect(url_for('addresses'))
    year=int(settings()['year'])
    people=db().execute('SELECT * FROM recipients WHERE year=? OR future=1 ORDER BY updated DESC',(year,)).fetchall()
    return render_template('admin.html',people=people,newsletters=db().execute('SELECT * FROM newsletters ORDER BY year DESC').fetchall(),cards=db().execute('SELECT * FROM cards ORDER BY year DESC').fetchall(),members=db().execute('SELECT id,name,email FROM admins').fetchall(),total=db().execute('SELECT count(*) FROM recipients').fetchone()[0],tab=request.args.get('tab','addresses'))


@app.post('/admin/settings')
@require_admin
def update_settings():
    name=request.form.get('name','').strip()
    year=request.form.get('year','')
    deadline=request.form.get('deadline','')
    if not name or len(name)>80 or not year.isdigit() or not 2018<=int(year)<=2100: abort(400,'Check the group name and year.')
    if deadline:
        try: datetime.strptime(deadline,'%Y-%m-%d')
        except ValueError: abort(400,'Please use a valid deadline date.')
    for k,v in {'name':name,'year':year,'deadline':deadline,'open':'1' if request.form.get('open') else '0'}.items():
        db().execute('UPDATE settings SET value=? WHERE key=?',(v,k))
    db().commit()
    flash('Season settings saved.')
    return redirect(url_for('dashboard',tab='season'))


def store_image(file):
    if not file or not file.filename: return None
    try:
        with Image.open(file.stream) as im:
            if im.format not in ('JPEG','PNG','WEBP'): raise ValueError('Use JPG, PNG, or WebP images.')
            im=ImageOps.exif_transpose(im)
            im.thumbnail((3000,3000))
            if im.mode in ('RGBA','LA') or 'transparency' in im.info:
                rgba=im.convert('RGBA')
                canvas=Image.new('RGB',im.size,'white')
                canvas.paste(rgba,mask=rgba.getchannel('A'))
                im=canvas
            else: im=im.convert('RGB')
            filename=secrets.token_hex(16)+'.jpg'
            im.save(DATA/'uploads'/filename,'JPEG',quality=90)
            return filename
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise ValueError('We couldn’t read that image. Try a smaller JPG, PNG, or WebP file.')


def publish_newsletter(file, year, title, created_by=None):
    """Publish a PDF and inert page previews. Used by admin uploads and private imports."""
    if not 2018 <= int(year) <= 2100 or not title or len(title) > 100:
        raise ValueError('Choose a year from 2018 to 2100 and a title under 100 characters.')
    if db().execute('SELECT id FROM newsletters WHERE year=?', (year,)).fetchone():
        raise ValueError('There’s already a newsletter for that year.')
    raw = file.read(24 * 1024 * 1024 + 1)
    if len(raw) > 24 * 1024 * 1024 or not raw.startswith(b'%PDF-'):
        raise ValueError('Choose a PDF smaller than 24 MB.')
    filenames, pages = [], []
    pdf_name = secrets.token_hex(16) + '.pdf'
    try:
        # PDFium is not thread-safe. Render bounded-size pages without PDF actions/scripts.
        with PDF_LOCK, pdfium.PdfDocument(raw) as document:
            if not 1 <= len(document) <= 20:
                raise ValueError('Newsletters can have 1 to 20 pages.')
            for index in range(len(document)):
                page = document[index]
                try:
                    width, height = page.get_size()
                    if min(width, height) <= 0 or max(width, height) / min(width, height) > 10:
                        raise ValueError('This PDF has an unsupported page size.')
                    filename = secrets.token_hex(16) + '.jpg'
                    filenames.append(filename)
                    bitmap = page.render(scale=2200 / max(width, height))
                    try:
                        bitmap.to_pil().convert('RGB').save(DATA / 'uploads' / filename, 'JPEG', quality=92)
                    finally:
                        bitmap.close()
                    textpage = page.get_textpage()
                    try:
                        text = textpage.get_text_range()
                    finally:
                        textpage.close()
                    pages.append({'image':filename, 'text':text})
                finally:
                    page.close()
        (DATA / 'newsletters' / pdf_name).write_bytes(raw)
        db().execute('INSERT INTO newsletters (year,title,pdf,pages,created_by,created) VALUES (?,?,?,?,?,?)',
                     (year,title,pdf_name,json.dumps(pages),created_by,datetime.now(timezone.utc).isoformat()))
        db().commit()
    except Exception as error:
        db().rollback()
        for filename in filenames: (DATA / 'uploads' / filename).unlink(missing_ok=True)
        (DATA / 'newsletters' / pdf_name).unlink(missing_ok=True)
        if isinstance(error, ValueError): raise
        if isinstance(error, (pdfium.PdfiumError, sqlite3.IntegrityError)):
            raise ValueError('We couldn’t import this PDF. Check that it opens without a password and that this year is not already in the archive.') from error
        raise


@app.get('/newsletters/<int:year>')
def newsletter(year):
    entry = db().execute('SELECT * FROM newsletters WHERE year=?', (year,)).fetchone()
    if not entry: abort(404)
    return render_template('newsletter.html', newsletter=entry, pages=json.loads(entry['pages']))


@app.get('/newsletters/<int:year>/download')
def newsletter_download(year):
    entry = db().execute('SELECT * FROM newsletters WHERE year=?', (year,)).fetchone()
    if not entry: abort(404)
    response = send_from_directory(DATA / 'newsletters', entry['pdf'], as_attachment=True,
                                   download_name=f'haus-of-femanon-newsletter-{year}.pdf', mimetype='application/pdf')
    return response


@app.post('/admin/newsletters')
@require_admin
def upload_newsletter():
    try:
        year = request.form.get('year', '')
        if not year.isdigit(): raise ValueError('Enter a valid year.')
        file = request.files.get('newsletter')
        if not file or not file.filename: raise ValueError('Choose a newsletter PDF.')
        publish_newsletter(file.stream, int(year), request.form.get('title','').strip(), session['admin_id'])
        flash('Your newsletter is in the archive.')
    except ValueError as error:
        flash(str(error), 'error')
    return redirect(url_for('dashboard', tab='newsletters'))


@app.post('/admin/newsletters/<int:newsletter_id>/delete')
@require_admin
def delete_newsletter(newsletter_id):
    entry = db().execute('SELECT * FROM newsletters WHERE id=?', (newsletter_id,)).fetchone()
    if not entry: abort(404)
    db().execute('DELETE FROM newsletters WHERE id=?', (newsletter_id,))
    db().commit()
    for page in json.loads(entry['pages']): (DATA / 'uploads' / page['image']).unlink(missing_ok=True)
    (DATA / 'newsletters' / entry['pdf']).unlink(missing_ok=True)
    flash('Newsletter removed from the archive.')
    return redirect(url_for('dashboard', tab='newsletters'))


@app.post('/admin/cards')
@require_admin
def upload_card():
    year=request.form.get('year','')
    title=request.form.get('title','').strip()
    caption=request.form.get('caption','').strip()
    front=back=None
    try:
        if not year.isdigit() or not 2018<=int(year)<=2100 or not title or len(title)>100 or len(caption)>2000:
            raise ValueError('Add a year from 2018 onwards, a title under 100 characters, and a caption under 2,000 characters.')
        front=store_image(request.files.get('front'))
        if not front: raise ValueError('Choose the front of your card to upload.')
        back=store_image(request.files.get('back'))
        db().execute('INSERT INTO cards (year,title,caption,front,back,created_by,created) VALUES (?,?,?,?,?,?,?)',(int(year),title,caption,front,back,session['admin_id'],datetime.now(timezone.utc).isoformat()))
        db().commit()
        flash('Your card is in the archive. Merry Christmas!')
    except (ValueError,sqlite3.IntegrityError) as e:
        db().rollback()
        for filename in [front,back]:
            if filename: (DATA/'uploads'/filename).unlink(missing_ok=True)
        flash('There’s already a card for that year. Delete it before uploading a replacement.' if isinstance(e,sqlite3.IntegrityError) else str(e),'error')
    return redirect(url_for('dashboard',tab='cards'))


@app.post('/admin/cards/<int:card_id>/delete')
@require_admin
def delete_card(card_id):
    card=db().execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
    if not card: abort(404)
    db().execute('DELETE FROM cards WHERE id=?',(card_id,))
    db().commit()
    for filename in [card['front'],card['back']]:
        if filename: (DATA/'uploads'/filename).unlink(missing_ok=True)
    flash('Card removed from the archive.')
    return redirect(url_for('dashboard',tab='cards'))


@app.post('/admin/recipients/<int:person_id>/delete')
@require_admin
def delete_person(person_id):
    db().execute('DELETE FROM recipients WHERE id=?',(person_id,))
    db().commit()
    flash('Address removed.')
    return redirect(url_for('dashboard'))


@app.get('/admin/export')
@require_admin
def export():
    year=int(settings()['year'])
    rows=(db().execute('SELECT * FROM recipients ORDER BY name').fetchall() if request.args.get('scope')=='all' else db().execute('SELECT * FROM recipients WHERE year=? OR future=1 ORDER BY name',(year,)).fetchall())
    out=io.StringIO()
    writer=csv.writer(out)
    fields=['name','email','line1','line2','city','region','postal','country','preferred_member','connection','notes','on_hold','year','future','added_at','updated']
    writer.writerow(fields)
    for row in rows:
        writer.writerow([("'"+str(row[k])) if str(row[k]).lstrip().startswith(('=','+','-','@')) else row[k] for k in fields])
    return send_file(io.BytesIO(('\ufeff'+out.getvalue()).encode()),mimetype='text/csv',as_attachment=True,download_name=f'haus-of-femanon-mailing-list-{year}.csv')


@app.post('/admin/invites')
@require_admin
def create_invite():
    if db().execute('SELECT count(*) FROM admins').fetchone()[0]>=6:
        flash('All six admin spots are filled.','error')
        return redirect(url_for('dashboard',tab='team'))
    token=secrets.token_urlsafe(32)
    db().execute('INSERT INTO invites (token_hash,created) VALUES (?,?)',(digest(token),int(time.time())))
    db().commit()
    return render_template('invite.html',link=url_for('setup',token=token,_external=True))


@app.post('/admin/password')
@require_admin
def password():
    user=db().execute('SELECT * FROM admins WHERE id=?',(session['admin_id'],)).fetchone()
    new=request.form.get('password','')
    current=request.form.get('current','')
    if len(current)<=256 and check_password_hash(user['password'],current) and 12<=len(new)<=256:
        db().execute('UPDATE admins SET password=? WHERE id=?',(generate_password_hash(new),user['id']))
        db().commit()
        flash('Password updated.')
    else: flash('Check your current password and use at least 12 characters for the new one.','error')
    return redirect(url_for('dashboard',tab='team'))


@app.get('/healthz')
def health():
    db().execute('SELECT 1')
    return {'status':'ok'}


@app.get('/robots.txt')
def robots():
    return 'User-agent: *\nDisallow: /admin\nDisallow: /manage/\nDisallow: /joined/\nDisallow: /invite/\nDisallow: /setup/\n',200,{'Content-Type':'text/plain'}


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(429)
def error_page(error):
    messages={404:'This page may have moved, or this private link is no longer valid.',413:'That upload is a little too big. Please keep each upload under 24 MB.'}
    return render_template('error.html',code=error.code,message=messages.get(error.code,error.description)),error.code


from mailing import register_mailing
register_mailing(app, db, require_admin, settings, digest, HAUS_MEMBERS, PDF_LOCK)


if __name__=='__main__':
    app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))
