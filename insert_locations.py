import sqlite3

# Connect to your database
conn = sqlite3.connect('students.db')
c = conn.cursor()

# Create locations table if it doesn't exist
c.execute("""
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    type TEXT,
    description TEXT,
    latitude REAL,
    longitude REAL
)
""")

# Insert the locations
c.executemany("""
INSERT INTO locations (name, type, description, latitude, longitude)
VALUES (?, ?, ?, ?, ?)
""", [
    ('Library', 'Building', 'Main campus library', -0.17, 35.96),
    ('Cafeteria', 'Food', 'Main cafeteria', -0.17, 35.961),
    ('Lecture Hall LT1', 'Lecture Hall', 'Largest lecture hall', -0.171, 35.962),
    ('Admin Office', 'Administration', 'Administration block', -0.169, 35.959)
])

conn.commit()
conn.close()

print("Locations inserted successfully!")
