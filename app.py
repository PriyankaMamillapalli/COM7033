import os, secrets, hashlib, hmac, smtplib, ssl, time
from datetime import datetime, timezone
from email.message import EmailMessage
from functools import wraps
from urllib.parse import quote_plus
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, g, abort, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import Identity, BigInteger, cast, String, or_, inspect, text, literal
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from cryptography.fernet import Fernet
import click
import io, subprocess, tempfile, zipfile
from pathlib import Path
from flask import send_file
from werkzeug.utils import secure_filename
from sqlalchemy import UniqueConstraint, CheckConstraint
load_dotenv()
app=Flask(__name__)
app.config.update(SECRET_KEY=os.environ['SECRET_KEY'],SQLALCHEMY_DATABASE_URI='mssql+pyodbc:///?odbc_connect='+quote_plus(os.environ['IDENTITY_ODBC']),SQLALCHEMY_BINDS={'cases':'mssql+pyodbc:///?odbc_connect='+quote_plus(os.environ['CASE_ODBC'])},SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=os.getenv('HTTPS')=='1',MAX_CONTENT_LENGTH=65536,SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping':True})
db=SQLAlchemy(app)
@app.before_request
def upload_limit():
    if request.method=='POST' and request.endpoint in ('new_case','detail'):
        request.max_content_length=65536
CSRFProtect(app)
limiter=Limiter(get_remote_address,app=app,default_limits=['300 per hour'],storage_uri='memory://')
ph=PasswordHasher(); cipher=Fernet(os.environ['FIELD_KEY'].encode()); dummy=ph.hash(secrets.token_hex(32))
ROLES=('student','admin','staff'); STATUSES=('New','In Progress','Awaiting Student Response','Closed')
TRANSITIONS={'New':('In Progress',),'In Progress':('Awaiting Student Response','Closed'),'Awaiting Student Response':('In Progress','Closed'),'Closed':()}
def now(): return int(time.time())
def enc(s): return cipher.encrypt(s.encode()).decode()
def dec(s): return cipher.decrypt(s.encode()).decode()
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
class User(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    email=db.Column(db.String(254),unique=True,nullable=False)
    name=db.Column(db.Unicode(120),nullable=False)
    password=db.Column(db.String(255),nullable=False)
    role=db.Column(db.String(12),nullable=False)
    active=db.Column(db.Boolean,default=True,nullable=False)
    verified=db.Column(db.Boolean,default=False,nullable=False)
    student_id=db.Column(db.String(60),nullable=True)
    course=db.Column(db.Unicode(150),nullable=True)
class Challenge(db.Model):
    id=db.Column(db.String(64),primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    purpose=db.Column(db.String(20),nullable=False)
    mac=db.Column(db.String(64),nullable=False)
    expires=db.Column(db.BigInteger,nullable=False)
    attempts=db.Column(db.Integer,default=0,nullable=False)
    used=db.Column(db.Boolean,default=False,nullable=False)
class LoginSession(db.Model):
    id=db.Column(db.String(64),primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    created=db.Column(db.BigInteger,nullable=False)
    touched=db.Column(db.BigInteger,nullable=False)
class Category(db.Model):
    __bind_key__='cases'
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.Unicode(80),unique=True,nullable=False)
    active=db.Column(db.Boolean,default=True,nullable=False)
class Case(db.Model):
    __bind_key__='cases'
    id=db.Column(db.String(32),primary_key=True)
    reference_no=db.Column(db.BigInteger, Identity(start=1, increment=1), nullable=False, unique=True)
    @property
    def reference(self):
        return f'REQ-{self.reference_no:06d}'
    student=db.Column(db.Integer,nullable=False,index=True)
    staff=db.Column(db.Integer,index=True)
    category=db.Column(db.Integer,db.ForeignKey('category.id'),nullable=False)
    subject=db.Column(db.UnicodeText,nullable=False)
    description=db.Column(db.UnicodeText,nullable=False)
    status=db.Column(db.String(40),nullable=False,default='New')
    created=db.Column(db.BigInteger,default=now,nullable=False)
    updated=db.Column(db.BigInteger,default=now,nullable=False)
    archived=db.Column(db.Boolean,default=False,nullable=False)
class Message(db.Model):
    __bind_key__='cases'
    id=db.Column(db.Integer,primary_key=True)
    case_id=db.Column(db.String(32),db.ForeignKey('case.id'),nullable=False)
    author=db.Column(db.Integer,nullable=False)
    body=db.Column(db.UnicodeText,nullable=False)
    internal=db.Column(db.Boolean,default=False,nullable=False)
    created=db.Column(db.BigInteger,default=now)
class Audit(db.Model):
    __bind_key__='cases'
    id=db.Column(db.Integer,primary_key=True)
    actor=db.Column(db.Integer)
    event=db.Column(db.String(80),nullable=False)
    target=db.Column(db.String(64))
    created=db.Column(db.BigInteger,default=now)
class Attachment(db.Model):
    __bind_key__='cases'
    id=db.Column(db.String(32),primary_key=True)
    case_id=db.Column(db.String(32),db.ForeignKey('case.id'),nullable=False,index=True)
    author=db.Column(db.Integer,nullable=False)
    filename=db.Column(db.Unicode(512),nullable=False)
    payload=db.Column(db.LargeBinary,nullable=False)
    size=db.Column(db.Integer,nullable=False)
    created=db.Column(db.BigInteger,default=now,nullable=False)
class Feedback(db.Model):
    __bind_key__='cases'
    case_id=db.Column(db.String(32),db.ForeignKey('case.id'),primary_key=True)
    rating=db.Column(db.Integer,nullable=False)
    comment=db.Column(db.UnicodeText,nullable=False)
    created=db.Column(db.BigInteger,default=now,nullable=False)
    __table_args__=(CheckConstraint('rating BETWEEN 1 AND 5'),)
class RequestNotice(db.Model):
    __bind_key__='cases'
    id=db.Column(db.Integer,primary_key=True)
    recipient=db.Column(db.Integer,nullable=False,index=True)
    case_id=db.Column(db.String(32),db.ForeignKey('case.id'),nullable=False)
    event=db.Column(db.String(40),nullable=False)
    seen=db.Column(db.Boolean,default=False,nullable=False)
    created=db.Column(db.BigInteger,default=now,nullable=False)

def upload_files(c):
    if any(f.filename for f in request.files.values()): abort(400,description='New attachments are disabled.')

class RequestPreference(db.Model):
    __bind_key__='cases'
    case_id=db.Column(db.String(32),db.ForeignKey('case.id'),primary_key=True)
    priority=db.Column(db.String(10),nullable=False)
    details=db.Column(db.UnicodeText,nullable=False)

def contact_countries():
    import phonenumbers as pn
    return [(r, pn.country_code_for_region(r)) for r in sorted(pn.SUPPORTED_REGIONS)]

def validate_preferences():
    import re
    import phonenumbers as pn
    from email_validator import validate_email, EmailNotValidError
    priority=request.form.get('priority','Normal')
    contact=request.form.get('contact','')
    if priority not in ('Low','Normal','High'):
        raise ValueError('Choose a valid priority.')
    if contact=='Email':
        try: address=validate_email(request.form.get('contact_email','').strip(),check_deliverability=False).normalized
        except EmailNotValidError: raise ValueError('Enter a valid email address.') from None
        details={'Contact method':'Email','Email address':address}
    elif contact=='Mobile':
        region=request.form.get('country','')
        number=request.form.get('mobile','').strip()
        if region not in pn.SUPPORTED_REGIONS or not re.fullmatch(r'[0-9 ()-]{5,30}',number):
            raise ValueError('Choose a country and enter a valid mobile number.')
        try: parsed=pn.parse(number,region)
        except pn.NumberParseException: raise ValueError('Enter a valid mobile number.') from None
        if not pn.is_valid_number_for_region(parsed,region) or pn.number_type(parsed) not in (pn.PhoneNumberType.MOBILE,pn.PhoneNumberType.FIXED_LINE_OR_MOBILE):
            raise ValueError('Enter a valid mobile number for the selected country.')
        details={'Contact method':'Mobile','Mobile number':pn.format_number(parsed,pn.PhoneNumberFormat.E164)}
    else: raise ValueError('Choose Email or Mobile Number.')
    return priority, details

def save_preferences(c, preferences):
    import json
    priority,details=preferences
    db.session.add(RequestPreference(case_id=c.id,priority=priority,details=enc(json.dumps(details))))

def notify_case(c,event):
    for uid in {c.student,c.staff}-{None,g.user.id}:
        db.session.add(RequestNotice(recipient=uid,case_id=c.id,event=event))

def notice_query():
    return RequestNotice.query.filter(RequestNotice.recipient==g.user.id,RequestNotice.case_id.in_(scope().with_entities(Case.id)))

@app.context_processor
def notice_context():
    return {'unread_notices':notice_query().filter_by(seen=False).count() if getattr(g,'user',None) else 0}

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        def wrapped(*a,**kw):
            if not g.user: return redirect(url_for('login'))
            if g.user.role not in allowed: abort(403)
            return fn(*a,**kw)
        return wrapped
    return deco

@app.route('/notifications',methods=['GET','POST'])
@roles(*ROLES)
def notifications():
    q=notice_query()
    if request.method=='POST':
        q.filter_by(seen=False).update({'seen':True},synchronize_session=False); commit_feedback('Notifications marked as read.'); return redirect(url_for('notifications'))
    rows=q.order_by(RequestNotice.id.desc()).limit(100).all()
    refs={c.id:c.reference for c in scope().filter(Case.id.in_([n.case_id for n in rows])).all()}
    return render_template('notifications.html',rows=rows,refs=refs)

@app.get('/attachment/<aid>')
@roles('student','staff')
def download_attachment(aid):
    a=Attachment.query.filter_by(id=aid).first_or_404()
    scope().filter_by(id=a.case_id).first_or_404()
    audit('attachment_download',a.case_id); db.session.commit()
    return send_file(io.BytesIO(cipher.decrypt(a.payload)),mimetype='application/octet-stream',as_attachment=True,download_name=dec(a.filename))

@app.get('/case/<cid>/submitted')
@roles('student')
def submitted(cid):
    return render_template('submitted.html',c=scope().filter_by(id=cid).first_or_404())

@app.cli.command('migrate-request-workspace')
def migrate_request_workspace():
    with db.engines['cases'].begin() as conn:
        for model in (Attachment,Feedback,RequestNotice,RequestPreference): model.__table__.create(conn,checkfirst=True)
    click.echo('Request workspace tables ready.')

def audit(event,target=None,actor=None):
    db.session.add(Audit(event=event,target=str(target) if target is not None else None,actor=actor if actor is not None else getattr(getattr(g,'user',None),'id',None)))
def commit_feedback(message):
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.error('Database write failed during %s', request.endpoint)
        abort(503, description='Unable to confirm the update. Check the current record before retrying.')
    flash(message, 'success')

@app.errorhandler(503)
def unavailable(error):
    return render_template('operation_error.html', message='The operation could not be confirmed. Please check the current record before retrying.'), 503

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(429)
def friendly_error(error):
    titles={400:('Check your request','Some information was invalid or your session form expired.'),403:('Access denied','You do not have permission to access this page.'),404:('Page not found','This page or request is unavailable.'),429:('Please try again later','Too many attempts. Wait before trying again.')}
    title,message=titles[error.code]
    return render_template('friendly_error.html',title=title,message=message),error.code

def field(name,limit,minimum=1):
    v=request.form.get(name,'').strip()
    if not minimum<=len(v)<=limit: abort(400)
    return v
def email_field():
    v=field('email',254).lower()
    if '@' not in v or any(c.isspace() for c in v): abort(400)
    return v
def password_field():
    v=request.form.get('password','')
    if not 12<=len(v)<=128: abort(400)
    return v
def verify(u,p):
    try: return ph.verify(u.password if u else dummy,p) and u is not None
    except VerificationError: return False
@app.before_request
def load_user():
    g.user=None
    if session.get('sid'):
        s=db.session.get(LoginSession,digest(session['sid']))
        if s and now()-s.touched<900 and now()-s.created<28800:
            u=db.session.get(User,s.user_id)
            if u and u.active and u.verified:
                g.user=u; s.touched=now(); db.session.commit(); return
        session.clear()
@app.after_request
def headers(r):
    r.headers.update({'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Cache-Control':'no-store','X-Frame-Options':'DENY'})
    if app.config['SESSION_COOKIE_SECURE']: r.headers['Strict-Transport-Security']='max-age=31536000'
    return r
def otp_mac(cid,code): return hmac.new(os.environ['OTP_KEY'].encode(),(cid+':'+code).encode(),hashlib.sha256).hexdigest()
def issue(u,purpose):
    cid=secrets.token_hex(32); code=f'{secrets.randbelow(1000000):06d}'
    Challenge.query.filter_by(user_id=u.id,purpose=purpose,used=False).update({'used':True})
    db.session.add(Challenge(id=cid,user_id=u.id,purpose=purpose,mac=otp_mac(cid,code),expires=now()+300)); db.session.commit()
    msg=EmailMessage(); msg['From']=os.environ['MAIL_FROM']; msg['To']=u.email; msg['Subject']='Student Support verification'; msg.set_content('Your verification code is '+code+'. Expires in five minutes.')
    try:
        with smtplib.SMTP(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','587')),timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context()); smtp.login(os.environ['SMTP_USERNAME'],os.environ['SMTP_PASSWORD']); smtp.send_message(msg)
    except (OSError,smtplib.SMTPException):
        db.session.get(Challenge,cid).used=True; db.session.commit(); abort(503)
    session.clear(); session['pending']=cid
@app.route('/register',methods=['GET','POST'])
@limiter.limit('5 per hour')
def register():
    if request.method=='POST':
        email=email_field(); p=password_field()
        if User.query.filter_by(email=email).first(): flash('Unable to register. Try signing in.','error'); return redirect(url_for('login'))
        u=User(email=email,name=field('name',120),password=ph.hash(p),role='student',student_id=field('student_id',60),course=field('course',150)); db.session.add(u); db.session.commit(); issue(u,'register'); return redirect(url_for('otp'))
    return render_template('form.html',title='Student registration',fields=[('name','Name','text'),('email','Email','email'),('student_id','Student ID','text'),('course','Course','text'),('password','Password (12+ characters)','password')])
@app.route('/login',methods=['GET','POST'])
@limiter.limit('10 per minute; 30 per hour')
def login():
    if request.method=='POST':
        u=User.query.filter_by(email=email_field()).first()
        if not verify(u,request.form.get('password','')[:129]):
            audit('login_failed'); db.session.commit(); flash('Invalid email or password','error'); return redirect(url_for('login'))
        if not u.active:
            audit('login_failed'); db.session.commit(); flash('Account is deactivated. Please contact the Administrator for assistance.','error'); return redirect(url_for('login'))
        if g.user: abort(400)
        issue(u,'login' if u.verified else 'register'); return redirect(url_for('otp'))
    return render_template('form.html',title='Sign in',fields=[('email','Email','email'),('password','Password','password')])
@app.route('/otp',methods=['GET','POST'])
@limiter.limit('10 per minute')
def otp():
    cid=session.get('pending'); c=db.session.get(Challenge,cid) if cid else None
    if not c or c.used or c.expires<=now() or c.attempts>=5: session.clear(); return redirect(url_for('login'))
    if request.method=='POST':
        code=field('code',6,6)
        # Atomic conditional update prevents concurrent replay and lost attempt increments.
        valid=hmac.compare_digest(c.mac,otp_mac(cid,code)); purpose=c.purpose; uid=c.user_id
        q=Challenge.query.filter(Challenge.id==cid,Challenge.used==False,Challenge.attempts<5,Challenge.expires>now())
        n=q.update({'attempts':Challenge.attempts+1,**({'used':True} if valid else {})},synchronize_session=False); db.session.commit()
        if not valid or n!=1: flash('Invalid or expired code','error'); return redirect(url_for('otp'))
        u=db.session.get(User,uid); session.clear()
        if not u.active: abort(403)
        if purpose=='register': u.verified=True; db.session.commit(); flash('Email verified. Sign in again.','success'); return redirect(url_for('login'))
        token=secrets.token_hex(32); db.session.add(LoginSession(id=digest(token),user_id=uid,created=now(),touched=now())); audit('login_success',actor=uid); db.session.commit(); session['sid']=token; return redirect(url_for('dashboard'))
    return render_template('form.html',title='Verify email code',fields=[('code','Six-digit code','text')])
@app.post('/logout')
@roles(*ROLES)
def logout():
    LoginSession.query.filter_by(id=digest(session['sid'])).delete(); audit('logout'); db.session.commit(); session.clear(); return redirect(url_for('login'))
def scope():
    q=Case.query.filter_by(archived=False)
    if g.user.role=='student': q=q.filter_by(student=g.user.id)
    if g.user.role=='staff': q=q.filter_by(staff=g.user.id)
    return q
@app.get('/')
@roles(*ROLES)
def dashboard():
    if request.args.get('view') in ('all','history'):
        return redirect(url_for('request_list', **request.args.to_dict()))
    return _request_page('summary')

@app.get('/requests')
@roles(*ROLES)
def request_list():
    return _request_page({'closed':'closed','history':'closed','total':'total','all':'all'}.get(request.args.get('view'),'total'))

def _request_page(view):
    q=scope(); counts={s:q.filter_by(status=s).count() for s in STATUSES}; counts['Total']=q.count()
    statuses=STATUSES
    if view=='closed':
        statuses=('Closed',)
    elif view=='all' or (view=='summary' and g.user.role=='staff'):
        statuses=tuple(s for s in STATUSES if s!='Closed')
    q=q.filter(Case.status.in_(statuses))
    if request.args.get('status') in statuses: q=q.filter_by(status=request.args['status'])
    cat=request.args.get('category',type=int)
    if cat: q=q.filter_by(category=cat)
    search=request.args.get('q','')[:64].strip()
    if search:
        # SQL Server string expression matches the displayed reference, including leading zeros.
        digits=cast(Case.reference_no,String(20))
        from sqlalchemy import case, func
        padded=case((func.len(digits)<6,func.right(literal('000000')+digits,6)),else_=digits)
        reference=literal('REQ-')+padded
        q=q.filter(or_(Case.id.contains(search,autoescape=True),reference.contains(search.upper(),autoescape=True)))
    page=q.order_by(Case.updated.desc(),Case.id).paginate(page=1 if view=='summary' else max(1,request.args.get('page',1,type=int)),per_page=5 if view=='summary' else 10,error_out=False)
    staff_ids={c.staff for c in page.items if c.staff is not None}
    staff_names={u.id:u.name for u in User.query.filter(User.id.in_(staff_ids),User.role=='staff').all()} if staff_ids else {}
    category_ids={c.category for c in page.items}
    category_names={c.id:c.name for c in Category.query.filter(Category.id.in_(category_ids)).all()} if category_ids else {}
    return render_template('dashboard.html' if view=='summary' else 'request_list.html',view=view,staff_names=staff_names,category_names=category_names,counts=counts,page=page,categories=Category.query.filter_by(active=True).order_by(Category.name).all(),statuses=statuses,dec=dec)
@app.route('/new',methods=['GET','POST'])
@roles('student')
def new_case():
    if request.method=='POST':
        cat=db.session.get(Category,request.form.get('category',type=int));
        if not cat or not cat.active: abort(400)
        try: preferences=validate_preferences()
        except ValueError as error:
            return render_template('new.html',categories=Category.query.filter_by(active=True).all(),countries=contact_countries(),contact_error=str(error)),400
        c=Case(id=secrets.token_hex(16),student=g.user.id,category=cat.id,subject=enc(field('subject',150)),description=enc(field('description',5000))); db.session.add(c); db.session.flush(); upload_files(c); save_preferences(c,preferences); audit('case_created',c.id); commit_feedback('Support request submitted successfully!'); return redirect(url_for('submitted',cid=c.id))
    return render_template('new.html',categories=Category.query.filter_by(active=True).all(),countries=contact_countries())
@app.route('/case/<cid>',methods=['GET','POST'])
@roles(*ROLES)
def detail(cid):
    c=scope().filter_by(id=cid).first_or_404(); role=g.user.role
    if request.method=='POST':
        upload_files(c)
        success_message=None
        action=request.form.get('action')
        if action=='feedback' and role=='student' and c.status=='Closed':
            rating=request.form.get('rating',type=int)
            if rating not in range(1,6) or db.session.get(Feedback,c.id): abort(400)
            db.session.add(Feedback(case_id=c.id,rating=rating,comment=enc(field('comment',2000,0))))
            audit('case_feedback',c.id); commit_feedback('Thank you for your feedback.'); return redirect(url_for('detail',cid=cid))
        if action=='assign' and role=='admin':
            u=db.session.get(User,request.form.get('staff',type=int));
            if not u or u.role!='staff' or not u.active or not u.verified: abort(400)
            if c.status=='Closed': abort(400)
            success_message=(f'Request reassigned successfully to {u.name}.' if c.staff is not None and c.staff!=u.id else f'Request assigned successfully to {u.name}.')
            c.staff=u.id
        elif action=='status' and role=='staff':
            target=request.form.get('status','')
            if target not in STATUSES:
                flash('Please select a valid status.','error'); return redirect(url_for('detail',cid=cid))
            if target==c.status:
                flash(f'The request is already {c.status}. Please select a different status.','warning'); return redirect(url_for('detail',cid=cid))
            if target not in TRANSITIONS.get(c.status,()):
                flash(f'The request status cannot be changed from {c.status} to {target}.','error'); return redirect(url_for('detail',cid=cid))
            previous=c.status
            c.status=target
            success_message=(f'Support request closed successfully! Status changed from {previous} to {target}.' if target=='Closed' else f'Status updated successfully! Request status changed from {previous} to {target}.')
        elif action=='archive' and role=='admin' and c.status=='Closed':
            c.archived=True
            success_message='Support request archived successfully!'
        elif action in ('message','note') and role in ('student','staff') and c.status!='Closed':
            if action=='note' and role!='staff': abort(403)
            db.session.add(Message(case_id=c.id,author=g.user.id,body=enc(field('body',5000)),internal=action=='note'))
            if action=='message': upload_files(c)
            success_message=('Confidential internal note saved successfully!' if action=='note' else 'Response sent successfully!' if role=='student' else 'Message sent successfully! Your message is available to the student in the portal.')
            if role=='student' and c.status=='Awaiting Student Response':
                c.status='In Progress'
                success_message+=' Request status changed to In Progress.'
        else: abort(403)
        if action in ('assign','status','message'): notify_case(c,action)
        c.updated=now(); audit('case_'+action,c.id); commit_feedback(success_message)
        return redirect(url_for('dashboard' if c.archived else 'detail',**({} if c.archived else {'cid':cid})))
    msgs=Message.query.filter_by(case_id=cid)
    if role!='staff': msgs=msgs.filter_by(internal=False)
    assigned=User.query.filter_by(id=c.staff,role='staff').first() if c.staff is not None else None
    category=db.session.get(Category,c.category)
    student=db.session.get(User,c.student) if role=='admin' else None
    events=Audit.query.filter(Audit.target==cid,Audit.event.in_(['case_created','case_assign','case_status'] if role=='admin' else ['case_created','case_assign','case_status','case_message','case_attachment']+(['case_note'] if role=='staff' else []))).order_by(Audit.id.desc()).limit(100).all()
    import json
    pref=db.session.get(RequestPreference,c.id)
    return render_template('detail.html',pref=pref,preferences=json.loads(dec(pref.details)) if pref and role!='admin' else {},events=events,attachments=Attachment.query.filter_by(case_id=cid).order_by(Attachment.created).all() if role!='admin' else [],feedback=db.session.get(Feedback,c.id) if role=='student' else None,assigned_name=assigned.name if assigned else ('Unavailable' if c.staff is not None else 'Not assigned'),category_name=category.name if category else 'Unavailable',student_name=student.name if student else 'Unavailable',next_statuses=TRANSITIONS.get(c.status,()),c=c,dec=dec,messages=msgs.order_by(Message.id).all() if role!='admin' else [],staff=User.query.filter_by(role='staff',active=True,verified=True).all() if role=='admin' else [],statuses=STATUSES)
@app.route('/users',methods=['GET','POST'])
@roles('admin')
def users():
    if request.method=='POST':
        if request.form.get('action')=='toggle':
            u=db.session.get(User,request.form.get('uid',type=int));
            if not u or u.role=='admin': abort(403)
            u.active=not u.active; LoginSession.query.filter_by(user_id=u.id).delete(); audit('account_toggle',u.id)
            success_message='Account activated successfully!' if u.active else 'Account deactivated successfully!'
        else:
            email=email_field()
            if User.query.filter_by(email=email).first(): abort(400)
            u=User(email=email,name=field('name',120),password=ph.hash(password_field()),role='staff'); db.session.add(u); db.session.flush(); audit('staff_created',u.id)
            success_message='Support Staff account created successfully!'
        commit_feedback(success_message); return redirect(url_for('users'))
    return render_template('users.html',users=User.query.order_by(User.id).all())
@app.route('/services',methods=['GET','POST'])
@roles(*ROLES)
def services():
    if request.method=='POST':
        if g.user.role!='admin': abort(403)
        cid=request.form.get('cid',type=int)
        if cid:
            c=db.session.get(Category,cid)
            if not c: abort(404)
            c.active=not c.active
            success_message='Support category availability updated successfully!'
        else:
            db.session.add(Category(name=field('name',80)))
            success_message='Support category created successfully!'
        audit('category_changed',cid); commit_feedback(success_message); return redirect(url_for('services'))
    return render_template('services.html',categories=Category.query.all() if g.user.role=='admin' else Category.query.filter_by(active=True).all())
@app.route('/account',methods=['GET','POST'])
@roles(*ROLES)
def account():
    if request.method=='POST':
        g.user.name=field('name',120)
        if g.user.role=='student': g.user.course=field('course',150)
        audit('profile_updated'); commit_feedback('Profile updated successfully!'); return redirect(url_for('account'))
    return render_template('account.html')
@app.get('/audit')
@roles('admin')
def audit_view(): return render_template('audit.html',events=Audit.query.order_by(Audit.id.desc()).limit(200).all())
@app.cli.command('migrate-request-references')
def migrate_request_references():
    engine=db.engines['cases']
    with engine.begin() as conn:
        schema=inspect(conn).default_schema_name
        table=conn.dialect.identifier_preparer.quote(schema)+'.'+conn.dialect.identifier_preparer.quote('case')
        cols={c['name']:c for c in inspect(conn).get_columns('case',schema=schema)}
        if 'reference_no' not in cols:
            conn.execute(text(f'ALTER TABLE {table} ADD reference_no BIGINT IDENTITY(1,1) NOT NULL'))
            conn.execute(text(f'CREATE UNIQUE INDEX UX_case_reference_no ON {table} (reference_no)'))
        else:
            if not cols['reference_no'].get('identity') or cols['reference_no']['nullable']:
                raise click.ClickException('Existing reference_no is not a non-null identity column; stop and inspect.')
            indexes=inspect(conn).get_indexes('case',schema=schema)
            constraints=inspect(conn).get_unique_constraints('case',schema=schema)
            if not any(i.get('unique') and i.get('column_names')==['reference_no'] and i.get('dialect_options',{}).get('mssql_where') is None for i in indexes) and not any(i.get('column_names')==['reference_no'] for i in constraints):
                raise click.ClickException('Unique reference constraint missing; stop and inspect.')
        count=conn.execute(text(f'SELECT COUNT_BIG(*) FROM {table}')).scalar_one()
    click.echo(f'Request references ready. Existing records: {count}.')

@app.cli.command('init-db')
def init_db():
    db.create_all()
    for name in ('Academic','Financial','Wellbeing','Disability','Accommodation','Other'):
        if not Category.query.filter_by(name=name).first(): db.session.add(Category(name=name))
    db.session.commit()
@app.cli.command('create-admin')
@click.option('--email',prompt=True)
@click.option('--name',prompt=True)
@click.password_option()
def create_admin(email,name,password):
    if not 12<=len(password)<=128: raise click.ClickException('Password must be 12–128 characters')
    db.session.add(User(email=email.strip().lower(),name=name,password=ph.hash(password),role='admin')); db.session.commit()
@app.template_filter('date')
def date_filter(v): return datetime.fromtimestamp(v,timezone.utc).strftime('%d %b %Y %H:%M UTC')
