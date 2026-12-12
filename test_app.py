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
        for table in ['newsletters','cards','admins','invites','recipients','limits']: db().execute(f'DELETE FROM {table}')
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
    for tab in ['addresses','cards','team','season']: assert c.get('/admin?tab='+tab).status_code==200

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
    assert b'<td>Muffy</td>' in staff.get('/admin').data
    import csv
    rows = list(csv.DictReader(io.StringIO(staff.get('/admin/export').data.decode('utf-8-sig'))))
    assert len(rows) == 1 and rows[0]['preferred_member'] == 'Muffy'
    assert post(c, '/manage/' + token, address(preferred_member='')).status_code == 302
    with app.app_context():
        assert db().execute('SELECT preferred_member FROM recipients').fetchone()[0] == ''
