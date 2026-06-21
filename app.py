from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from functools import wraps
import database
import ai_service
from config import Config
import json

app = Flask(__name__)
app.config.from_object(Config)

# Initialize database
database.init_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({"error": "Unauthorized", "message": "로그인이 필요합니다."}), 401
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    return render_template('index.html')

# --- AUTH ENDPOINTS ---

@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    
    if not name or not email or not password:
        return jsonify({"error": "Bad Request", "message": "이름, 이메일, 비밀번호를 모두 입력해 주세요."}), 400
        
    user = database.register_user(name, email, password)
    if user:
        # Automatically login user after registration
        session['user_id'] = user['user_id']
        session['user_name'] = user['name']
        return jsonify({"message": "회원가입이 완료되었습니다.", "user": user}), 201
    else:
        return jsonify({"error": "Conflict", "message": "이미 사용 중인 이메일 주소입니다."}), 409

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email', '').strip()
    password = data.get('password', '')
    
    if not email or not password:
        return jsonify({"error": "Bad Request", "message": "이메일과 비밀번호를 입력해 주세요."}), 400
        
    user = database.authenticate_user(email, password)
    if user:
        session['user_id'] = user['user_id']
        session['user_name'] = user['name']
        return jsonify({"message": "로그인에 성공했습니다.", "user": user}), 200
    else:
        return jsonify({"error": "Unauthorized", "message": "이메일 또는 비밀번호가 올바르지 않습니다."}), 401

@app.route('/api/auth/logout', methods=['POST', 'GET'])
def logout():
    session.clear()
    return jsonify({"message": "로그아웃 되었습니다."}), 200

@app.route('/api/auth/me', methods=['GET'])
def get_current_user():
    if 'user_id' in session:
        user = database.get_user_by_id(session['user_id'])
        if user:
            return jsonify({"logged_in": True, "user": user}), 200
    return jsonify({"logged_in": False}), 200


# --- PROJECT & GENERATION ENDPOINTS ---

@app.route('/api/generate', methods=['POST'])
@login_required
def generate_calligraphy():
    data = request.get_json() or {}
    topic = data.get('topic', '').strip()
    ratio = data.get('ratio', 'portrait').strip()
    
    if not topic:
        return jsonify({"error": "Bad Request", "message": "작품 주제를 입력해 주세요."}), 400
        
    if len(topic) < 2 or len(topic) > 50:
        return jsonify({"error": "Bad Request", "message": "주제는 2자 이상, 50자 이하로 작성해 주세요."}), 400
        
    if ratio not in ['portrait', 'landscape', 'square']:
        ratio = 'portrait'
        
    plan = ai_service.generate_calligraphy_plan(topic, ratio)
    return jsonify(plan), 200

@app.route('/api/projects', methods=['GET'])
@login_required
def get_projects():
    projects = database.get_user_projects(session['user_id'])
    return jsonify(projects), 200

@app.route('/api/projects', methods=['POST'])
@login_required
def create_project():
    data = request.get_json() or {}
    title = data.get('title', '').strip()
    topic = data.get('topic', '').strip()
    phrase = data.get('phrase')
    concept = data.get('concept')
    layout = data.get('layout')
    
    if not title or not topic or not phrase or not concept or not layout:
        return jsonify({"error": "Bad Request", "message": "저장할 정보가 누락되었습니다."}), 400
        
    # Serialize JSON dictionaries to strings if they are sent as dicts
    phrase_str = json.dumps(phrase) if isinstance(phrase, (dict, list)) else phrase
    concept_str = json.dumps(concept) if isinstance(concept, (dict, list)) else concept
    layout_str = json.dumps(layout) if isinstance(layout, (dict, list)) else layout
    
    try:
        project_id = database.save_project(
            session['user_id'],
            title,
            topic,
            phrase_str,
            concept_str,
            layout_str
        )
        return jsonify({"message": "프로젝트가 성공적으로 저장되었습니다.", "project_id": project_id}), 201
    except Exception as e:
        return jsonify({"error": "Internal Server Error", "message": f"저장 중 오류 발생: {str(e)}"}), 500

@app.route('/api/projects/<int:project_id>', methods=['GET'])
@login_required
def get_project(project_id):
    project = database.get_project_detail(project_id, session['user_id'])
    if not project:
        return jsonify({"error": "Not Found", "message": "해당 프로젝트를 찾을 수 없거나 권한이 없습니다."}), 404
        
    # Deserialize JSON fields back
    try:
        project['phrase'] = json.loads(project['phrase'])
        project['concept'] = json.loads(project['concept'])
        project['layout'] = json.loads(project['layout'])
    except Exception:
        pass # Fallback in case of raw text
        
    return jsonify(project), 200

@app.route('/api/projects/<int:project_id>', methods=['DELETE'])
@login_required
def delete_project(project_id):
    success = database.delete_user_project(project_id, session['user_id'])
    if success:
        return jsonify({"message": "프로젝트가 삭제되었습니다."}), 200
    else:
        return jsonify({"error": "Not Found", "message": "삭제할 프로젝트를 찾을 수 없거나 권한이 없습니다."}), 404

if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
