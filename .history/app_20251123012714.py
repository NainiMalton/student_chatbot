from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3, os
import random
import json
import re
from werkzeug.utils import secure_filename
import pandas as pd
from docx import Document
from datetime import datetime
import requests  # For Rasa integration

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

# RASA CONFIGURATION
RASA_SERVER_URL = "http://localhost:5005/webhooks/rest/webhook"

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'csv', 'xlsx', 'xls', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Load your intents (as fallback)
def load_intents():
    try:
        with open('intents.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {"intents": []}

intents_data = load_intents()

# ----------------- DATABASE SETUP ----------------- 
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
    
    # Insert sample locations if empty
    c.execute("SELECT COUNT(*) FROM locations")
    if c.fetchone()[0] == 0:
        locations = [
            ('Main Library', 'library', 'Central library with study spaces', -0.3896, 36.0970, 'https://maps.google.com/?q=-0.3896,36.0970'),
            ('Science Complex', 'academic', 'Science laboratories', -0.3900, 36.0975, 'https://maps.google.com/?q=-0.3900,36.0975'),
            ('Main Cafeteria', 'cafeteria', 'Main dining hall', -0.3905, 36.0978, 'https://maps.google.com/?q=-0.3905,36.0978'),
        ]
        c.executemany("INSERT INTO locations (name, type, description, latitude, longitude, map_link) VALUES (?, ?, ?, ?, ?, ?)", locations)
    
    conn.commit()
    conn.close()

# ----------------- RASA INTEGRATION -----------------
def get_rasa_response(user_message, user_id):
    """Get response from Rasa backend"""
    try:
        response = requests.post(
            RASA_SERVER_URL,
            json={
                "sender": str(user_id),
                "message": user_message
            },
            timeout=10
        )
        
        if response.status_code == 200:
            rasa_data = response.json()
            if rasa_data:
                return [rasa_data[0]['text']]
            else:
                return None
        else:
            print(f"Rasa API error: {response.status_code}")
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"Rasa connection error: {e}")
        return None

def get_chatbot_response(user_message, user_id=None):
    """Enhanced chatbot that tries Rasa first, falls back to existing system"""
    if not user_id:
        return ["Please log in to access your timetable."]

    print(f"🎯 User message: '{user_message}'")
    
    # FIRST TRY RASA BACKEND
    rasa_response = get_rasa_response(user_message, user_id)
    if rasa_response:
        print(f"🤖 Rasa response: {rasa_response}")
        return rasa_response
    
    # FALLBACK TO YOUR EXISTING SYSTEM
    print("🔄 Rasa unavailable, using fallback system")
    return ["I'm here to help! You can ask me about your timetable, campus locations, or other student services."]

# ----------------- ROUTES -----------------
@app.route("/")
def index():
    return render_template("index.html")
@app.route("/test_page")
def test_page():
    return "<h1>Template is visible</h1>"


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        email = request.form["email"]
        conn = sqlite3.connect("students.db")
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username, password, email) VALUES (?, ?, ?)", 
                     (username, password, email))
            conn.commit()
            flash("Registration successful!", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Username already exists", "error")
        finally:
            conn.close()
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = sqlite3.connect("students.db")
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
        user = c.fetchone()
        conn.close()
        if user:
            session["user_id"] = user[0]
            session["username"] = user[1]
            return redirect(url_for("home"))
        flash("Invalid credentials", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/home")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("home.html", username=session["username"])

@app.route("/chatbot", methods=["GET", "POST"])
def chatbot():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            user_message = request.json["message"]
            responses = get_chatbot_response(user_message, session["user_id"])
            return jsonify({"responses": responses})
        except Exception as e:
            return jsonify({"responses": ["Sorry, something went wrong. Please try again."]})
    return render_template("chatbot.html")

@app.route("/timetable", methods=["GET", "POST"])
def timetable():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    
    if request.method == "POST":
        if "timetable_file" not in request.files:
            flash("No file selected", "error")
            return redirect(request.url)
        
        file = request.files["timetable_file"]
        if file.filename == "":
            flash("No file selected", "error")
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(file_path)
            
            upload_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c.execute("INSERT INTO timetables (user_id, filename, file_path, upload_date) VALUES (?, ?, ?, ?)",
                     (session["user_id"], filename, file_path, upload_date))
            conn.commit()
            flash("Timetable uploaded successfully!", "success")
        else:
            flash("Invalid file type", "error")
    
    c.execute("SELECT * FROM timetables WHERE user_id=?", (session["user_id"],))
    timetables = c.fetchall()
    conn.close()
    
    return render_template("timetable.html", timetables=timetables, username=session["username"])

@app.route("/campus_map")
def campus_map():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    c.execute("SELECT * FROM locations")
    locations = c.fetchall()
    conn.close()
    
    return render_template("campus_map.html", locations=locations, username=session["username"])

@app.route("/get", methods=["POST"])
def get_bot_response():
    if "user_id" not in session:
        return jsonify({"response": "Please log in first"})
    
    userText = request.json["msg"]
    responses = get_chatbot_response(userText, session["user_id"])
    return jsonify({"response": responses[0] if responses else "I'm not sure how to help with that."})

@app.route("/students")
def students():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    c.execute("SELECT * FROM students")
    students_data = c.fetchall()
    conn.close()
    
    return render_template("students.html", students=students_data, username=session["username"])

@app.route("/add_student", methods=["GET", "POST"])
def add_student():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    if request.method == "POST":
        name = request.form["name"]
        course = request.form["course"]
        year = request.form["year"]
        email = request.form["email"]
        
        conn = sqlite3.connect("students.db")
        c = conn.cursor()
        c.execute("INSERT INTO students (name, course, year, email) VALUES (?, ?, ?, ?)",
                 (name, course, year, email))
        conn.commit()
        conn.close()
        
        flash("Student added successfully!", "success")
        return redirect(url_for("students"))
    
    return render_template("add_student.html", username=session["username"])
@app.route("/test")
def test():
    return render_template("index.html")

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
print("🚀 Registered Routes:")
for rule in app.url_map.iter_rules():
    print(rule)

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)