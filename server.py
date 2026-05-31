import sqlite3, hashlib, os, sys
from flask import Flask, request, jsonify, session, make_response

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(24).hex())

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, 'game.db')
PORT = int(os.environ.get('PORT', 5000))


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            score INTEGER NOT NULL DEFAULT 0
        );
    ''')
    conn.commit()
    conn.close()


@app.route('/')
def index():
    path = os.path.join(BASE, 'templates', 'game.html')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            html = f.read()
    except FileNotFoundError:
        return 'Файл game.html не найден', 404
    resp = make_response(html)
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return resp


@app.route('/api/debug')
def debug():
    import hashlib
    path = os.path.join(BASE, 'templates', 'game.html')
    info = {
        'script_path': os.path.abspath(__file__),
        'html_path': os.path.abspath(path),
        'html_exists': os.path.isfile(path),
    }
    if os.path.isfile(path):
        with open(path, 'rb') as f:
            content = f.read()
        info['html_size'] = len(content)
        info['html_md5'] = hashlib.md5(content).hexdigest()
        info['has_v2'] = b'v2' in content
        info['has_rainbow'] = b'\xf0\x9f\x8f\xb3' in content or b'\xe2\x80\x8d\xf0\x9f\x8c\x88' in content
    return jsonify(info)


@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'Пустой запрос'}), 400
    name = data.get('username', '').strip()
    pwd = data.get('password', '')
    if len(name) < 2 or len(name) > 16:
        return jsonify({'error': 'Ник от 2 до 16 символов'}), 400
    if len(pwd) < 3:
        return jsonify({'error': 'Пароль минимум 3 символа'}), 400
    pw = hashlib.sha256(pwd.encode()).hexdigest()
    conn = get_db()
    try:
        conn.execute('INSERT INTO users (username, password) VALUES (?,?)', (name, pw))
        conn.execute('INSERT INTO scores (username, score) VALUES (?,0)', (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Ник уже занят'}), 400
    finally:
        conn.close()
    session['username'] = name
    return jsonify({'username': name})


@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'Пустой запрос'}), 400
    name = data.get('username', '').strip()
    pwd = data.get('password', '')
    if not name or not pwd:
        return jsonify({'error': 'Заполни все поля'}), 400
    conn = get_db()
    row = conn.execute('SELECT password FROM users WHERE username=?', (name,)).fetchone()
    conn.close()
    if not row or row['password'] != hashlib.sha256(pwd.encode()).hexdigest():
        return jsonify({'error': 'Неверный ник или пароль'}), 400
    session['username'] = name
    return jsonify({'username': name})


@app.route('/api/logout', methods=['POST'])
def logout():
    session.pop('username', None)
    return jsonify({'ok': True})


@app.route('/api/me')
def me():
    name = session.get('username')
    if not name:
        return jsonify({'user': None})
    conn = get_db()
    row = conn.execute('SELECT score FROM scores WHERE username=?', (name,)).fetchone()
    conn.close()
    return jsonify({'user': name, 'score': row['score'] if row else 0})


@app.route('/api/score', methods=['POST'])
def save_score():
    name = session.get('username')
    if not name:
        return jsonify({'error': 'Не авторизован'}), 401
    data = request.get_json(silent=True)
    val = int(data.get('score', 0)) if data else 0
    if val < 0:
        return jsonify({'error': 'Счёт не может быть отрицательным'}), 400
    conn = get_db()
    row = conn.execute('SELECT score FROM scores WHERE username=?', (name,)).fetchone()
    if row:
        if val > row['score']:
            conn.execute('UPDATE scores SET score=? WHERE username=?', (val, name))
            conn.commit()
    else:
        conn.execute('INSERT INTO scores (username, score) VALUES (?,?)', (name, val))
        conn.commit()
    conn.close()
    return jsonify({'ok': True, 'score': val})


@app.route('/api/leaderboard')
def leaderboard():
    conn = get_db()
    rows = conn.execute(
        'SELECT username, score FROM scores WHERE score>0 ORDER BY score DESC LIMIT 50'
    ).fetchall()
    conn.close()
    return jsonify([{'name': r['username'], 'score': r['score']} for r in rows])


init_db()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=PORT, debug=False)
