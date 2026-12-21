from flask import Flask, render_template, request, redirect, url_for, session, flash
import psycopg
from psycopg.rows import dict_row
from flask import g, abort, send_file
from dotenv import load_dotenv
from PIL import Image
from io import BytesIO
import secrets
import re
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os

load_dotenv()
app = Flask(__name__)
app.secret_key = os.environ['SECRET_KEY']
app.config.update(MAX_CONTENT_LENGTH=6*1024*1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','1') == '1')

def db():
    if 'db' not in g:
        g.db = psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row)
    return g.db

@app.teardown_appcontext
def close_db(error):
    conn = g.pop('db', None)
    if conn is not None:
        conn.close()

@app.context_processor
def template_values():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_urlsafe(32)
    return dict(csrf_token=session['_csrf'], current_year=datetime.now().year)

@app.before_request
def csrf_protect():
    if request.method == 'POST':
        token = session.get('_csrf', '')
        if not token or not secrets.compare_digest(token, request.form.get('_csrf','')):
            abort(400)

@app.after_request
def security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    return response

# Decorator to protect routes
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Route for the homepage, which is protected by login
@app.route('/')
@login_required
def home():
    return render_template('home.html')

# Route for the about page
@app.route('/about')
@login_required
def about():
    return render_template('about.html')

# Route for the portfolio page
@app.route('/portfolio')
@login_required
def portfolio():
    try:
        cur = db().cursor()
        # Fetch only the projects that belong to the logged-in user (user_id)
        cur.execute("SELECT id, title, description, image_url, created_at FROM projects WHERE user_id = %s ORDER BY created_at DESC", (session['user_id'],))
        projects = cur.fetchall()
        cur.close()

        if not projects:
            flash("You don't have any projects yet.")
        
        return render_template('portfolio.html', projects=projects)
    except Exception:
        app.logger.exception("Database request failed")
        flash("Unable to load projects.")
        return redirect(url_for('home'))

# Route for the contact page
@app.route('/contact', methods=['GET', 'POST'])
@login_required
def contact():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        message = request.form['message']

        # Simple form validation
        if not name or not email or not message:
            flash("All fields are required.")
            return render_template('contact.html')

        try:
            cur = db().cursor()
            cur.execute("INSERT INTO messages (name, email, message) VALUES (%s, %s, %s)", 
                        (name, email, message))
            db().commit()
            cur.close()
            flash("Message sent successfully!")
            return redirect(url_for('contact_success'))
        except Exception:
            app.logger.exception("Contact failed")
            flash("Unable to send message.")
            return redirect(url_for('contact'))

    return render_template('contact.html')

@app.route('/contact_success')
def contact_success():
    return "Thank you for your message!"

# Route for the login page
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('home'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        try:
            cur = db().cursor()
            cur.execute("SELECT * FROM users WHERE username = %s", (username,))
            user = cur.fetchone()
            cur.close()

            if user and check_password_hash(user['password'], password):
                session.clear()
                session['user_id'] = user['id']
                session['username'] = user['username']
                flash("Login successful!", "success")
                return redirect(url_for('home'))
            else:
                flash("Invalid username or password.", "error")

        except Exception:
            app.logger.exception("Login failed")
            flash("Unable to log in.", "error")
    return render_template('login.html')

# Route for the logout page
@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for('login'))

# Route for registration page
@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('home'))

    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')

        # Check for empty fields
        if not username or not email or not password or not re.fullmatch(r"\S{8,80}", username) or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email)>254 or not re.fullmatch(r"(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,128}", password):
            flash("Please enter a valid username, email and strong password.")
            return render_template('register.html')

        try:
            cur = db().cursor()
            cur.execute("SELECT * FROM users WHERE username = %s OR email = %s", (username, email))
            existing_user = cur.fetchone()

            if existing_user:
                flash("Username or Email already exists. Please choose a different one.")
                return render_template('register.html')

            hashed_password = generate_password_hash(password)
            cur.execute("INSERT INTO users (username, email, password) VALUES (%s, %s, %s)", 
                        (username, email, hashed_password))
            db().commit()
            cur.close()

            flash("Registration successful! Please log in.")
            return redirect(url_for('login'))
        except Exception:
            app.logger.exception("Database request failed")
            flash("Request failed.")
            return redirect(url_for('register'))

    return render_template('register.html')

# Route for adding new project
@app.route('/add_project', methods=['GET', 'POST'])
@login_required
def add_project():
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        
        if not title.strip() or not description.strip() or len(title)>200 or len(description)>20000:
            flash('Please enter a valid title and description.')
            return render_template('add_project.html')
        image_file = request.files.get('image')
        image_data = image_type = image_url = None
        if image_file and image_file.filename:
            try:
                raw = image_file.read()
                if len(raw)>5*1024*1024:
                    raise ValueError('Image too large')
                with Image.open(BytesIO(raw)) as im:
                    if im.format not in ('JPEG','PNG','GIF') or im.width*im.height>16000000:
                        raise ValueError('Invalid image')
                    im.verify()
                with Image.open(BytesIO(raw)) as im:
                    output = BytesIO()
                    im.convert('RGBA').save(output, format='PNG')
                    image_data = output.getvalue()
                if len(image_data)>5*1024*1024:
                    raise ValueError('Image too large')
                image_type = 'image/png'
                image_url = 'stored'
            except Exception:
                flash('Choose a valid JPG, PNG or GIF image under 5 MB.')
                return render_template('add_project.html')

        # Insert the project details into the database
        try:
            cur = db().cursor()
            cur.execute("INSERT INTO projects (user_id, title, description, image_url, image_data, image_type) VALUES (%s, %s, %s, %s, %s, %s)",
                        (session['user_id'], title, description, image_url, image_data, image_type))
            db().commit()
            cur.close()

            flash('Project added successfully!', 'success')
            return redirect(url_for('portfolio'))

        except Exception:
            app.logger.exception("Project save failed")
            flash("Unable to save project.", "danger")
            return redirect(url_for('portfolio'))

    return render_template('add_project.html')

# Route for viewing a specific project
@app.route('/project/<int:project_id>')
@login_required
def view_project(project_id):
    try:
        cur = db().cursor()
        cur.execute("SELECT id, title, description, image_url, created_at FROM projects WHERE id = %s AND user_id = %s", (project_id, session['user_id']))
        project = cur.fetchone()
        cur.close()

        if project:
            return render_template('view_project.html', project=project)
        else:
            flash("Project not found or you don't have permission to view it.")
            return redirect(url_for('portfolio'))

    except Exception:
        app.logger.exception("Database request failed")
        flash("Request failed.")
        return redirect(url_for('portfolio'))

@app.route('/project/<int:project_id>/image')
@login_required
def project_image(project_id):
    with db().cursor() as cur:
        cur.execute('SELECT image_data, image_type FROM projects WHERE id=%s AND user_id=%s', (project_id, session['user_id']))
        row = cur.fetchone()
    if not row or not row['image_data']:
        abort(404)
    response = send_file(BytesIO(row['image_data']), mimetype=row['image_type'])
    response.headers['Cache-Control'] = 'private, no-store'
    return response

if __name__ == '__main__':
    app.run(debug=False)

