import os
import random
from functools import wraps

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import (Flask, jsonify, redirect, render_template, request,
                   session, url_for)

import oracle

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")

oauth = OAuth(app)
yandex = oauth.register(
    name="yandex",
    client_id=os.getenv("YANDEX_CLIENT_ID"),
    client_secret=os.getenv("YANDEX_CLIENT_SECRET"),
    access_token_url="https://oauth.yandex.ru/token",
    authorize_url="https://oauth.yandex.ru/authorize",
    api_base_url="https://login.yandex.ru/",
    client_kwargs={"scope": "login:email login:info"},
)


import sqlite3
import uuid
import random

# Создаем базу данных
def init_db():
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS sessions 
                 (code TEXT PRIMARY KEY, user_id TEXT, tokens INTEGER, task_q TEXT, task_a TEXT)""")
    conn.commit()
    conn.close()

init_db()

def get_db_session(code):
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    c.execute("SELECT tokens, task_q, task_a FROM sessions WHERE code=?", (code,))
    row = c.fetchone()
    conn.close()
    if row:
        return {"tokens": row[0], "task_q": row[1], "task_a": row[2]}
    return None

def update_db_session(code, tokens=None, task_q=None, task_a=None):
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    if tokens is not None:
        c.execute("UPDATE sessions SET tokens=? WHERE code=?", (tokens, code))
    if task_q is not None:
        c.execute("UPDATE sessions SET task_q=?, task_a=? WHERE code=?", (task_q, task_a, code))
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper

@app.route("/")
def index():
    return render_template("index.html", user=session.get("user"))

@app.route("/login")
def login():
    redirect_uri = url_for("callback", _external=True)
    return yandex.authorize_redirect(redirect_uri)

@app.route("/auth/callback")
def callback():
    token = yandex.authorize_access_token()
    resp = yandex.get("info", token=token)
    info = resp.json()
    session["user"] = {
        "id": str(info.get("id")),
        "name": info.get("display_name") or info.get("real_name") or "Гость",
        "email": info.get("default_email", ""),
    }
    return redirect(url_for("magic"))

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("index"))

@app.route("/magic")
@login_required
def magic():
    user_id = session["user"]["id"]
    code = session.get("session_code")
    
    # Если нет кода, генерируем новый и создаем запись в базе
    if not code:
        code = str(uuid.uuid4())[:6]
        session["session_code"] = code
        conn = sqlite3.connect('oracle.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO sessions (code, user_id, tokens) VALUES (?, ?, ?)", (code, user_id, 100))
        conn.commit()
        conn.close()
    
    db_data = get_db_session(code)
    tokens = db_data["tokens"] if db_data else 100
    history = session.get("history", [])
    return render_template("magic.html", user=session["user"], history=history, tokens=tokens, session_code=code)

# --- ИГРОВЫЕ МАРШРУТЫ ---

@app.route("/api/spin", methods=["POST"])
@login_required
def api_spin():
    code = session.get("session_code")
    db_data = get_db_session(code)
    current = db_data["tokens"] if db_data else 0
    
    if current <= 0:
        new_balance = 100
    else:
        multiplier = random.choices([2, 3, 5, 0], weights=[40, 25, 10, 25])[0]
        new_balance = current * multiplier if multiplier > 0 else 0
        
    update_db_session(code, tokens=new_balance)
    return jsonify({"new_balance": new_balance})

@app.route("/api/tree_bonus", methods=["POST"])
@login_required
def api_tree_bonus():
    code = session.get("session_code")
    if session.get("tree_used"):
        return jsonify({"error": "Ёлка использована"}), 400
    session["tree_used"] = True
    
    db_data = get_db_session(code)
    current = db_data["tokens"] if db_data else 0
    update_db_session(code, tokens=current+500)
    return jsonify({"new_balance": current+500})

@app.route("/api/check", methods=["POST"])
@login_required
def api_check():
    data = request.get_json(silent=True) or {}
    statement = (data.get("statement") or "").strip()
    if not statement: return jsonify({"error": "Пусто"}), 400
        
    code = session.get("session_code")
    db_data = get_db_session(code)
    current = db_data["tokens"] if db_data else 0
    
    if current < 100:
        return jsonify({"error": "Мало токенов"}), 403
        
    update_db_session(code, tokens=current-100)
    
    # Генерируем задачу для QR
    tasks = [("sin(x)?", "cos(x)"), ("2+2*2?", "6"), ("(1+1/n)^n?", "e"), ("int x dx?", "x^2/2")]
    q, a = random.choice(tasks)
    update_db_session(code, task_q=q, task_a=a)
    
    user_id = session["user"]["id"]
    code_verdict, label, digest = oracle.verdict_for(user_id, statement)
    proof = oracle.make_proof(code_verdict, statement, digest)
    lines = oracle.check_lines(digest)
    
    history = session.get("history", [])
    history.append({"statement": statement, "verdict": label, "code": code_verdict})
    session["history"] = history[-10:]

    return jsonify({
        "verdict_code": code_verdict, "verdict": label, "proof": proof,
        "lines": lines, "digest": digest[:12], "history": session["history"],
        "new_balance": current-100
    })

# --- МАРШРУТЫ ДЛЯ ТЕЛЕФОНА (БЕЗ ЛОГИНА) ---

@app.route("/task/<code>")
def task_page(code):
    return render_template("task.html", code=code)

@app.route("/api/task/<code>")
def get_task(code):
    db_data = get_db_session(code)
    if not db_data: return jsonify({"error": "Неверный код"}), 404
    return jsonify({"question": db_data["task_q"]})

@app.route("/api/check_task/<code>", methods=["POST"])
def check_task(code):
    data = request.get_json()
    ans = data.get("answer", "").strip().lower()
    db_data = get_db_session(code)
    
    if not db_data: return jsonify({"error": "Код не найден"}), 404
    
    if ans == db_data["task_a"].lower():
        new_bal = db_data["tokens"] + 300
        update_db_session(code, tokens=new_bal)
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Неверно"})

if __name__ == "__main__":
    app.run(debug=True)
