from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3, os
from werkzeug.utils import secure_filename
import pandas as pd
from docx import Document
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'csv', 'xlsx', 'xls', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ----------------- DATABASE -----------------
def init_db():
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, email TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS timetables
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, filename TEXT, file_path TEXT, upload_date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS timetable_entries
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, timetable_id INTEGER, day TEXT, time TEXT, subject TEXT, room TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS locations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, type TEXT, description TEXT, latitude REAL, longitude REAL)''')
    
    # Insert sample locations if empty
    c.execute("SELECT COUNT(*) FROM locations")
    if c.fetchone()[0] == 0:
        sample_locations = [
            ('Main Library', 'Academic', 'Central library with study areas', -0.3896, 36.0895),
            ('Student Center', 'Student Services', 'Cafeteria and student activities', -0.3900, 36.0900),
            ('Science Complex', 'Academic', 'Science labs and lecture halls', -0.3910, 36.0910),
            ('Admin Block', 'Administration', 'Main administrative offices', -0.3880, 36.0880),
            ('Health Center', 'Medical', 'Campus medical services', -0.3920, 36.0920)
        ]
        c.executemany("INSERT INTO locations (name, type, description, latitude, longitude) VALUES (?, ?, ?, ?, ?)", sample_locations)
    
    conn.commit()
    conn.close()

# ----------------- HELPERS -----------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def parse_timetable_file(file_path, filename):
    try:
        if filename.endswith('.csv'):
            df = pd.read_csv(file_path)
        elif filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file_path)
        elif filename.endswith('.docx'):
            doc = Document(file_path)
            data = []
            for table in doc.tables:
                for row in table.rows[1:]:
                    data.append({
                        'day': row.cells[0].text.strip(),
                        'time': row.cells[1].text.strip(),
                        'subject': row.cells[2].text.strip(),
                        'room': row.cells[3].text.strip()
                    })
            return data
        else:
            return None

        entries = []
        for _, row in df.iterrows():
            entries.append({
                'day': str(row.get('Day', row.get('DAY', ''))),
                'time': str(row.get('Time', row.get('TIME', ''))),
                'subject': str(row.get('Subject', row.get('SUBJECT', ''))),
                'room': str(row.get('Room', row.get('ROOM', ''))),
            })
        return entries
    except Exception as e:
        print(f"Error parsing file: {e}")
        return None

def get_chatbot_response(user_message, user_id=None):
    if not user_id:
        return ["Please log in to access your timetable."]

    timetable_keywords = ["timetable", "schedule", "class", "subject"]
    location_keywords = ["where", "location", "find", "locate", "directions"]

    if any(k in user_message.lower() for k in timetable_keywords):
        conn = sqlite3.connect("students.db")
        cursor = conn.cursor()
        match_subject = None
        words = user_message.lower().split()
        for word in words:
            cursor.execute("""SELECT DISTINCT subject FROM timetable_entries
                              JOIN timetables t ON timetable_entries.timetable_id = t.id
                              WHERE t.user_id = ?""", (user_id,))
            subjects = [row[0].lower() for row in cursor.fetchall()]
            for subj in subjects:
                if word in subj.lower():
                    match_subject = subj
                    break

        if match_subject:
            cursor.execute("""SELECT day, time, subject, room FROM timetable_entries
                              JOIN timetables t ON timetable_entries.timetable_id = t.id
                              WHERE t.user_id = ? AND subject LIKE ?""",
                           (user_id, f"%{match_subject}%"))
        else:
            cursor.execute("""SELECT day, time, subject, room FROM timetable_entries
                              JOIN timetables t ON timetable_entries.timetable_id = t.id
                              WHERE t.user_id = ?""", (user_id,))

        results = cursor.fetchall()
        conn.close()
        if results:
            response = "📅 *YOUR TIMETABLE*\n"
            for day, time, subject, room in results:
                response += f"\n📌 *{day}*\n ⏱ {time} → {subject} ({room})\n"
            return [response]
        else:
            return ["No timetable entries found for your query."]

    elif any(k in user_message.lower() for k in location_keywords):
        conn = sqlite3.connect("students.db")
        cursor = conn.cursor()
        cursor.execute("SELECT name, type, description, latitude, longitude FROM locations")
        locations = cursor.fetchall()
        conn.close()
        matches = []
        for name, type_, desc, lat, lng in locations:
            if name.lower() in user_message.lower():
                matches.append(f"{name} ({type_}): {desc} - [Map]({lat},{lng})")
        if matches:
            return matches
        else:
            return ["Sorry, I couldn't find that location on campus."]

    return ["I'm not sure about that. You can ask about your timetable or campus locations."]

# ----------------- ROUTES -----------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('students.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
        user = c.fetchone()
        conn.close()
        if user:
            session['user_id'] = user[0]
            session['username'] = user[1]
            return redirect(url_for('home'))
        flash('Invalid credentials', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        email = request.form['email']
        conn = sqlite3.connect('students.db')
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username,password,email) VALUES (?,?,?)", (username,password,email))
            conn.commit()
            flash('Registration successful!','success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists','error')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/home')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('home.html', username=session['username'])

@app.route('/chatbot', methods=['GET','POST'])
def chatbot():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        user_message = request.json['message']
        responses = get_chatbot_response(user_message, session['user_id'])
        return jsonify({'responses': responses})
    return render_template('chatbot.html')

@app.route('/timetable')
def timetable():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('timetable.html', username=session['username'])

@app.route('/campus_map')
def campus_map():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('campus_map.html', username=session['username'])

@app.route('/directions')
def directions():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('directions.html', username=session['username'])

@app.route('/students')
def students():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('students.html', username=session['username'])

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ----------------- RUN -----------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True)