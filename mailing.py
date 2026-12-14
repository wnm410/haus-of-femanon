"""Private mailing-list tools. Public signup never discloses matching records."""
import csv
import hashlib
import io
import json
import re
import secrets
import time
import unicodedata
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from difflib import SequenceMatcher
from flask import abort, flash, redirect, render_template, request, send_file, session, url_for
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth, registerFont
from reportlab.pdfbase.ttfonts import TTFont
import reportlab
from pathlib import Path
registerFont(TTFont('LabelSans', str(Path(reportlab.__file__).parent / 'fonts' / 'Vera.ttf')))
from reportlab.lib.utils import simpleSplit
from reportlab.lib.colors import HexColor
import pypdfium2 as pdfium
registerFont(TTFont('LabelBold', str(Path(reportlab.__file__).parent / 'fonts' / 'VeraBd.ttf')))

LABEL_FONTS = {'sans': ('Clean sans', 'LabelSans'), 'serif': ('Classic serif', 'Times-Roman'), 'italic': ('Elegant italic', 'Times-Italic'), 'bold': ('Bold sans', 'LabelBold'), 'typewriter': ('Typewriter', 'Courier')}
LABEL_COLORS = {'black': ('Black', '#111111'), 'green': ('Evergreen', '#18543b'), 'red': ('Cranberry', '#922c3a'), 'navy': ('Navy', '#193b66')}
LABEL_ALIGNMENTS = {'left': 'Left', 'center': 'Center', 'right': 'Right'}
LABEL_BORDERS = {'none': 'No border', 'line': 'Fine line', 'double': 'Double frame', 'dotted': 'Dotted'}
PREVIEW_PERSON = dict(id='preview', name='Alex & Jordan Example', line1='123 Holly Lane', line2='Apartment 4', city='Brooklyn', region='NY', postal='11201', country='United States')

FIELDS = ['name','email','line1','line2','city','region','postal','country','preferred_member','connection','notes']
LABELS = {
    '5160': dict(name='Avery 5160 / 8160 — 30 labels (1 × 2⅝ in)', cols=3, rows=10, width=189, height=72, left=13.5, top=36, gap=9),
    '5161': dict(name='Avery 5161 / 8161 — 20 labels (1 × 4 in)', cols=2, rows=10, width=288, height=72, left=11.25, top=36, gap=13.5),
    '5163': dict(name='Avery 5163 / 8163 — 10 labels (2 × 4 in)', cols=2, rows=5, width=288, height=144, left=11.25, top=36, gap=13.5),
}


def normalize(value):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD',value or '').encode('ascii','ignore').decode().lower())


def missing(person):
    required=['name','line1','city','country']
    if normalize(person['country']) in ('unitedstates','usa','us'): required += ['region','postal']
    return [k for k in required if not person[k].strip()]


def fingerprint(person):
    return hashlib.sha256(json.dumps([person[k] for k in ['name','email','line1','line2','city','region','postal','country']],ensure_ascii=False).encode()).hexdigest()


def parse_address_date(value):
    if not value: return None
    try:
        date=datetime.fromisoformat(value)
        return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date
    except (ValueError,TypeError): return None


def display_address_date(value):
    date=parse_address_date(value)
    if date and len(value)==10: return date.strftime('%b %d, %Y')
    return date.astimezone(ZoneInfo('America/Chicago')).strftime('%b %d, %Y at %I:%M:%S %p %Z') if date else 'Not recorded'


def newer_record(a,b,key):
    left,right=parse_address_date(a.get(key)),parse_address_date(b.get(key))
    if left is None or right is None: return None
    if len(a.get(key))==10 or len(b.get(key))==10:
        left=left.date() if len(a.get(key))==10 else left.astimezone(ZoneInfo('America/Chicago')).date()
        right=right.date() if len(b.get(key))==10 else right.astimezone(ZoneInfo('America/Chicago')).date()
    if left==right: return None
    return a['id'] if left>right else b['id']


def possible_duplicates(people, dismissed=()):
    dismissed=set(dismissed); pairs=[]
    people=[p for p in people if not p.get('on_hold',0)]
    for i,a in enumerate(people):
        for b in people[i+1:]:
            na,nb=normalize(a['name']),normalize(b['name'])
            same_email=bool(a['email'] and a['email'].lower()==b['email'].lower())
            same_address=bool(normalize(a['line1']) and normalize(a['line1'])==normalize(b['line1']) and normalize(a['postal'])==normalize(b['postal']) and normalize(a['city'])==normalize(b['city']) and normalize(a['line2'])==normalize(b['line2']))
            similar_name=bool(na and nb and (na==nb or (min(len(na),len(nb))>=6 and SequenceMatcher(None,na,nb).ratio()>=.88)))
            if not (same_email or same_address or similar_name): continue
            key=hashlib.sha256('|'.join(sorted([str(a['id'])+fingerprint(a),str(b['id'])+fingerprint(b)])).encode()).hexdigest()
            if key not in dismissed:
                reasons=[reason for yes,reason in [(same_email,'Same email'),(same_address,'Same mailing address'),(similar_name,'Similar name')] if yes]
                pairs.append(dict(a=a,b=b,key=key,reasons=', '.join(reasons),newest_added=newer_record(a,b,'added_at'),newest_updated=newer_record(a,b,'updated')))
    return pairs


def label_lines(person):
    locality=person['city'] + (', '+person['region'] if person['region'] else '') + (' '+person['postal'] if person['postal'] else '')
    lines=[person['name'],person['line1'],person['line2'],locality]
    if normalize(person['country']) not in ('unitedstates','usa','us'): lines.append(person['country'])
    return [line for line in lines if line]


def label_style(source):
    values={key:source.get(key,default) for key,default in [('font','sans'),('color','black'),('border','none'),('alignment','left')]}
    if values['font'] not in LABEL_FONTS or values['color'] not in LABEL_COLORS or values['border'] not in LABEL_BORDERS or values['alignment'] not in LABEL_ALIGNMENTS:
        raise ValueError('Choose a font, color, border, and alignment from the available options.')
    return values


def draw_label(c, person, layout, x, top, font='sans', color='black', border='none', alignment='left'):
    style=label_style(dict(font=font,color=color,border=border,alignment=alignment))
    face=LABEL_FONTS[style['font']][1]; ink=HexColor(LABEL_COLORS[style['color']][1])
    width,height=layout['width']-18,layout['height']-14
    for size in [10,9.5,9,8.5,8,7.5,7]:
        lines=[]
        for value in label_lines(person): lines.extend(simpleSplit(value,face,size,width))
        if len(lines)*size*1.12<=height and all(stringWidth(line,face,size)<=width for line in lines): break
    else:
        raise ValueError(f'Address #{person["id"]} is too long for this label size. Edit it or choose a larger label.')
    c.saveState(); c.setFillColor(ink); c.setStrokeColor(ink); c.setLineWidth(.5)
    if border!='none':
        if border=='dotted': c.setDash(1,2)
        c.rect(x+3,top-layout['height']+3,layout['width']-6,layout['height']-6,stroke=1,fill=0)
        if border=='double': c.rect(x+5,top-layout['height']+5,layout['width']-10,layout['height']-10,stroke=1,fill=0)
    c.setFont(face,size)
    for n,line in enumerate(lines):
        y=top-7-size-n*size*1.12
        if alignment=='center': c.drawCentredString(x+layout['width']/2,y,line)
        elif alignment=='right': c.drawRightString(x+layout['width']-9,y,line)
        else: c.drawString(x+9,y,line)
    c.restoreState()


def label_pdf(people, layout, start=0, font='sans', color='black', border='none', alignment='left'):
    label_style(dict(font=font,color=color,border=border,alignment=alignment))
    out=io.BytesIO(); c=canvas.Canvas(out,pagesize=(612,792)); c.setTitle('Haus of Femanon address labels')
    count=layout['cols']*layout['rows']
    for index,person in enumerate(people,start):
        slot=index%count
        if index>start and slot==0: c.showPage()
        col,row=slot%layout['cols'],slot//layout['cols']
        draw_label(c,person,layout,layout['left']+col*(layout['width']+layout['gap']),792-layout['top']-row*layout['height'],font,color,border,alignment)
    c.save(); out.seek(0); return out


def preview_pdf(layout, **style):
    out=io.BytesIO(); c=canvas.Canvas(out,pagesize=(layout['width'],layout['height']))
    draw_label(c,PREVIEW_PERSON,layout,0,layout['height'],**style)
    c.save(); out.seek(0); return out


def backfill_added_dates(connection):
    connection.execute("UPDATE recipients SET added_at='2026-12-12' WHERE added_at IS NULL OR trim(added_at)=''")


def register_mailing(app, db, require_admin, settings, digest, members, pdf_lock):
    app.add_template_filter(display_address_date,'address_date')
    with app.app_context():
        db().execute('BEGIN IMMEDIATE')
        columns={r['name'] for r in db().execute('PRAGMA table_info(recipients)')}
        for name,definition in [('connection',"TEXT NOT NULL DEFAULT ''"),('notes',"TEXT NOT NULL DEFAULT ''"),('on_hold','INTEGER NOT NULL DEFAULT 0'),('import_key','TEXT'),('added_at','TEXT')]:
            if name not in columns: db().execute(f'ALTER TABLE recipients ADD COLUMN {name} {definition}')
        backfill_added_dates(db())
        db().execute('CREATE UNIQUE INDEX IF NOT EXISTS recipients_import_key ON recipients(import_key)')
        db().execute('CREATE TABLE IF NOT EXISTS import_batches (id TEXT PRIMARY KEY, admin_id INTEGER NOT NULL, rows TEXT NOT NULL, skipped INTEGER NOT NULL, created INTEGER NOT NULL)')
        db().execute('CREATE TABLE IF NOT EXISTS duplicate_reviews (pair_key TEXT PRIMARY KEY, admin_id INTEGER NOT NULL, reviewed TEXT NOT NULL)')
        db().commit()

    def all_people():
        return [dict(r) for r in db().execute('SELECT * FROM recipients ORDER BY name COLLATE NOCASE,id')]

    def duplicates(people):
        return possible_duplicates(people,[r[0] for r in db().execute('SELECT pair_key FROM duplicate_reviews')])

    @app.get('/admin/addresses')
    @require_admin
    def addresses():
        people=all_people(); pairs=duplicates(people)
        flagged={p[k]['id'] for p in pairs for k in ('a','b')}
        scope=request.args.get('scope','all'); member=request.args.get('member',''); query=request.args.get('q','').strip().lower()
        year=int(settings()['year'])
        if scope=='current': people=[p for p in people if p['year']==year or p['future']]
        if scope=='incomplete': people=[p for p in people if missing(p)]
        if scope=='held': people=[p for p in people if p['on_hold']]
        if member: people=[p for p in people if p['preferred_member']==member]
        if query: people=[p for p in people if query in ' '.join(str(p[k]) for k in FIELDS).lower()]
        return render_template('addresses.html',people=people,flagged=flagged,pairs=pairs,missing=missing,scope=scope,member=member,query=query,total=db().execute('SELECT count(*) FROM recipients').fetchone()[0])

    @app.route('/admin/addresses/<int:person_id>/edit',methods=['GET','POST'])
    @require_admin
    def edit_address(person_id):
        person=db().execute('SELECT * FROM recipients WHERE id=?',(person_id,)).fetchone()
        if not person: abort(404)
        values=dict(person); error=None
        if request.method=='POST':
            values.update({k:request.form.get(k,'').strip() for k in FIELDS})
            values.update(future=int(request.form.get('future')=='yes'),on_hold=int(request.form.get('on_hold')=='yes'))
            try:
                values['year']=int(request.form.get('year',''))
                if not 2018<=values['year']<=2100: raise ValueError('Choose a year from 2018 to 2100.')
                if not values['name']: raise ValueError('A name is required.')
                if any(len(values[k])>(2000 if k=='notes' else 200) for k in FIELDS): raise ValueError('One of the fields is too long.')
                if values['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',values['email']): raise ValueError('Please check the email address, or leave it blank.')
                if values['preferred_member'] and values['preferred_member'] not in members: raise ValueError('Choose a Haus member from the list.')
                keys=FIELDS+['future','on_hold','year']
                db().execute('UPDATE recipients SET '+','.join(k+'=?' for k in keys)+',updated=? WHERE id=?',(*[values[k] for k in keys],datetime.now(timezone.utc).isoformat(),person_id))
                db().commit(); flash('Address saved.'); return redirect(url_for('addresses'))
            except ValueError as e: error=str(e)
        return render_template('edit_address.html',values=values,error=error,missing=missing(values)),400 if error else 200

    @app.get('/admin/duplicates')
    @require_admin
    def duplicate_review():
        return render_template('duplicates.html',pairs=duplicates(all_people()))

    @app.post('/admin/duplicates/review')
    @require_admin
    def dismiss_duplicate():
        key=request.form.get('pair_key','')
        if key not in {p['key'] for p in duplicates(all_people())}: abort(400)
        db().execute('INSERT OR IGNORE INTO duplicate_reviews VALUES (?,?,?)',(key,session['admin_id'],datetime.now(timezone.utc).isoformat())); db().commit()
        flash('Marked as separate recipients. Both may be printed unless held or incomplete.')
        return redirect(url_for('duplicate_review'))

    @app.post('/admin/import/include-future')
    @require_admin
    def include_imported_future():
        count=db().execute('UPDATE recipients SET future=1,updated=? WHERE import_key IS NOT NULL AND future=0', (datetime.now(timezone.utc).isoformat(),)).rowcount
        db().commit()
        flash(f'{count} imported recipients now included in every future Christmas list.')
        return redirect(url_for('addresses'))

    @app.route('/admin/import',methods=['GET','POST'])
    @require_admin
    def import_addresses():
        error=None; batch=None
        if request.method=='POST':
            file=request.files.get('csv')
            try:
                if not file: raise ValueError('Choose a CSV file.')
                raw=file.read(4*1024*1024+1)
                if len(raw)>4*1024*1024: raise ValueError('CSV files must be under 4 MB.')
                reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
                if not reader.fieldnames or not {'name','line1','city','postal'}.issubset(reader.fieldnames): raise ValueError('Use the CSV column names shown below.')
                rows=[]; skipped=0
                for original in reader:
                    if len(rows)>=5000: raise ValueError('Import at most 5,000 addresses at a time.')
                    if any('EXTRA' in str(v).upper() for v in original.values()): skipped+=1; continue
                    row={k:(original.get(k) or '').strip() for k in FIELDS}
                    if not row['name']: raise ValueError('Each row needs a name.')
                    if any(len(row[k])>(2000 if k=='notes' else 200) for k in FIELDS): raise ValueError('A CSV field is too long.')
                    if row['preferred_member'] and row['preferred_member'] not in members: raise ValueError('Unknown Haus member in CSV.')
                    if 'country' not in reader.fieldnames: row['country']='United States'
                    row['import_key']=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest()
                    rows.append(row)
                if not rows: raise ValueError('No addresses found to import.')
                batch=secrets.token_urlsafe(24)
                db().execute('DELETE FROM import_batches WHERE created<?',(int(time.time())-3600,))
                db().execute('INSERT INTO import_batches VALUES (?,?,?,?,?)',(batch,session['admin_id'],json.dumps(rows),skipped,int(time.time())))
                db().commit()
                return redirect(url_for('import_preview',batch_id=batch))
            except (ValueError,UnicodeError,csv.Error) as e: error=str(e)
        return render_template('import_addresses.html',error=error,fields=FIELDS),400 if error else 200

    def get_batch(batch_id):
        batch=db().execute('SELECT * FROM import_batches WHERE id=? AND admin_id=? AND created>?',(batch_id,session['admin_id'],int(time.time())-3600)).fetchone()
        if not batch: abort(404)
        return batch

    @app.get('/admin/import/<batch_id>')
    @require_admin
    def import_preview(batch_id):
        batch=get_batch(batch_id); rows=json.loads(batch['rows'])
        known={r[0] for r in db().execute('SELECT import_key FROM recipients WHERE import_key IS NOT NULL')}
        return render_template('import_preview.html',batch=batch,rows=rows,incomplete=sum(bool(missing(r)) for r in rows),already=sum(r['import_key'] in known for r in rows))

    @app.post('/admin/import/<batch_id>/confirm')
    @require_admin
    def confirm_import(batch_id):
        batch=get_batch(batch_id); count=0
        added=datetime.now(timezone.utc).isoformat()
        for row in json.loads(batch['rows']):
            keys=FIELDS+['import_key','future','year','token_hash','updated','added_at']
            values=[row[k] for k in FIELDS]+[row['import_key'],0,int(settings()['year']),digest(secrets.token_urlsafe(32)),added,added]
            count+=db().execute('INSERT OR IGNORE INTO recipients ('+','.join(keys)+') VALUES ('+','.join('?' for _ in keys)+')',values).rowcount
        db().execute('DELETE FROM import_batches WHERE id=?',(batch_id,)); db().commit()
        flash(f'Imported {count} addresses. Existing imported rows were skipped.'); return redirect(url_for('addresses'))

    @app.route('/admin/labels',methods=['GET','POST'])
    @require_admin
    def labels():
        people=all_people(); pairs=duplicates(people); flagged={p[k]['id'] for p in pairs for k in ('a','b')}
        source=request.form if request.method=='POST' else request.args
        scope=source.get('scope','current'); member=source.get('member',''); layout_id=source.get('layout','5160')
        if scope not in ('current','all') or (member and member not in members) or layout_id not in LABELS: abort(400)
        year=int(settings()['year'])
        candidates=[p for p in people if (scope=='all' or p['year']==year or p['future']) and (not member or p['preferred_member']==member)]
        eligible=[p for p in candidates if not missing(p) and not p['on_hold'] and p['id'] not in flagged]
        error=None; start=0
        try: style=label_style(source)
        except ValueError: abort(400)
        if request.method=='POST':
            try:
                start=int(source.get('start','1'))-1
                if not 0<=start<LABELS[layout_id]['cols']*LABELS[layout_id]['rows']: raise ValueError('Starting position must be on the first sheet.')
                if not eligible: raise ValueError('No printable addresses match. Review missing addresses, holds, and possible duplicates.')
                pdf=label_pdf(eligible,LABELS[layout_id],start,**style)
                return send_file(pdf,mimetype='application/pdf',as_attachment=True,download_name=f'haus-address-labels-{layout_id}.pdf')
            except ValueError as e: error=str(e)
        return render_template('labels.html',fonts=LABEL_FONTS,colors=LABEL_COLORS,borders=LABEL_BORDERS,alignments=LABEL_ALIGNMENTS,style=style,layouts=LABELS,layout_id=layout_id,member=member,scope=scope,start=start+1,eligible=len(eligible),excluded=len(candidates)-len(eligible),error=error),400 if error else 200

    @app.get('/admin/labels/preview')
    @require_admin
    def label_preview():
        layout=LABELS.get(request.args.get('layout','5160'))
        if not layout: abort(400)
        try: style=label_style(request.args)
        except ValueError: abort(400)
        raw=preview_pdf(layout,**style).getvalue()
        with pdf_lock:
            doc=pdfium.PdfDocument(raw)
            try:
                page=doc[0]; bitmap=page.render(scale=3)
                try:
                    out=io.BytesIO(); bitmap.to_pil().save(out,format='PNG')
                finally: bitmap.close(); page.close()
            finally: doc.close()
        out.seek(0)
        return send_file(out,mimetype='image/png')
