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
    
    # Create tables with updated schema
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, email TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS timetables
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, filename TEXT, file_path TEXT, upload_date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS timetable_entries
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, timetable_id INTEGER, day TEXT, time TEXT, subject TEXT, room TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS locations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  name TEXT, 
                  type TEXT, 
                  description TEXT, 
                  latitude REAL, 
                  longitude REAL, 
                  map_link TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  name TEXT NOT NULL, 
                  course TEXT NOT NULL, 
                  year INTEGER NOT NULL, 
                  email TEXT NOT NULL)''')
    
    # Insert basic locations (simplified version)
    c.execute("SELECT COUNT(*) FROM locations")
    if c.fetchone()[0] == 0:
        locations = [
            # Academic Buildings
            ('Main Library', 'library', 'Central library with study spaces and computer labs', -0.3896, 36.0970, 'https://maps.google.com/?q=-0.3896,36.0970'),
            ('Science Complex', 'academic', 'Science laboratories and lecture rooms', -0.3900, 36.0975, 'https://maps.google.com/?q=-0.3900,36.0975'),
            ('Academic Block A', 'academic', 'Main lecture theaters and classrooms', -0.3898, 36.0968, 'https://maps.google.com/?q=-0.3898,36.0968'),
            ('LT1', 'lecture_theater', 'Main lecture theater - capacity 200 students', -0.3897, 36.0969, 'https://maps.google.com/?q=-0.3897,36.0969'),
            ('LT2', 'lecture_theater', 'Large lecture theater - capacity 150 students', -0.3896, 36.0971, 'https://maps.google.com/?q=-0.3896,36.0971'),
            ('Administration Block', 'administration', 'Main administrative offices', -0.3890, 36.0973, 'https://maps.google.com/?q=-0.3890,36.0973'),
            ('Main Cafeteria', 'cafeteria', 'Main dining hall and food court', -0.3905, 36.0978, 'https://maps.google.com/?q=-0.3905,36.0978'),
            ('Health Center', 'medical', 'University clinic and medical services', -0.3906, 36.0980, 'https://maps.google.com/?q=-0.3906,36.0980'),
            ('Sports Complex', 'sports', 'Gymnasium and sports facilities', -0.3910, 36.0982, 'https://maps.google.com/?q=-0.3910,36.0982'),
        ]
        
        c.executemany("INSERT INTO locations (name, type, description, latitude, longitude, map_link) VALUES (?, ?, ?, ?, ?, ?)", locations)
    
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

    user_message_lower = user_message.lower()
    
    # Greeting responses
    greeting_keywords = ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"]
    if any(k in user_message_lower for k in greeting_keywords):
        return [
            "Hello! I'm your Kabarak University assistant. 🌟",
            "I can help you find locations with interactive maps, check your timetable, or answer questions about campus facilities.",
            "What would you like to know?"
        ]

    # Map and location queries
    map_keywords = ["map", "navigation", "directions", "how to get", "where to find", "location of"]
    location_keywords = ["where", "location", "find", "locate", "directions to"]
    
    if any(k in user_message_lower for k in location_keywords + map_keywords):
        conn = sqlite3.connect("students.db")
        cursor = conn.cursor()
        
        # Safe query for locations
        cursor.execute("SELECT name, type, description, latitude, longitude, map_link FROM locations")
        locations = cursor.fetchall()
        conn.close()
        
        matches = []
        map_responses = []
        
        for name, type_, desc, lat, lng, map_link in locations:
            # Check if location name is mentioned in the query
            if name.lower() in user_message_lower:
                icon = get_location_icon(type_)
                matches.append({
                    'name': name,
                    'icon': icon,
                    'description': desc,
                    'map_link': map_link,
                    'coordinates': f"{lat},{lng}",
                    'latitude': lat,
                    'longitude': lng
                })
        
        if matches:
            for match in matches:
                map_responses.append(
                    f"{match['icon']} **{match['name']}**\n"
                    f"📝 {match['description']}\n"
                    f"📍 Coordinates: {match['latitude']:.4f}, {match['longitude']:.4f}\n"
                    f"🗺️ [View on Google Maps]({match['map_link']})\n"
                    f"🚶 [Get Directions](/get_directions/{match['name'].replace(' ', '_')})"
                )
            return map_responses
        else:
            return [
                "I couldn't find that specific location.",
                "Try asking about: Library, Cafeteria, Lecture Theaters, Admin Offices, Health Center, etc.",
                "Or be more specific like: 'Where is LT1?' or 'Location of main library'"
            ]

    # Timetable queries
    timetable_keywords = ["timetable", "schedule", "class", "subject", "lecture", "when is", "what time"]
    if any(k in user_message_lower for k in timetable_keywords):
        conn = sqlite3.connect("students.db")
        cursor = conn.cursor()
        
        cursor.execute("""SELECT day, time, subject, room FROM timetable_entries
                          JOIN timetables t ON timetable_entries.timetable_id = t.id
                          WHERE t.user_id = ?""", (user_id,))

        results = cursor.fetchall()
        conn.close()
        
        if results:
            response = "📅 **YOUR TIMETABLE**\n\n"
            for day, time, subject, room in results:
                response += f"**{day}**\n⏰ {time} → {subject} (Room: {room})\n\n"
            return [response]
        else:
            return [
                "I couldn't find any timetable entries.",
                "You can upload your timetable file in the Timetable section to get personalized schedule information."
            ]

    # Interactive map request
    if "interactive map" in user_message_lower or "campus map" in user_message_lower:
        return [
            "🗺️ **Interactive Campus Map**",
            "You can view the full interactive campus map here:",
            "[Open Campus Map](/campus_map)",
            "The map shows all buildings, lecture halls, and facilities with real-time navigation."
        ]

    # Help command
    if "help" in user_message_lower or "what can you do" in user_message_lower:
        return [
            "🤖 **I can help you with:**",
            "📍 **Interactive Maps** - Find locations with Google Maps integration",
            "🗺️ **Campus Navigation** - Get directions to any building",
            "📅 **Timetable Info** - Check your class schedule",
            "🏛️ **Campus Facilities** - Learn about university services",
            "\n**Try asking:**",
            "• 'Where is the library?'",
            "• 'Show me LT1 on map'",
            "• 'Directions to cafeteria'",
            "• 'Interactive campus map'"
        ]

    return [
        "I'm not sure I understand. I can help you with:",
        "• Interactive campus maps and navigation 🗺️",
        "• Finding locations with Google Maps 📍", 
        "• Checking your timetable 📅",
        "• Campus facility information 🏛️",
        "\nTry asking something like: 'Where is the cafeteria?' or 'Show me library on map'"
    ]

def get_location_icon(location_type):
    icons = {
        'library': '📚',
        'academic': '🏫', 
        'lecture_theater': '🎓',
        'administration': '🏢',
        'cafeteria': '🍽️',
        'student_services': '👥',
        'medical': '🏥',
        'sports': '⚽',
        'religious': '⛪',
        'residence': '🏠',
        'campus': '🌆',
        'research': '🔬'
    }
    return icons.get(location_type, '📍')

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

@app.route('/timetable', methods=['GET', 'POST'])
def timetable():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    
    if request.method == 'POST':
        if 'timetable_file' not in request.files:
            flash('No file selected', 'error')
            return redirect(request.url)
        
        file = request.files['timetable_file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            upload_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c.execute("INSERT INTO timetables (user_id, filename, file_path, upload_date) VALUES (?, ?, ?, ?)",
                     (session['user_id'], filename, file_path, upload_date))
            timetable_id = c.lastrowid
            
            entries = parse_timetable_file(file_path, filename)
            if entries:
                for entry in entries:
                    c.execute("INSERT INTO timetable_entries (timetable_id, day, time, subject, room) VALUES (?, ?, ?, ?, ?)",
                             (timetable_id, entry['day'], entry['time'], entry['subject'], entry['room']))
            
            conn.commit()
            flash('Timetable uploaded successfully!', 'success')
        else:
            flash('Invalid file type. Please upload CSV, Excel, or Word documents.', 'error')
    
    c.execute("""SELECT t.id, t.filename, t.upload_date, te.day, te.time, te.subject, te.room 
                 FROM timetables t 
                 LEFT JOIN timetable_entries te ON t.id = te.timetable_id 
                 WHERE t.user_id = ? 
                 ORDER BY t.upload_date DESC""", (session['user_id'],))
    timetable_data = c.fetchall()
    conn.close()
    
    return render_template('timetable.html', timetable=timetable_data, username=session['username'])

@app.route('/delete_timetable/<int:timetable_id>')
def delete_timetable(timetable_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    
    c.execute("SELECT file_path FROM timetables WHERE id = ? AND user_id = ?", 
              (timetable_id, session['user_id']))
    result = c.fetchone()
    
    if result:
        file_path = result[0]
        if os.path.exists(file_path):
            os.remove(file_path)
        
        c.execute("DELETE FROM timetable_entries WHERE timetable_id = ?", (timetable_id,))
        c.execute("DELETE FROM timetables WHERE id = ?", (timetable_id,))
        conn.commit()
        flash('Timetable deleted successfully!', 'success')
    
    conn.close()
    return redirect(url_for('timetable'))

# @app.route('/students')
# def students():
#     if 'user_id' not in session:
#         return redirect(url_for('login'))
   
#     conn = sqlite3.connect('students.db')
#     c = conn.cursor()
#     c.execute("SELECT * FROM students")
#     students_data = c.fetchall()
#     conn.close()
    
#     return render_template('students.html', students=students_data, username=session['username'])

# @app.route('/add_student', methods=['GET', 'POST'])
# def add_student():
#     if 'user_id' not in session:
#         return redirect(url_for('login'))
    
#     if request.method == 'POST':
#         name = request.form['name']
#         course = request.form['course']
#         year = request.form['year']
#         email = request.form['email']
        
#         conn = sqlite3.connect('students.db')
#         c = conn.cursor()
#         c.execute("INSERT INTO students (name, course, year, email) VALUES (?, ?, ?, ?)",
#                  (name, course, year, email))
#         conn.commit()
#         conn.close()
#         flash('Student added successfully!', 'success')
#         return redirect(url_for('students'))
    
#     return render_template('add_student.html', username=session['username'])

# @app.route('/profile')
# def profile():
#     if 'user_id' not in session:
#         return redirect(url_for('login'))
    
#     conn = sqlite3.connect('students.db')
#     c = conn.cursor()
#     c.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],))
#     user_data = c.fetchone()
#     conn.close()
    
#     return render_template('profile.html', user=user_data, username=session['username'])

@app.route('/campus_map')
def campus_map():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    c.execute("SELECT name, type, latitude, longitude, description FROM locations")
    locations = c.fetchall()
    conn.close()
    
    return render_template('campus_map.html', locations=locations, username=session['username'])

@app.route('/get_directions/<location_name>')
def get_directions_route(location_name):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    location_name = location_name.replace('_', ' ')
    
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    c.execute("SELECT name, latitude, longitude FROM locations WHERE name = ?", (location_name,))
    destination = c.fetchone()
    conn.close()
    
    if destination:
        return render_template('directions.html',
                             start_name="Main Gate",
                             destination_name=destination[0],
                             directions={
                                 'distance': 'Approx 500m',
                                 'duration': '5-10 min walk',
                                 'steps': [
                                     {'instruction': 'Start from Main Gate', 'distance': '0 m', 'duration': '0 min'},
                                     {'instruction': 'Walk towards the main pathway', 'distance': '200 m', 'duration': '3 min'},
                                     {'instruction': f'Continue to {destination[0]}', 'distance': '300 m', 'duration': '5 min'}
                                 ]
                             },
                             username=session['username'])
    
    flash('Could not generate directions for that location', 'error')
    return redirect(url_for('campus_map'))

@app.route('/get_location/<location_name>')
def get_location(location_name):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'})
    
    conn = sqlite3.connect('students.db')
    c = conn.cursor()
    c.execute("SELECT name, type, description, latitude, longitude, map_link FROM locations WHERE name = ?", (location_name,))
    location = c.fetchone()
    conn.close()
    
    if location:
        return jsonify({
            'name': location[0],
            'type': location[1],
            'description': location[2],
            'latitude': location[3],
            'longitude': location[4],
            'map_link': location[5]
        })
    else:
        return jsonify({'error': 'Location not found'})

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ----------------- RUN -----------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True)