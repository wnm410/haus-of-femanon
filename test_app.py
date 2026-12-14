import io, os, re, tempfile
os.environ['DATA_DIR']=tempfile.mkdtemp(prefix='haus-tests-')
os.environ['SECRET_KEY']='test-secret'
os.environ['SETUP_TOKEN']='test-setup-token'
from app import app, db, DATA
from PIL import Image
import pytest

@pytest.fixture(autouse=True)
def clean():
    app.config['TESTING']=True
    with app.app_context():
        for table in ['import_batches','duplicate_reviews','newsletters','cards','admins','invites','recipients','limits']: db().execute(f'DELETE FROM {table}')
        for key,value in {'open':'1','year':'2026','deadline':''}.items(): db().execute('UPDATE settings SET value=? WHERE key=?',(value,key))
        db().commit()

def csrf(c):
    c.get('/')
    with c.session_transaction() as s: return s['csrf']
def post(c,path,data=None,**kw): return c.post(path,data={'csrf':csrf(c),**(data or {})},**kw)
def admin(c): return post(c,'/setup/test-setup-token',{'name':'Test Admin','email':'admin@example.test','password':'a-long-test-password'})
def address(**kw): return dict(name='Test Household',email='test@example.test',line1='123 Test Street',line2='',city='Test City',region='IL',postal='01234',country='United States',**kw)
def image():
    out=io.BytesIO(); Image.new('RGB',(100,150),'green').save(out,'PNG'); out.seek(0); return out,'card.png'

def test_public_and_protected_pages():
    c=app.test_client()
    for page in ['/','/admin/login','/healthz','/robots.txt']: assert c.get(page).status_code==200
    for page in ['/admin','/admin/export']: assert c.get(page).status_code==302
    assert c.post('/join',data=address()).status_code==400
    assert c.get('/media/../../app.py').status_code==404
    assert c.get('/').headers['Content-Security-Policy']

def test_signup_update_delete_and_no_email_takeover():
    c=app.test_client(); r=post(c,'/join',address(future='yes')); assert r.status_code==302
    token=r.location.rsplit('/',1)[-1]
    assert b'Christmas mail?' in c.get(r.location).data
    assert b'123 Test Street' in c.get('/manage/'+token).data
    second=post(c,'/join',address()); assert second.location!=r.location
    changed=address(); changed['line1']='456 New Street'
    assert post(c,'/manage/'+token,changed).status_code==302
    assert b'456 New Street' in c.get('/manage/'+token).data
    assert b'123 Test Street' in c.get(second.location.replace('/joined/','/manage/')).data
    assert post(c,'/manage/'+token,{'action':'delete'}).status_code==302
    assert c.get('/manage/'+token).status_code==404

def test_setup_invite_limit_login_logout():
    c=app.test_client(); assert admin(c).status_code==302
    assert c.get('/setup/test-setup-token').status_code==404
    for i in range(5):
        r=post(c,'/admin/invites'); link=re.search(rb'value="(http[^\"]+/invite/[^\"]+)"',r.data).group(1).decode()
        newcomer=app.test_client()
        assert post(newcomer,link,{'name':f'Member {i}','email':f'member{i}@example.test','password':'another-long-password'}).status_code==302
        assert newcomer.get(link).status_code==404
    assert b'All six admin spots' in post(c,'/admin/invites',follow_redirects=True).data
    assert post(c,'/admin/logout').status_code==302
    assert c.get('/admin').status_code==302
    assert post(c,'/admin/login',{'email':'admin@example.test','password':'wrong'}).status_code==200
    assert post(c,'/admin/login',{'email':'admin@example.test','password':'a-long-test-password'}).status_code==302

def test_upload_view_duplicate_and_delete():
    c=app.test_client(); admin(c)
    assert post(c,'/admin/cards',{'year':'2018','title':'First Christmas','caption':'Our first card','front':image(),'back':image()}).status_code==302
    with app.app_context(): card=dict(db().execute('SELECT * FROM cards').fetchone())
    public=app.test_client(); assert b'First Christmas' in public.get('/').data
    assert public.get('/media/'+card['front']).status_code==200
    assert public.get('/media/'+card['back']).status_code==200
    assert public.post('/admin/cards',data={'csrf':csrf(public),'year':'2019','title':'Nope','front':image()}).status_code==302
    assert b'already a card' in post(c,'/admin/cards',{'year':'2018','title':'Duplicate','front':image()},follow_redirects=True).data
    assert b'read that image' in post(c,'/admin/cards',{'year':'2019','title':'Bad','front':(io.BytesIO(b'<svg/>'),'bad.svg')},follow_redirects=True).data
    assert post(c,f'/admin/cards/{card["id"]}/delete').status_code==302
    assert not (DATA/'uploads'/card['front']).exists()

def test_season_consent_export_and_validation():
    public=app.test_client(); assert post(public,'/join',address()).status_code==302
    assert post(public,'/join',address(future='yes')).status_code==302
    invalid=address(); invalid['email']='bad'; assert post(public,'/join',invalid).status_code==400
    c=app.test_client(); admin(c); assert c.get('/admin/export').data.count(b'Test Household')==2
    post(c,'/admin/settings',{'name':'haus of femanon','year':'2027','open':'on','deadline':''})
    assert c.get('/admin/export').data.count(b'Test Household')==1
    post(c,'/admin/settings',{'name':'haus of femanon','year':'2027','deadline':''})
    assert b'Envelopes sealed.' in public.get('/').data
    post(public,'/join',address())
    with app.app_context(): assert db().execute('SELECT count(*) FROM recipients').fetchone()[0]==2
    for tab in ['addresses','cards','team','season']: assert c.get('/admin?tab='+tab,follow_redirects=True).status_code==200

def test_rate_limit_and_csv_safety():
    c=app.test_client()
    for _ in range(10): post(c,'/admin/login',{'email':'a@example.test','password':'no'})
    assert post(c,'/admin/login',{'email':'a@example.test','password':'no'}).status_code==429
    with app.app_context(): db().execute('DELETE FROM limits'); db().commit()
    admin(c); payload=address(); payload['name']='=1+1'; post(c,'/join',payload)
    assert b"'=1+1" in c.get('/admin/export').data


def newsletter_pdf():
    out=io.BytesIO()
    Image.new('RGB',(200,300),'white').save(out,'PDF',save_all=True,append_images=[Image.new('RGB',(200,300),'blue')])
    return out.getvalue()


def test_newsletter_upload_read_download_and_delete():
    c=app.test_client(); admin(c)
    raw=newsletter_pdf()
    r=post(c,'/admin/newsletters',{'year':'2024','title':'The 2024 news','newsletter':(io.BytesIO(raw),'news.pdf')})
    assert r.status_code==302
    public=app.test_client()
    assert b'The 2024 news' in public.get('/').data
    page=public.get('/newsletters/2024'); assert page.status_code==200
    assert b'Page 2' in page.data and b'Download the original PDF' in page.data
    download=public.get('/newsletters/2024/download')
    assert download.data==raw and 'attachment;' in download.headers['Content-Disposition']
    assert download.mimetype=='application/pdf'
    import json
    with app.app_context(): entry=dict(db().execute('SELECT * FROM newsletters').fetchone())
    images=json.loads(entry['pages'])
    assert len(images)==2
    for page in images: assert public.get('/media/'+page['image']).status_code==200
    assert b'already a newsletter' in post(c,'/admin/newsletters',{'year':'2024','title':'Duplicate','newsletter':(io.BytesIO(raw),'dup.pdf')},follow_redirects=True).data
    assert post(public,'/admin/newsletters',{'year':'2023','title':'No','newsletter':(io.BytesIO(raw),'news.pdf')}).location.endswith('/admin/login')
    assert post(c,f'/admin/newsletters/{entry["id"]}/delete').status_code==302
    assert public.get('/newsletters/2024').status_code==404
    assert public.get('/newsletters/2024/download').status_code==404
    assert not (DATA/'newsletters'/entry['pdf']).exists()
    assert all(not (DATA/'uploads'/page['image']).exists() for page in images)


def test_newsletter_rejects_invalid_files_and_years():
    c=app.test_client(); admin(c)
    for raw in [b'<script>bad</script>',b'%PDF-broken']:
        r=post(c,'/admin/newsletters',{'year':'2024','title':'Bad PDF','newsletter':(io.BytesIO(raw),'news.pdf')},follow_redirects=True)
        assert r.status_code==200
    assert b'year from' in post(c,'/admin/newsletters',{'year':'1900','title':'Bad year','newsletter':(io.BytesIO(newsletter_pdf()),'news.pdf')},follow_redirects=True).data
    with app.app_context(): assert db().execute('SELECT count(*) FROM newsletters').fetchone()[0]==0


def test_sender_preference_saved_editable_validated_and_exported():
    c = app.test_client()
    result = post(c, '/join', address(preferred_member='Mac'))
    assert result.status_code == 302
    token = result.location.rsplit('/', 1)[-1]
    assert b'<b>Card from:</b> Mac' in c.get(result.location).data
    assert b'value="Mac" selected' in c.get('/manage/' + token).data
    assert post(c, '/manage/' + token, address(preferred_member='Muffy')).status_code == 302
    assert b'value="Muffy" selected' in c.get('/manage/' + token).data
    assert post(c, '/manage/' + token, address(preferred_member='Unknown')).status_code == 400
    assert b'value="Muffy" selected' in c.get('/manage/' + token).data
    assert post(c, '/join', address(preferred_member='Unknown')).status_code == 400
    staff = app.test_client()
    admin(staff)
    assert b'<td>Muffy</td>' in staff.get('/admin',follow_redirects=True).data
    import csv
    rows = list(csv.DictReader(io.StringIO(staff.get('/admin/export').data.decode('utf-8-sig'))))
    assert len(rows) == 1 and rows[0]['preferred_member'] == 'Muffy'
    assert post(c, '/manage/' + token, address(preferred_member='')).status_code == 302
    with app.app_context():
        assert db().execute('SELECT preferred_member FROM recipients').fetchone()[0] == ''


def csv_upload(rows):
    import csv
    from mailing import FIELDS
    out=io.StringIO(); w=csv.DictWriter(out,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    return io.BytesIO(out.getvalue().encode('utf-8-sig')),'addresses.csv'


def test_admin_import_preview_confirm_repeat_and_privacy():
    c=app.test_client(); admin(c)
    rows=[dict(name='Imported Person',line1='123 Example Rd',city='Example',region='IL',postal='01234',country='United States',preferred_member='Mac'),dict(name='EXTRA 1'),dict(name='Missing Address')]
    preview=post(c,'/admin/import',{'csv':csv_upload(rows)})
    assert preview.status_code==302
    with app.app_context(): assert db().execute('SELECT count(*) FROM recipients').fetchone()[0]==0
    assert b'1 EXTRA rows skipped' in c.get(preview.location).data
    assert b'1 incomplete addresses' in c.get(preview.location).data
    assert post(c,preview.location+'/confirm').status_code==302
    assert post(c,preview.location+'/confirm').status_code==404
    again=post(c,'/admin/import',{'csv':csv_upload(rows)})
    assert post(c,again.location+'/confirm').status_code==302
    with app.app_context():
        people=db().execute('SELECT * FROM recipients ORDER BY id').fetchall()
        assert len(people)==2 and people[0]['postal']=='01234' and people[0]['email']=='' and people[0]['future']==0
    public=app.test_client()
    for path in ['/admin/addresses','/admin/duplicates','/admin/import','/admin/labels','/admin/addresses/1/edit']:
        assert public.get(path).status_code==302
    assert post(public,'/admin/import',{'csv':csv_upload(rows)}).status_code==302
    assert b'Imported Person' not in public.get('/').data
    assert post(public,'/join',address()).status_code==302


def test_admin_edit_missing_email_old_year_and_hold():
    c=app.test_client(); admin(c); public=app.test_client(); post(public,'/join',address())
    with app.app_context(): person=dict(db().execute('SELECT * FROM recipients').fetchone())
    payload={**person,'name':'Updated Person','email':'','year':'2021','on_hold':'yes','notes':'Private admin note','connection':'Original connection'}
    assert post(c,f'/admin/addresses/{person["id"]}/edit',payload).status_code==302
    assert b'Updated Person' in c.get('/admin/addresses').data
    assert b'Updated Person' not in c.get('/admin/addresses?scope=current').data
    with app.app_context():
        saved=db().execute('SELECT * FROM recipients').fetchone()
        assert saved['on_hold']==1 and saved['token_hash']==person['token_hash'] and saved['email']==''
    assert b'Private admin note' not in public.get('/').data


def test_duplicate_review_is_private_and_holding_old_entry_frees_new_one():
    from mailing import possible_duplicates
    public=app.test_client(); post(public,'/join',address()); post(public,'/join',{**address(), 'name':'Test Househol', 'line1':'456 New St'})
    c=app.test_client(); admin(c)
    with app.app_context(): people=[dict(r) for r in db().execute('SELECT * FROM recipients')]
    pairs=possible_duplicates(people); assert len(pairs)==1
    assert b'Possible duplicates' in c.get('/admin/duplicates').data
    assert b'0 printable addresses' in c.get('/admin/labels').data
    assert b'456 New St' not in public.get('/').data
    assert post(c,'/admin/duplicates/review',{'pair_key':pairs[0]['key']}).status_code==302
    assert b'2 printable addresses' in c.get('/admin/labels').data
    with app.app_context(): db().execute("UPDATE recipients SET line1='789 Changed St' WHERE id=?",(people[0]['id'],)); db().commit()
    assert b'0 printable addresses' in c.get('/admin/labels').data
    with app.app_context(): db().execute('UPDATE recipients SET on_hold=1 WHERE id=?',(people[0]['id'],)); db().commit()
    assert b'1 printable addresses' in c.get('/admin/labels').data


def test_label_pdf_pagination_offsets_and_protection():
    from mailing import label_pdf, LABELS
    import pypdfium2
    people=[dict(id=i,name=f'Recipient {i}',line1='123 Example Street',line2='Apartment 10',city='Example City',region='IL',postal='01234',country='United States') for i in range(31)]
    for key,layout in LABELS.items():
        raw=label_pdf(people,layout,start=1).getvalue(); doc=pypdfium2.PdfDocument(raw)
        capacity=layout['cols']*layout['rows']
        assert len(doc)==(len(people)+1+capacity-1)//capacity
        assert doc[0].get_size()==(612,792)
        text='\n'.join(page.get_textpage().get_text_range() for page in doc)
        assert 'Recipient 0' in text and 'Recipient 30' in text and '01234' in text
        doc.close()
    c=app.test_client(); admin(c)
    assert post(c,'/admin/labels',{'layout':'5160','start':'31'}).status_code==400
    assert post(c,'/admin/labels',{'layout':'invalid','start':'1'}).status_code==400
    assert post(app.test_client(),'/admin/labels',{'layout':'5160','start':'1'}).status_code==302


def test_bulk_future_enrollment_only_changes_imported_recipients():
    c=app.test_client(); admin(c)
    preview=post(c,'/admin/import',{'csv':csv_upload([dict(name='Imported Future Person')])})
    post(c,preview.location+'/confirm')
    public=app.test_client(); post(public,'/join',address())
    with app.app_context():
        db().execute('UPDATE recipients SET on_hold=1 WHERE import_key IS NOT NULL'); db().commit()
    assert post(public,'/admin/import/include-future').status_code==302
    assert c.post('/admin/import/include-future').status_code==400
    assert post(c,'/admin/import/include-future').status_code==302
    with app.app_context():
        imported=db().execute('SELECT * FROM recipients WHERE import_key IS NOT NULL').fetchone()
        assert imported['future']==1 and imported['on_hold']==1
        assert db().execute('SELECT future FROM recipients WHERE import_key IS NULL').fetchone()[0]==0
    assert b'0 imported recipients' in post(c,'/admin/import/include-future',follow_redirects=True).data


def test_label_design_preview_and_download_styles():
    c=app.test_client(); admin(c)
    public=app.test_client(); post(public,'/join',address())
    assert public.get('/admin/labels/preview').status_code==302
    default=c.get('/admin/labels/preview')
    assert default.status_code==200 and default.mimetype=='image/png'
    assert Image.open(io.BytesIO(default.data)).size==(567,216)
    styled=c.get('/admin/labels/preview?layout=5163&font=serif&color=green&border=double')
    assert styled.status_code==200 and Image.open(io.BytesIO(styled.data)).size==(864,432)
    assert default.data!=styled.data
    for query in ['font=unknown','color=%23ffffff','border=bad','layout=bad']:
        assert c.get('/admin/labels/preview?'+query).status_code==400
    from mailing import LABEL_FONTS
    for font in LABEL_FONTS:
        response=post(c,'/admin/labels',dict(layout='5160',start='1',font=font,color='red',border='dotted'))
        assert response.status_code==200 and response.mimetype=='application/pdf'
        doc=__import__('pypdfium2').PdfDocument(response.data)
        assert 'Test Household' in doc[0].get_textpage().get_text_range()
        doc.close()
    assert post(c,'/admin/labels',dict(layout='5160',start='1',font='invalid')).status_code==400


def test_label_alignment_uses_same_positioning_for_preview_and_pdf():
    from mailing import LABELS, PREVIEW_PERSON, preview_pdf, label_pdf
    import pypdfium2 as pdfium
    positions={}
    for alignment in ['left','center','right']:
        preview=pdfium.PdfDocument(preview_pdf(LABELS['5160'],alignment=alignment).getvalue())
        sheet=pdfium.PdfDocument(label_pdf([PREVIEW_PERSON],LABELS['5160'],alignment=alignment).getvalue())
        text=preview[0].get_textpage(); sheet_text=sheet[0].get_textpage()
        positions[alignment]=text.get_charbox(0)[0]
        assert abs(sheet_text.get_charbox(0)[0]-positions[alignment]-LABELS['5160']['left'])<.01
        preview.close(); sheet.close()
    assert positions['left']<positions['center']<positions['right']
    c=app.test_client(); admin(c)
    for alignment in ['left','center','right']:
        assert c.get('/admin/labels/preview?alignment='+alignment).status_code==200
    assert c.get('/admin/labels/preview?alignment=invalid').status_code==400


def test_added_date_survives_edits_and_duplicate_dates_are_distinct():
    from mailing import newer_record,display_address_date
    public=app.test_client(); result=post(public,'/join',address())
    token=result.location.rsplit('/',1)[-1]
    with app.app_context():
        original=dict(db().execute('SELECT * FROM recipients').fetchone())
        assert original['added_at']==original['updated']
    post(public,'/manage/'+token,{**address(),'city':'Updated City'})
    staff=app.test_client(); admin(staff)
    post(staff,f'/admin/addresses/{original["id"]}/edit',{**address(),'year':'2026','city':'Admin City'})
    with app.app_context():
        saved=dict(db().execute('SELECT * FROM recipients').fetchone())
        assert saved['added_at']==original['added_at'] and saved['updated']!=original['updated']
    a=dict(id=1,added_at='2026-12-12T12:00:00+00:00',updated='2026-12-14T12:00:00+00:00')
    b=dict(id=2,added_at='2026-12-13T12:00:00+00:00',updated='2026-12-13T12:00:00+00:00')
    assert newer_record(a,b,'added_at')==2 and newer_record(a,b,'updated')==1
    assert newer_record(a,{**b,'added_at':None},'added_at') is None
    assert newer_record(a,{**b,'added_at':a['added_at']},'added_at') is None
    assert '06:00:00 AM CST' in display_address_date(a['added_at'])
    with app.app_context(): db().execute('UPDATE recipients SET added_at=NULL'); db().commit()
    assert b'Original submission date unavailable' in staff.get('/admin/addresses').data


def test_import_batch_shares_added_date_and_future_enrollment_keeps_it():
    staff=app.test_client(); admin(staff)
    result=post(staff,'/admin/import',{'csv':csv_upload([dict(name='Imported A'),dict(name='Imported B')])})
    post(staff,result.location+'/confirm')
    with app.app_context():
        dates=[r[0] for r in db().execute('SELECT added_at FROM recipients')]
        assert dates[0] and dates[0]==dates[1]
    post(staff,'/admin/import/include-future')
    with app.app_context(): assert dates==[r[0] for r in db().execute('SELECT added_at FROM recipients')]


def test_legacy_date_backfill_preserves_known_dates_and_date_precision():
    from mailing import backfill_added_dates,display_address_date,newer_record
    client=app.test_client(); post(client,'/join',address())
    with app.app_context():
        known=db().execute('SELECT added_at FROM recipients').fetchone()[0]
        backfill_added_dates(db())
        assert db().execute('SELECT added_at FROM recipients').fetchone()[0]==known
        db().execute('UPDATE recipients SET added_at=NULL')
        backfill_added_dates(db()); db().commit()
        assert db().execute('SELECT added_at FROM recipients').fetchone()[0]=='2026-12-12'
    assert display_address_date('2026-12-12')=='Dec 12, 2026'
    old=dict(id=1,added_at='2026-12-12')
    assert newer_record(old,dict(id=2,added_at='2026-12-12T18:00:00+00:00'),'added_at') is None
    assert newer_record(old,dict(id=2,added_at='2026-12-13T18:00:00+00:00'),'added_at')==2
