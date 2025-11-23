from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
import json
import random
import os

app = Flask(__name__)
app.secret_key = "your_secret_key_here"  # for user sessions

# ------------------- DATABASE SETUP -------------------
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///students.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# ------------------- STUDENT MODEL -------------------
class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    course = db.Column(db.String(100), nullable=False)

    def __repr__(self):
        return f"<Student {self.name}>"

# ------------------- LOAD CHATBOT INTENTS -------------------
with open("intents.json") as f:
    intents = json.load(f)

# ------------------- USER REGISTRATION STORAGE -------------------
USERS_FILE = "users.json"
if not os.path.exists(USERS_FILE):
    with open(USERS_FILE, "w") as f:
        json.dump({}, f)

# ------------------- ROUTES -------------------

@app.route("/")
def home():
    if "username" in session:
        return render_template("index.html", username=session["username"])
    return redirect(url_for("login"))

# ---------- REGISTER ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.form
        username = data.get("username")
        password = data.get("password")

        with open(USERS_FILE) as f:
            users = json.load(f)

        if username in users:
            return "Username already exists. Try another."

        users[username] = password
        with open(USERS_FILE, "w") as f:
            json.dump(users, f)

        session["username"] = username
        return redirect(url_for("home"))

    return render_template("register.html")

# ---------- LOGIN ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.form
        username = data.get("username")
        password = data.get("password")

        with open(USERS_FILE) as f:
            users = json.load(f)

        if username in users and users[username] == password:
            session["username"] = username
            return redirect(url_for("home"))
        else:
            return "Invalid username or password."

    return render_template("login.html")

# ---------- LOGOUT ----------
@app.route("/logout")
def logout():
    session.pop("username", None)
    return redirect(url_for("login"))

# ---------- CHATBOT RESPONSE ----------
@app.route("/get", methods=["POST"])
def chatbot_response():
    user_message = request.json.get("message")

    for intent in intents["intents"]:
        for pattern in intent["patterns"]:
            if pattern.lower() in user_message.lower():
                reply = random.choice(intent["responses"])
                return jsonify({"reply": reply})

    return jsonify({"reply": "Sorry, I don't understand. Can you rephrase?"})

# ---------- STUDENT DATABASE ----------
@app.route("/students")
def students():
    if "username" not in session:
        return redirect(url_for("login"))
    all_students = Student.query.all()
    return render_template("students.html", students=all_students)

@app.route("/add_student", methods=["GET", "POST"])
def add_student():
    if "username" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        course = request.form["course"]

        new_student = Student(name=name, email=email, course=course)
        db.session.add(new_student)
        db.session.commit()

        return redirect(url_for("students"))

    return render_template("add_student.html")


# ---------- RUN APP ----------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()  # Create students table if not exists
    app.run(debug=True)

