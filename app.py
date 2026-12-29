import os
import cv2
import numpy as np
import datetime
import pickle
import threading
import time
import json
from flask import Flask, render_template, Response, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

# Configuration and PostgreSQL setup

app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://apple:Password%40633@localhost:5432/smarthome_db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

os.makedirs('database/faces', exist_ok=True)
MODEL_PATH = 'database/faces/fast_faces.pkl'

# Load home config
try:
    with open('home_config.json', 'r') as f:
        CONFIG = json.load(f)
except:
    CONFIG = {"rooms": [{"name": "Living Room"}, {"name": "Kitchen"}, {"name": "Entrance"}]}


#  DATABASE MODELS

class FamilyMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    role = db.Column(db.String(50), nullable=False)
    last_seen = db.Column(db.String(100), default="Never")

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    time_str = db.Column(db.String(50), nullable=False)
    event = db.Column(db.String(255), nullable=False)
    room = db.Column(db.String(100), default="System")

with app.app_context():
    db.create_all()


#FAST MAC FACE RECOGNITION ENGINE

class FastFaceEngine:
    def __init__(self):
        self.camera = None
        self.camera_lock = threading.Lock()
        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        
        self.face_database = {}
        self.known_encodings_matrix = np.array([])
        self.known_face_names = []
        
        self.load_model()
        threading.Thread(target=self.preload_camera, daemon=True).start()

    def preload_camera(self):
        with self.camera_lock:
            print("🔄 Pre-loading Mac Camera (Intel optimized)...")
            self.camera = cv2.VideoCapture(0)
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            time.sleep(1)
            print("✅ Camera ready!")

    def read_frame(self):
        with self.camera_lock:
            if self.camera:
                return self.camera.read()
            return False, None

    def extract_features(self, face_image):
        face_resized = cv2.resize(face_image, (64, 64))
        return (face_resized / 255.0).flatten()

    def load_model(self):
        if os.path.exists(MODEL_PATH):
            with open(MODEL_PATH, 'rb') as f:
                self.face_database = pickle.load(f)
            self._rebuild_matrix()

    def save_model(self):
        with open(MODEL_PATH, 'wb') as f:
            pickle.dump(self.face_database, f)

    def _rebuild_matrix(self):
        encodings, names = [], []
        for name, vectors in self.face_database.items():
            for vec in vectors:
                encodings.append(vec)
                names.append(name)
        self.known_encodings_matrix = np.array(encodings)
        self.known_face_names = names

    def add_face(self, name, face_image):
        features = self.extract_features(face_image)
        if name not in self.face_database:
            self.face_database[name] = []
        if len(self.face_database[name]) < 20: # Max 20 vectors per person
            self.face_database[name].append(features)
            self._rebuild_matrix()
            self.save_model()
            return True
        return False

    def recognize(self, face_image):
        if len(self.known_encodings_matrix) == 0:
            return "Unknown", 0

        input_features = self.extract_features(face_image)
        norms_known = np.linalg.norm(self.known_encodings_matrix, axis=1)
        norm_input = np.linalg.norm(input_features)
        similarities = np.dot(self.known_encodings_matrix, input_features) / (norms_known * norm_input + 1e-10)

        best_idx = np.argmax(similarities)
        best_sim = similarities[best_idx]

        if best_sim > 0.65:
            return self.known_face_names[best_idx], int(best_sim * 100)
        return "Unknown", int(best_sim * 100)

engine = FastFaceEngine()

# VIDEO STREAM & LOGIC

LOG_COOLDOWN = 30 # Seconds between logging the same person

def gen_frames():
    last_logged = {}
    while True:
        success, frame = engine.read_frame()
        if not success or frame is None:
            time.sleep(0.05)
            continue
            
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = engine.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(80, 80))
        
        for (x, y, w, h) in faces:
            face_roi = gray[y:y+h, x:x+w]
            name, confidence = engine.recognize(face_roi)
            
            if name != "Unknown":
                color = (40, 167, 69) # Green
                label = f"{name} {confidence}%"
                
                current_time = time.time()
                if name not in last_logged or (current_time - last_logged[name] > LOG_COOLDOWN):
                    with app.app_context():
                        member = FamilyMember.query.filter_by(name=name).first()
                        if member:
                            time_now_str = datetime.datetime.now().strftime("%I:%M %p")
                            member.last_seen = datetime.datetime.now().strftime("%b %d, %I:%M %p")
                            log = ActivityLog(time_str=time_now_str, event=f"{name} arrived", room="Entrance")
                            db.session.add(log)
                            db.session.commit()
                    last_logged[name] = current_time
            else:
                color = (45, 53, 220) # Red
                label = f"Unknown {confidence}%"

            cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
            cv2.putText(frame, label, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

#  WEB ROUTES

@app.route('/')
def index():
    stats = {
        'family_count': FamilyMember.query.count(),
        'recent_activity': ActivityLog.query.order_by(ActivityLog.id.desc()).limit(5).all()
    }
    rooms = CONFIG.get('rooms', [])
    return render_template('index.html', stats=stats, rooms=rooms, current_time=datetime.datetime.now().strftime("%I:%M %p"))

@app.route('/train')
def train():
    members = FamilyMember.query.all()
    return render_template('train.html', family_members=members)

@app.route('/recognize')
def recognize():
    return render_template('recognize.html', known_faces=FamilyMember.query.count(), today_count=ActivityLog.query.count())

@app.route('/settings')
def settings():
    return render_template('settings.html')

@app.route('/video_feed')
def video_feed(): 
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

#  APIs
@app.route('/api/register', methods=['POST'])
def register_member():
    data = request.json
    name = data.get('name').strip()
    
    if not name: return jsonify({"success": False, "message": "Name required!"})

    success, frame = engine.read_frame()
    if not success: return jsonify({"success": False, "message": "Camera not ready!"})

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = engine.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(80, 80))
    
    if len(faces) == 0: 
        return jsonify({"success": False, "message": "No face detected. Look at the camera."})
    
    x, y, w, h = faces[0]
    face_roi = gray[y:y+h, x:x+w]
    
    if engine.add_face(name, face_roi):
        count = len(engine.face_database.get(name, []))
        member = FamilyMember.query.filter_by(name=name).first()
        if not member:
            member = FamilyMember(name=name, role=data.get('role', 'family'), last_seen="Just registered")
            db.session.add(member)
            db.session.commit()
        return jsonify({"success": True, "message": f"Captured feature {count}/20 for {name}"})
    return jsonify({"success": False, "message": "Max scans reached for this user."})

@app.route('/api/delete_member', methods=['POST'])
def delete_member():
    name = request.json.get('name')
    if name in engine.face_database:
        del engine.face_database[name]
        engine._rebuild_matrix()
        engine.save_model()

    member = FamilyMember.query.filter_by(name=name).first()
    if member:
        db.session.delete(member)
        db.session.commit()
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route('/api/control_lights', methods=['POST'])
def control_lights():
    room = request.json.get('room')
    log = ActivityLog(time_str=datetime.datetime.now().strftime("%I:%M %p"), event=f"Lights toggled", room=room)
    db.session.add(log)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/delete_activity', methods=['POST'])
def delete_activity():
    db.session.query(ActivityLog).delete()
    db.session.commit()
    return jsonify({"success": True, "message": "Logs cleared."})

@app.route('/api/train', methods=['POST'])
def train_model():
    engine.save_model()
    return jsonify({"success": True, "message": "System optimized."})

if __name__ == '__main__':
    print("\n🚀 Starting Fast Mac i7 Engine...")
    app.run(debug=False, host='0.0.0.0', port=5051, threaded=True)