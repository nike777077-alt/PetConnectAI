import ssl
import os, re, uuid, json
from datetime import date, datetime
from functools import wraps
from urllib.parse import urlparse
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'change-this-secret-key-before-deployment')
app.config.update(UPLOAD_FOLDER=UPLOAD_DIR, MAX_CONTENT_LENGTH=2 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','0')=='1')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}





def db():
    tls_context = ssl.create_default_context()

    return pymysql.connect(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', '4000')),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME', 'petconnect_ai'),
        cursorclass=DictCursor,
        autocommit=False,
        charset='utf8mb4',
        ssl=tls_context,
        connect_timeout=15
    )



def query(sql, args=(), one=False):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            result = cur.fetchone() if one else cur.fetchall()
        conn.commit()
        return result
    except Exception:
        conn.rollback(); raise
    finally: conn.close()


def execute(sql, args=()):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args); new_id = cur.lastrowid
        conn.commit(); return new_id
    except Exception:
        conn.rollback(); raise
    finally: conn.close()


def init_db():
    schema = open(os.path.join(BASE_DIR, 'schema.sql'), encoding='utf-8').read()
    conn = pymysql.connect(host=os.getenv('DB_HOST', 'localhost'), port=int(os.getenv('DB_PORT', '3306')), user=os.getenv('DB_USER', 'root'), password=os.getenv('DB_PASSWORD', ''), cursorclass=DictCursor, autocommit=False, charset='utf8mb4')
    try:
        with conn.cursor() as cur:
            for statement in schema.split(';'):
                if statement.strip(): cur.execute(statement)
        conn.commit()
    finally: conn.close()


def current_user():
    if not session.get('user_id'): return None
    return query('SELECT id,name,email,phone,role,created_at FROM users WHERE id=%s', (session['user_id'],), one=True)

@app.context_processor
def inject_user(): return {'user': current_user()}


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get('user_id'):
            flash('Please log in to continue.', 'warning'); return redirect(url_for('login'))
        return fn(*a, **kw)
    return wrapper


def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            u=current_user()
            if not u or u['role'] not in allowed: abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def allowed_file(filename): return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS


def store_pet_photo(file_storage):
    """Upload a pet image to Supabase Storage and return its public URL."""
    supabase_url = os.getenv('SUPABASE_URL', '').strip()
    supabase_secret_key = os.getenv('SUPABASE_SECRET_KEY', '').strip()

    if not supabase_url or not supabase_secret_key:
        raise RuntimeError(
            'SUPABASE_URL and SUPABASE_SECRET_KEY must be configured in the deployment environment.'
        )

    if not file_storage or not file_storage.filename or not allowed_file(file_storage.filename):
        raise ValueError('Unsupported image file.')

    ext = file_storage.filename.rsplit('.', 1)[1].lower()
    content_types = {
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png',
        'webp': 'image/webp'
    }
    object_name = f"pets/{uuid.uuid4().hex}.{ext}"
    file_bytes = file_storage.read()

    if not file_bytes:
        raise ValueError('The uploaded image is empty.')
    if len(file_bytes) > app.config['MAX_CONTENT_LENGTH']:
        raise ValueError('Image exceeds the 2 MB upload limit.')

    from supabase import create_client

    supabase = create_client(supabase_url, supabase_secret_key)
    bucket = supabase.storage.from_('pet-images')
    bucket.upload(
        path=object_name,
        file=file_bytes,
        file_options={
            'content-type': content_types[ext],
            'cache-control': '3600',
            'upsert': 'false'
        }
    )
    return bucket.get_public_url(object_name)

@app.before_request
def same_origin_write_protection():
    # Mobile API calls authenticate with explicit Bearer tokens, not browser session cookies.
    # Keep same-origin protection for the website's cookie-based routes.
    if request.path.startswith('/api/mobile/'):
        return
    # Reject cross-origin browser writes. SameSite=Lax cookies provide an additional layer.
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        origin = request.headers.get('Origin')
        referer = request.headers.get('Referer')
        source = origin or referer
        if source:
            parsed = urlparse(source)
            if parsed.netloc != request.host:
                abort(403)
        elif request.is_json:
            abort(403)


# -------------------- Flutter Web development CORS --------------------
@app.after_request
def add_mobile_api_cors_headers(response):
    """Allow local Flutter Web to call token-authenticated mobile APIs."""
    if request.path.startswith('/api/mobile/'):
        origin = request.headers.get('Origin', '')
        parsed_origin = urlparse(origin) if origin else None
        if (
            parsed_origin
            and parsed_origin.scheme == 'http'
            and parsed_origin.hostname in {'localhost', '127.0.0.1'}
        ):
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Vary'] = 'Origin'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Authorization, Content-Type'
            response.headers['Access-Control-Max-Age'] = '600'
    return response


# -------------------- Mobile API authentication --------------------
MOBILE_TOKEN_MAX_AGE = 7 * 24 * 60 * 60  # 7 days
MOBILE_TOKEN_SALT = 'petconnect-mobile-v1'


def mobile_token_serializer():
    # Never issue tokens with Flask's development fallback secret.
    secret = os.getenv('SECRET_KEY')
    if not secret or secret == 'change-this-secret-key-before-deployment':
        raise RuntimeError('A strong SECRET_KEY must be configured in the deployment environment.')
    return URLSafeTimedSerializer(secret_key=secret, salt=MOBILE_TOKEN_SALT)


def create_mobile_token(user_id):
    return mobile_token_serializer().dumps({'user_id': int(user_id)})


def mobile_login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        scheme, _, token = header.partition(' ')
        if scheme.lower() != 'bearer' or not token.strip():
            return jsonify(error='Authentication required.'), 401
        try:
            payload = mobile_token_serializer().loads(token.strip(), max_age=MOBILE_TOKEN_MAX_AGE)
            user_id = int(payload['user_id'])
        except SignatureExpired:
            return jsonify(error='Session expired. Please log in again.'), 401
        except (BadSignature, KeyError, TypeError, ValueError, RuntimeError):
            return jsonify(error='Invalid authentication token.'), 401

        user = query(
            'SELECT id,name,email,phone,role,created_at FROM users WHERE id=%s',
            (user_id,), one=True
        )
        if not user:
            return jsonify(error='Account not found.'), 401
        request.mobile_user = user
        return fn(*args, **kwargs)
    return wrapper


def mobile_user_payload(user):
    created_at = user.get('created_at')
    return {
        'id': user['id'],
        'name': user['name'],
        'email': user['email'],
        'phone': user.get('phone'),
        'role': user['role'],
        'created_at': created_at.isoformat() if created_at else None
    }


@app.route('/api/mobile/register', methods=['POST'])
def mobile_register():
    body = request.get_json(silent=True) or {}
    name = str(body.get('name', '')).strip()
    email = str(body.get('email', '')).strip().lower()
    phone = str(body.get('phone', '')).strip()
    role = str(body.get('role', 'owner')).strip().lower()
    password = body.get('password', '')

    if not name or not email or not isinstance(password, str) or len(password) < 8:
        return jsonify(error='Name, email and a password of at least 8 characters are required.'), 400
    if role not in ('owner', 'shelter', 'sitter'):
        return jsonify(error='Role must be owner, shelter or sitter.'), 400

    try:
        user_id = execute(
            'INSERT INTO users(name,email,phone,password_hash,role) VALUES(%s,%s,%s,%s,%s)',
            (name, email, phone, generate_password_hash(password), role)
        )
        if role == 'sitter':
            execute(
                'INSERT INTO sitters(user_id,bio,services,areas,price_per_day) VALUES(%s,%s,%s,%s,%s)',
                (user_id, 'New pet sitter', 'Pet sitting', 'Pune', 500)
            )
        user = query(
            'SELECT id,name,email,phone,role,created_at FROM users WHERE id=%s',
            (user_id,), one=True
        )
        token = create_mobile_token(user_id)
        return jsonify(
            message='Account created successfully.',
            access_token=token,
            token_type='Bearer',
            expires_in=MOBILE_TOKEN_MAX_AGE,
            user=mobile_user_payload(user)
        ), 201
    except pymysql.err.IntegrityError:
        return jsonify(error='An account with this email already exists.'), 409
    except RuntimeError:
        app.logger.exception('Mobile token configuration error')
        return jsonify(error='Mobile authentication is not configured on the server.'), 503
    except Exception:
        app.logger.exception('Mobile registration failed')
        return jsonify(error='Could not create account. Please try again.'), 500


@app.route('/api/mobile/login', methods=['POST'])
def mobile_login():
    body = request.get_json(silent=True) or {}
    email = str(body.get('email', '')).strip().lower()
    password = body.get('password', '')
    if not email or not isinstance(password, str) or not password:
        return jsonify(error='Email and password are required.'), 400

    try:
        user_record = query('SELECT * FROM users WHERE email=%s', (email,), one=True)
        if not user_record or not check_password_hash(user_record['password_hash'], password):
            return jsonify(error='Incorrect email or password.'), 401
        token = create_mobile_token(user_record['id'])
        user = {
            'id': user_record['id'],
            'name': user_record['name'],
            'email': user_record['email'],
            'phone': user_record.get('phone'),
            'role': user_record['role'],
            'created_at': user_record.get('created_at')
        }
        return jsonify(
            message='Login successful.',
            access_token=token,
            token_type='Bearer',
            expires_in=MOBILE_TOKEN_MAX_AGE,
            user=mobile_user_payload(user)
        )
    except RuntimeError:
        app.logger.exception('Mobile token configuration error')
        return jsonify(error='Mobile authentication is not configured on the server.'), 503
    except Exception:
        app.logger.exception('Mobile login failed')
        return jsonify(error='Login is temporarily unavailable. Please try again.'), 500


@app.route('/api/mobile/me', methods=['GET'])
@mobile_login_required
def mobile_me():
    return jsonify(user=mobile_user_payload(request.mobile_user))


@app.route('/')
def index():
    filters=[]; args=[]
    species=request.args.get('species','').strip(); size=request.args.get('size','').strip(); city=request.args.get('city','').strip(); q=request.args.get('q','').strip()
    sql="SELECT p.*,u.name AS shelter_name FROM pets p JOIN users u ON u.id=p.shelter_id WHERE p.status='Available'"
    if species: sql+=' AND p.species=%s'; args.append(species)
    if size: sql+=' AND p.size=%s'; args.append(size)
    if city: sql+=' AND p.location LIKE %s'; args.append('%'+city+'%')
    if q: sql+=' AND (p.name LIKE %s OR p.breed LIKE %s OR p.description LIKE %s)'; args += ['%'+q+'%']*3
    sql+=' ORDER BY p.created_at DESC LIMIT 60'
    pets=query(sql,args)
    sitters=query("SELECT s.*,u.name,u.phone FROM sitters s JOIN users u ON u.id=s.user_id WHERE s.active=1 ORDER BY s.created_at DESC LIMIT 8")
    events=query("SELECT e.*,u.name AS host_name,(SELECT COUNT(*) FROM event_rsvps r WHERE r.event_id=e.id AND r.status='Going') AS joined FROM events e JOIN users u ON u.id=e.host_id WHERE e.event_date>=CURDATE() ORDER BY e.event_date LIMIT 6")
    return render_template('index.html',pets=pets,sitters=sitters,events=events)

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method=='POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); phone=request.form.get('phone','').strip(); role=request.form.get('role','owner'); password=request.form.get('password','')
        if not name or not email or len(password)<8 or role not in ('owner','shelter','sitter'):
            flash('Enter all required details. Password must contain at least 8 characters.','danger')
        else:
            try:
                uid=execute('INSERT INTO users(name,email,phone,password_hash,role) VALUES(%s,%s,%s,%s,%s)',(name,email,phone,generate_password_hash(password),role))
                if role=='sitter': execute('INSERT INTO sitters(user_id,bio,services,areas,price_per_day) VALUES(%s,%s,%s,%s,%s)',(uid,'New pet sitter','Pet sitting','Pune',500))
                session['user_id']=uid; flash('Welcome to PetConnect! Your account is ready.','success'); return redirect(url_for('index'))
            except pymysql.err.IntegrityError: flash('An account with this email already exists.','danger')
            except Exception as e: flash('Could not create account. Check your database setup.','danger'); app.logger.exception(e)
    return render_template('auth.html',mode='register')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
        u=query('SELECT * FROM users WHERE email=%s',(email,),one=True)
        if u and check_password_hash(u['password_hash'],password):
            session.clear(); session['user_id']=u['id']; flash('Logged in successfully.','success'); return redirect(url_for('dashboard'))
        flash('Incorrect email or password.','danger')
    return render_template('auth.html',mode='login')

@app.route('/logout')
def logout(): session.clear(); flash('You have been logged out.','success'); return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    u=current_user(); data={}
    if u['role']=='admin':
        data['stats'] = {
            'pets': query('SELECT COUNT(*) AS n FROM pets', one=True)['n'],
            'available': query("SELECT COUNT(*) AS n FROM pets WHERE status='Available'", one=True)['n'],
            'applications': query('SELECT COUNT(*) AS n FROM adoption_applications', one=True)['n'],
            'users': query('SELECT COUNT(*) AS n FROM users', one=True)['n'],
        }
        data['pets'] = query('SELECT p.*,u.name AS shelter_name FROM pets p JOIN users u ON u.id=p.shelter_id ORDER BY p.created_at DESC')
        data['applications'] = query('SELECT a.*,p.name AS pet_name,usr.name AS applicant,sh.name AS shelter_name FROM adoption_applications a JOIN pets p ON p.id=a.pet_id JOIN users usr ON usr.id=a.user_id JOIN users sh ON sh.id=p.shelter_id ORDER BY a.created_at DESC')
        data['users'] = query('SELECT id,name,email,phone,role,created_at FROM users ORDER BY created_at DESC')
    elif u['role']=='shelter':
        data['pets']=query('SELECT * FROM pets WHERE shelter_id=%s ORDER BY created_at DESC',(u['id'],))
        data['applications']=query('SELECT a.*,p.name AS pet_name,usr.name AS applicant FROM adoption_applications a JOIN pets p ON p.id=a.pet_id JOIN users usr ON usr.id=a.user_id WHERE p.shelter_id=%s ORDER BY a.created_at DESC',(u['id'],))
    elif u['role']=='sitter':
        data['profile']=query('SELECT * FROM sitters WHERE user_id=%s',(u['id'],),one=True)
        data['bookings']=query('SELECT b.*,u.name AS owner_name FROM bookings b JOIN users u ON u.id=b.owner_id WHERE b.sitter_id=%s ORDER BY b.created_at DESC',(u['id'],))
    else:
        data['applications']=query('SELECT a.*,p.name AS pet_name FROM adoption_applications a JOIN pets p ON p.id=a.pet_id WHERE a.user_id=%s ORDER BY a.created_at DESC',(u['id'],))
        data['bookings']=query('SELECT b.*,u.name AS sitter_name FROM bookings b JOIN sitters s ON s.id=b.sitter_id JOIN users u ON u.id=s.user_id WHERE b.owner_id=%s ORDER BY b.created_at DESC',(u['id'],))
        data['saved']=query('SELECT p.* FROM saved_pets sp JOIN pets p ON p.id=sp.pet_id WHERE sp.user_id=%s',(u['id'],))
    data['events']=query("SELECT e.*,r.status AS my_status FROM event_rsvps r JOIN events e ON e.id=r.event_id WHERE r.user_id=%s AND r.status='Going' ORDER BY e.event_date",(u['id'],))
    return render_template('dashboard.html',data=data)

@app.route('/pets/add', methods=['POST'])
@roles('shelter', 'admin')
def add_pet():
    photo = None
    f = request.files.get('photo')

    try:
        if f and f.filename:
            if not allowed_file(f.filename):
                flash('Photo must be JPG, PNG or WebP.', 'danger')
                return redirect(url_for('dashboard'))
            photo = store_pet_photo(f)

        execute('''INSERT INTO pets(shelter_id,name,species,breed,age_months,sex,size,temperament,health_info,vaccination_info,good_with_kids,good_with_pets,needs_experienced_owner,location,description,photo) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
            (session['user_id'], request.form['name'], request.form['species'],
             request.form.get('breed'), int(request.form.get('age_months') or 0),
             request.form.get('sex', 'Unknown'), request.form.get('size', 'Medium'),
             request.form.get('temperament'), request.form.get('health_info'),
             request.form.get('vaccination_info'), bool(request.form.get('good_with_kids')),
             bool(request.form.get('good_with_pets')),
             bool(request.form.get('needs_experienced_owner')),
             request.form.get('location'), request.form.get('description'), photo))
        flash('Pet listing published.', 'success')
    except Exception:
        app.logger.exception('Could not publish pet listing')
        flash('Could not save pet. Check image storage configuration and database.', 'danger')

    return redirect(url_for('dashboard'))

@app.route('/pets/<int:pet_id>/edit', methods=['POST'])
@roles('shelter','admin')
def edit_pet(pet_id):
    if current_user()['role']=='admin':
        row=query('SELECT id FROM pets WHERE id=%s',(pet_id,),one=True)
    else:
        row=query('SELECT id FROM pets WHERE id=%s AND shelter_id=%s',(pet_id,session['user_id']),one=True)
    if not row: abort(404)
    status=request.form.get('status','Available')
    if status not in ('Available','Reserved','Adopted'): abort(400)
    if current_user()['role']=='admin':
        execute('UPDATE pets SET name=%s,location=%s,description=%s,health_info=%s,vaccination_info=%s,status=%s WHERE id=%s',
            (request.form.get('name','').strip(),request.form.get('location'),request.form.get('description'),request.form.get('health_info'),request.form.get('vaccination_info'),status,pet_id))
    else:
        execute('UPDATE pets SET name=%s,location=%s,description=%s,health_info=%s,vaccination_info=%s,status=%s WHERE id=%s AND shelter_id=%s',
            (request.form.get('name','').strip(),request.form.get('location'),request.form.get('description'),request.form.get('health_info'),request.form.get('vaccination_info'),status,pet_id,session['user_id']))
    flash('Pet profile updated.','success')
    return redirect(url_for('dashboard'))


@app.route('/pets/<int:pet_id>')
def pet_detail(pet_id):
    pet=query('SELECT p.*,u.name AS shelter_name,u.phone AS shelter_phone FROM pets p JOIN users u ON u.id=p.shelter_id WHERE p.id=%s',(pet_id,),one=True)
    if not pet: abort(404)
    saved=False
    if session.get('user_id'): saved=bool(query('SELECT id FROM saved_pets WHERE user_id=%s AND pet_id=%s',(session['user_id'],pet_id),one=True))
    return render_template('pet.html',pet=pet,saved=saved)

@app.route('/pets/<int:pet_id>/save',methods=['POST'])
@roles('owner')
def save_pet(pet_id):
    try: execute('INSERT INTO saved_pets(user_id,pet_id) VALUES(%s,%s)',(session['user_id'],pet_id)); flash('Pet saved to your favourites.','success')
    except pymysql.err.IntegrityError: flash('This pet is already saved.','info')
    return redirect(url_for('pet_detail',pet_id=pet_id))

@app.route('/pets/<int:pet_id>/apply',methods=['POST'])
@roles('owner')
def apply_pet(pet_id):
    pet=query("SELECT id,status,size,good_with_kids,good_with_pets,needs_experienced_owner FROM pets WHERE id=%s",(pet_id,),one=True)
    if not pet or pet['status']!='Available': flash('This pet is no longer available.','warning')
    else:
        try:
            home_type=request.form.get('home_type','House'); children=bool(request.form.get('has_children')); other_pets=bool(request.form.get('has_other_pets')); experience=request.form.get('experience','First-time')
            match_score=60
            if home_type=='Apartment' and pet['size']=='Large': match_score-=20
            if home_type=='House': match_score+=8
            if children: match_score += 10 if pet['good_with_kids'] else -25
            if other_pets: match_score += 10 if pet['good_with_pets'] else -20
            if experience=='First-time' and pet['needs_experienced_owner']: match_score-=20
            if experience=='Experienced': match_score+=10
            match_score=max(0,min(100,match_score))
            execute('INSERT INTO adoption_applications(pet_id,user_id,meeting_at,home_type,has_children,has_other_pets,experience,notes,match_score) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)',(pet_id,session['user_id'],request.form.get('meeting_at') or None,home_type,children,other_pets,experience,request.form.get('notes'),match_score)); flash(f'Application submitted. Your preference match guide is {match_score}/100. The shelter will review it.','success')
        except pymysql.err.IntegrityError: flash('You already applied for this pet or the selected meeting slot is taken.','danger')
    return redirect(url_for('pet_detail',pet_id=pet_id))

@app.route('/applications/<int:app_id>/status',methods=['POST'])
@roles('shelter')
def application_status(app_id):
    status=request.form.get('status'); allowed={'Pending','Confirmed','Declined','Adopted'}
    if status not in allowed: abort(400)
    approw=query('SELECT a.id,p.shelter_id FROM adoption_applications a JOIN pets p ON p.id=a.pet_id WHERE a.id=%s',(app_id,),one=True)
    if not approw or (current_user()['role']!='admin' and approw['shelter_id']!=session['user_id']): abort(403)
    execute('UPDATE adoption_applications SET status=%s,updated_at=NOW() WHERE id=%s',(status,app_id))
    if status=='Adopted': execute("UPDATE pets SET status='Adopted' WHERE id=(SELECT pet_id FROM adoption_applications WHERE id=%s)",(app_id,))
    flash('Application status updated.','success'); return redirect(url_for('dashboard'))

@app.route('/sitters')
def sitter_list():
    area=request.args.get('area',''); service=request.args.get('service','')
    sql='SELECT s.*,u.name,u.phone FROM sitters s JOIN users u ON u.id=s.user_id WHERE s.active=1'; args=[]
    if area: sql+=' AND s.areas LIKE %s'; args.append('%'+area+'%')
    if service: sql+=' AND s.services LIKE %s'; args.append('%'+service+'%')
    return render_template('sitters.html',sitters=query(sql+' ORDER BY s.price_per_day',args))

@app.route('/sitters/profile',methods=['POST'])
@roles('sitter')
def sitter_profile():
    execute('UPDATE sitters SET bio=%s,services=%s,areas=%s,price_per_day=%s,active=1 WHERE user_id=%s',(request.form.get('bio'),request.form.get('services'),request.form.get('areas'),max(0,float(request.form.get('price_per_day') or 0)),session['user_id']))
    flash('Sitter profile updated.','success'); return redirect(url_for('dashboard'))

@app.route('/sitters/<int:sitter_id>/book',methods=['POST'])
@roles('owner')
def book_sitter(sitter_id):
    start=request.form.get('start_date'); end=request.form.get('end_date')
    try:
        d1=date.fromisoformat(start); d2=date.fromisoformat(end)
        if d2<d1: raise ValueError()
        sitter=query('SELECT id,price_per_day FROM sitters WHERE id=%s AND active=1',(sitter_id,),one=True)
        if not sitter: abort(404)
        days=(d2-d1).days+1; total=days*float(sitter['price_per_day'])
        execute('INSERT INTO bookings(owner_id,sitter_id,start_date,end_date,days,total_amount,notes) VALUES(%s,%s,%s,%s,%s,%s,%s)',(session['user_id'],sitter_id,start,end,days,total,request.form.get('notes')))
        flash(f'Booking request sent. Estimated total: ₹{total:.2f}. No payment has been taken.','success')
    except ValueError: flash('Please select valid booking dates.','danger')
    except Exception: flash('Booking could not be created.','danger')
    return redirect(url_for('sitter_list'))

@app.route('/bookings/<int:booking_id>/status',methods=['POST'])
@roles('sitter')
def booking_status(booking_id):
    status=request.form.get('status')
    if status not in ('Accepted','Declined','Completed'): abort(400)
    row=query('SELECT b.id,s.user_id FROM bookings b JOIN sitters s ON s.id=b.sitter_id WHERE b.id=%s',(booking_id,),one=True)
    if not row or row['user_id']!=session['user_id']: abort(403)
    execute('UPDATE bookings SET status=%s,updated_at=NOW() WHERE id=%s',(status,booking_id)); flash('Booking updated.','success'); return redirect(url_for('dashboard'))

@app.route('/bookings/<int:booking_id>/review',methods=['POST'])
@roles('owner')
def review_booking(booking_id):
    b=query("SELECT b.id,b.status FROM bookings b WHERE b.id=%s AND b.owner_id=%s",(booking_id,session['user_id']),one=True)
    if not b or b['status']!='Completed': flash('You can review only completed bookings.','warning')
    else:
        try: execute('INSERT INTO sitter_reviews(booking_id,owner_id,rating,comment) VALUES(%s,%s,%s,%s)',(booking_id,session['user_id'],int(request.form['rating']),request.form.get('comment'))); flash('Thank you for your review.','success')
        except pymysql.err.IntegrityError: flash('A review has already been submitted for this booking.','warning')
    return redirect(url_for('dashboard'))

@app.route('/events')
def event_list():
    events=query("SELECT e.*,u.name AS host_name,(SELECT COUNT(*) FROM event_rsvps r WHERE r.event_id=e.id AND r.status='Going') AS joined FROM events e JOIN users u ON u.id=e.host_id WHERE e.event_date>=CURDATE() ORDER BY e.event_date")
    return render_template('events.html',events=events)

@app.route('/events/create',methods=['POST'])
@login_required
def create_event():
    try:
        execute('INSERT INTO events(host_id,title,description,location,event_date,capacity) VALUES(%s,%s,%s,%s,%s,%s)',(session['user_id'],request.form['title'],request.form.get('description'),request.form['location'],request.form['event_date'],max(2,int(request.form.get('capacity') or 2))))
        flash('Event created.','success')
    except Exception: flash('Could not create event.','danger')
    return redirect(url_for('event_list'))

@app.route('/events/<int:event_id>/rsvp',methods=['POST'])
@login_required
def rsvp_event(event_id):
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT capacity FROM events WHERE id=%s FOR UPDATE',(event_id,)); ev=cur.fetchone()
            if not ev: abort(404)
            cur.execute("SELECT COUNT(*) AS n FROM event_rsvps WHERE event_id=%s AND status='Going'",(event_id,)); count=cur.fetchone()['n']
            cur.execute('SELECT id FROM event_rsvps WHERE event_id=%s AND user_id=%s',(event_id,session['user_id'])); existing=cur.fetchone()
            if existing: cur.execute("UPDATE event_rsvps SET status='Going' WHERE id=%s",(existing['id'],))
            elif count>=ev['capacity']: flash('Sorry, this event is full.','warning'); conn.rollback(); return redirect(url_for('event_list'))
            else: cur.execute("INSERT INTO event_rsvps(event_id,user_id,status) VALUES(%s,%s,'Going')",(event_id,session['user_id']))
        conn.commit(); flash('You are registered for this event.','success')
    except Exception: conn.rollback(); flash('Could not register for event.','danger')
    finally: conn.close()
    return redirect(url_for('event_list'))

@app.route('/events/<int:event_id>/cancel',methods=['POST'])
@login_required
def cancel_rsvp(event_id):
    execute("UPDATE event_rsvps SET status='Cancelled' WHERE event_id=%s AND user_id=%s",(event_id,session['user_id'])); flash('RSVP cancelled.','success'); return redirect(url_for('dashboard'))

@app.route('/assistant')
@login_required
def assistant(): return render_template('assistant.html')

@app.route('/api/assistant',methods=['POST'])
@login_required
def assistant_api():
    body = request.get_json(silent=True) or {}
    message = str(body.get('message', '')).strip()[:2000]
    mode = str(body.get('mode', 'training')).lower()
    if not message:
        return jsonify(error='Please enter a question.'), 400

    emergency = [
        'cannot breathe', 'not breathing', 'seizure', 'unconscious',
        'heavy bleeding', 'poison', 'poisoned', 'hit by car', 'choking',
        'collapsed'
    ]
    if any(term in message.lower() for term in emergency):
        return jsonify(answer='URGENT: This may be a veterinary emergency. Contact the nearest emergency veterinarian or animal hospital immediately. Do not wait for online advice. Keep your pet calm and follow the veterinarian’s instructions.')

    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        return jsonify(error='Gemini AI is not configured. Add GEMINI_API_KEY in Vercel Environment Variables and redeploy.'), 503

    system = {
        'training': 'You are PetConnect pet training helper. Give humane, positive-reinforcement training advice only. Never recommend punishment, fear, or pain.',
        'health': 'You provide general pet health information only. Do not diagnose, prescribe medicine, or give doses. Encourage a veterinarian for symptoms or concerns. Emergencies require immediate veterinary care.',
        'app': 'You are PetConnect app help. Explain adoption applications, sitter bookings, events, account roles and app navigation. Do not invent app records.'
    }.get(mode, 'You are a safe and helpful PetConnect pet-care assistant.')

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=45000))
        response = client.models.generate_content(
            model=os.getenv('GEMINI_MODEL', 'gemini-2.5-flash'),
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=700
            )
        )
        answer = (response.text or '').strip()
        if not answer:
            return jsonify(error='Gemini returned an empty response. Please try again.'), 502
        return jsonify(answer=answer)
    except Exception:
        app.logger.exception('Gemini assistant API error')
        return jsonify(error='Gemini AI could not respond. Check the GEMINI_API_KEY, model availability and Vercel function logs.'), 502

@app.route('/nearby')
def nearby():
    return render_template('nearby.html')


@app.route('/help')
def help_page():
    return render_template('help.html')
@app.route('/health')
@app.route('/api/health')
def health():
    return jsonify(status='ok', app='PetConnect')

@app.errorhandler(403)
def forbidden(e): return render_template('error.html',code=403,message='You do not have permission to access this page.'),403
@app.errorhandler(404)
def not_found(e): return render_template('error.html',code=404,message='The page or record was not found.'),404

if __name__=='__main__':
    if os.getenv('INIT_DB','0')=='1': init_db()
    app.run(host='127.0.0.1',port=int(os.getenv('PORT','5000')),debug=os.getenv('FLASK_DEBUG','0')=='1')
