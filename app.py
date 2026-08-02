import sqlite3
import os
from flask import Flask, render_template_string, jsonify, request, session, redirect, url_for
from flask_socketio import SocketIO, emit
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "taskflow_secret_key_super_segura"
socketio = SocketIO(app)

DB_NAME = "taskflow.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    cursor = conn.cursor()

    # 1. Usuários
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')

    # 2. Projetos
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            owner_id INTEGER,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # 3. Tarefas (Cards do Kanban)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER,
            title TEXT NOT NULL,
            status TEXT DEFAULT 'todo', -- 'todo', 'doing', 'done'
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
    ''')

    conn.commit()
    conn.close()

init_db()

# --- ROTAS DE AUTENTICAÇÃO ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.json if request.is_json else request.form
        username = data.get('username')
        password = data.get('password')

        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            if request.is_json:
                return jsonify({"status": "success"})
            return redirect(url_for('index'))
        
        if request.is_json:
            return jsonify({"error": "Credenciais inválidas"}), 401
        return "Usuário ou senha incorretos", 401

    return render_template_string(AUTH_HTML)

@app.route('/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username')
    password = generate_password_hash(data.get('password'))

    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Usuário já existe"}), 400

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- ROTAS DO SISTEMA (Projetos e Kanban) ---

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects WHERE owner_id = ?", (session['user_id'],))
    projects = [dict(r) for r in cursor.fetchall()]
    conn.close()

    return render_template_string(DASHBOARD_HTML, username=session['username'], projects=projects)

@app.route('/projects', methods=['POST'])
def create_project():
    if 'user_id' not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    name = data.get('name')
    if name:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO projects (name, owner_id) VALUES (?, ?)", (name, session['user_id']))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    return jsonify({"error": "Nome inválido"}), 400

@app.route('/project/<int:project_id>')
def project_board(project_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects WHERE id = ? AND owner_id = ?", (project_id, session['user_id']))
    project = cursor.fetchone()
    conn.close()

    if not project:
        return "Projeto não encontrado ou acesso negado", 404

    return render_template_string(BOARD_HTML, project=project)

@app.route('/api/project/<int:project_id>/tasks', methods=['GET', 'POST'])
def api_tasks(project_id):
    if 'user_id' not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if request.method == 'POST':
        data = request.json
        title = data.get('title')
        cursor.execute("INSERT INTO tasks (project_id, title, status) VALUES (?, ?, 'todo')", (project_id, title))
        conn.commit()
        conn.close()
        socketio.emit('update_board', room=f'project_{project_id}')
        return jsonify({"status": "success"})

    cursor.execute("SELECT * FROM tasks WHERE project_id = ?", (project_id,))
    tasks = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(tasks)


# --- WEBSOCKETS (Tempo Real) ---

@socketio.on('join_project')
def on_join(data):
    from flask_socketio import join_room
    room = f"project_{data['project_id']}"
    join_room(room)

@socketio.on('move_task')
def handle_move_task(data):
    task_id = data['task_id']
    new_status = data['status']
    project_id = data['project_id']

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE tasks SET status = ? WHERE id = ?", (new_status, task_id))
    conn.commit()
    conn.close()

    socketio.emit('update_board', room=f'project_{project_id}')


# --- INTERFACES HTML ---

AUTH_HTML = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8"><title>TaskFlow - Login & Cadastro</title>
    <style>
        body { font-family: 'Inter', sans-serif; background: #0b0f19; color: #fff; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: #111827; padding: 35px; border-radius: 12px; border: 1px solid #1f2937; width: 320px; display: flex; flex-direction: column; gap: 15px; box-shadow: 0 10px 25px rgba(0,0,0,0.3); }
        input { padding: 12px; background: #090d16; border: 1px solid #374151; border-radius: 6px; color: #fff; font-size: 0.95rem; }
        button { padding: 12px; background: #3b82f6; border: none; border-radius: 6px; color: #fff; font-weight: bold; cursor: pointer; font-size: 0.95rem; }
        button:hover { background: #2563eb; }
        .toggle { font-size: 0.85rem; color: #94a3b8; text-align: center; cursor: pointer; margin-top: 5px; }
        .toggle:hover { color: #fff; }
    </style>
</head>
<body>
    <div class="card">
        <h2 id="title" style="text-align:center; margin:0 0 10px 0; color:#60a5fa;">TaskFlow</h2>
        <input type="text" id="username" placeholder="Nome de usuário">
        <input type="password" id="password" placeholder="Senha segura">
        <button onclick="submitAuth()" id="btnSubmit">Entrar</button>
        <div class="toggle" onclick="toggleMode()" id="toggleText">Não tem uma conta? Cadastre-se</div>
    </div>
    <script>
        let isLogin = true;
        function toggleMode() {
            isLogin = !isLogin;
            document.getElementById('title').innerText = isLogin ? 'TaskFlow Login' : 'TaskFlow Cadastro';
            document.getElementById('btnSubmit').innerText = isLogin ? 'Entrar' : 'Cadastrar';
            document.getElementById('toggleText').innerText = isLogin ? 'Não tem uma conta? Cadastre-se' : 'Já tem conta? Faça login';
        }
        async function submitAuth() {
            const username = document.getElementById('username').value.trim();
            const password = document.getElementById('password').value.trim();
            if(!username || !password) { alert('Preencha todos os campos!'); return; }
            
            const url = isLogin ? '/login' : '/register';
            const res = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password })
            });
            if(res.ok) {
                if(isLogin) window.location.href = '/';
                else { alert('Cadastro realizado! Faça login.'); toggleMode(); }
            } else { const err = await res.json(); alert(err.error || 'Erro na autenticação.'); }
        }
    </script>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8"><title>TaskFlow - Meus Projetos</title>
    <style>
        body { font-family: 'Inter', sans-serif; background: #0b0f19; color: #fff; padding: 40px; margin: 0; }
        header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1f2937; padding-bottom: 20px; margin-bottom: 30px; }
        .btn-logout { background: #ef4444; color: #fff; padding: 8px 16px; border-radius: 6px; text-decoration: none; font-size: 0.9rem; font-weight: bold; }
        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 20px; }
        .card-proj { background: #111827; border: 1px solid #1f2937; padding: 20px; border-radius: 10px; cursor: pointer; transition: 0.2s; text-decoration: none; color: #fff; display: block; }
        .card-proj:hover { border-color: #3b82f6; transform: translateY(-3px); }
        .form-box { background: #111827; padding: 20px; border-radius: 10px; border: 1px solid #1f2937; margin-bottom: 30px; display: flex; gap: 10px; max-width: 500px; }
        input { flex: 1; padding: 10px; background: #090d16; border: 1px solid #374151; border-radius: 6px; color: #fff; }
        button { background: #3b82f6; color: #fff; border: none; padding: 10px 20px; border-radius: 6px; font-weight: bold; cursor: pointer; }
        button:hover { background: #2563eb; }
    </style>
</head>
<body>
    <header>
        <h2>⚡ Olá, {{ username }}</h2>
        <a href="/logout" class="btn-logout">Sair</a>
    </header>

    <h3>Criar Novo Projeto</h3>
    <div class="form-box">
        <input type="text" id="projName" placeholder="Nome do Quadro/Projeto">
        <button onclick="createProject()">Criar</button>
    </div>

    <h3>Seus Projetos</h3>
    <div class="grid">
        {% for p in projects %}
        <a href="/project/{{ p.id }}" class="card-proj">
            <h4 style="margin:0 0 10px 0; color:#60a5fa;">📁 {{ p.name }}</h4>
            <span style="font-size:0.8rem; color:#94a3b8;">Abrir Quadro Kanban &rarr;</span>
        </a>
        {% endfor %}
    </div>

    <script>
        async function createProject() {
            const name = document.getElementById('projName').value.trim();
            if(!name) return;
            const res = await fetch('/projects', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name })
            });
            if(res.ok) location.reload();
        }
    </script>
</body>
</html>
"""

BOARD_HTML = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8"><title>TaskFlow - {{ project.name }}</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.2/socket.io.min.js"></script>
    <style>
        body { font-family: 'Inter', sans-serif; background: #0b0f19; color: #fff; padding: 30px; margin: 0; }
        header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1f2937; padding-bottom: 15px; margin-bottom: 25px; }
        .back { color: #94a3b8; text-decoration: none; font-size: 0.9rem; }
        .kanban { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
        .column { background: #111827; border: 1px solid #1f2937; border-radius: 10px; padding: 15px; min-height: 400px; display: flex; flex-direction: column; gap: 15px; }
        .column h3 { margin: 0; font-size: 1rem; border-bottom: 1px solid #1f2937; padding-bottom: 10px; color: #60a5fa; }
        .task-card { background: #1f2937; padding: 12px; border-radius: 8px; font-size: 0.9rem; display: flex; flex-direction: column; gap: 8px; }
        .task-actions { display: flex; justify-content: space-between; font-size: 0.75rem; }
        .task-actions button { background: #374151; border: none; color: #fff; padding: 3px 8px; border-radius: 4px; cursor: pointer; }
        .task-actions button:hover { background: #4b5563; }
        .add-box { display: flex; gap: 8px; margin-bottom: 20px; }
        input { padding: 8px; background: #111827; border: 1px solid #374151; border-radius: 6px; color: #fff; flex: 1; max-width: 300px; }
        button.primary { background: #3b82f6; border: none; color: #fff; padding: 8px 15px; border-radius: 6px; font-weight: bold; cursor: pointer; }
    </style>
</head>
<body>
    <header>
        <div>
            <a href="/" class="back">&larr; Voltar aos Projetos</a>
            <h2 style="margin:5px 0 0 0;">Quadro: {{ project.name }}</h2>
        </div>
    </header>

    <div class="add-box">
        <input type="text" id="taskTitle" placeholder="Nova tarefa...">
        <button class="primary" onclick="addTask()">Adicionar Tarefa</button>
    </div>

    <div class="kanban">
        <div class="column" id="col-todo">
            <h3>📌 A Fazer</h3>
            <div class="tasks-list" id="list-todo"></div>
        </div>
        <div class="column" id="col-doing">
            <h3>⚡ Em Progresso</h3>
            <div class="tasks-list" id="list-doing"></div>
        </div>
        <div class="column" id="col-done">
            <h3>✅ Concluído</h3>
            <div class="tasks-list" id="list-done"></div>
        </div>
    </div>

    <script>
        const projectId = {{ project.id }};
        const socket = io();

        socket.emit('join_project', { project_id: projectId });
        socket.on('update_board', () => { loadTasks(); });

        async function loadTasks() {
            const res = await fetch(`/api/project/${projectId}/tasks`);
            const tasks = await res.json();
            
            document.getElementById('list-todo').innerHTML = '';
            document.getElementById('list-doing').innerHTML = '';
            document.getElementById('list-done').innerHTML = '';

            tasks.forEach(t => {
                let card = document.createElement('div');
                card.className = 'task-card';
                card.innerHTML = `
                    <span>${t.title}</span>
                    <div class="task-actions">
                        ${t.status !== 'todo' ? `<button onclick="moveTask(${t.id}, 'todo')">&larr; Voltar</button>` : '<span></span>'}
                        ${t.status === 'todo' ? `<button onclick="moveTask(${t.id}, 'doing')">Iniciar &rarr;</button>` : ''}
                        ${t.status === 'doing' ? `<button onclick="moveTask(${t.id}, 'done')">Concluir &rarr;</button>` : ''}
                    </div>
                `;
                document.getElementById(`list-${t.status}`).appendChild(card);
            });
        }

        async function addTask() {
            const titleInput = document.getElementById('taskTitle');
            const title = titleInput.value.trim();
            if(!title) return;

            await fetch(`/api/project/${projectId}/tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ title })
            });
            titleInput.value = '';
        }

        function moveTask(taskId, newStatus) {
            socket.emit('move_task', { task_id: taskId, status: newStatus, project_id: projectId });
        }

        loadTasks();
    </script>
</body>
</html>
"""

if __name__ == '__main__':
    socketio.run(app, port=5000, debug=True)