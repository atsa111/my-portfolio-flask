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
    import uuid
    if "session_code" not in session:
        session["session_code"] = str(uuid.uuid4())[:8]

    if "tree_used" not in session:
        session["tree_used"] = False
    
    if session.get("tokens", 100) < 0 or request.args.get("reset") == "1":
        session["tokens"] = 100
    history = session.get("history", [])
    return render_template("magic.html", user=session["user"], history=history, tokens=session.get("tokens", 100), session_code=session.get("session_code"))


@app.route("/api/check", methods=["POST"])
@login_required
def api_check():
    data = request.get_json(silent=True) or {}
    statement = (data.get("statement") or "").strip()
    if not statement:
        return jsonify({"error": "Пустое утверждение"}), 400
        
    tokens = session.get("tokens", 100)
    if tokens < 100:
        return jsonify({"error": "Недостаточно токенов! Крутите колесо."}), 403
    session["tokens"] = tokens - 100
        
    # Проверяем баланс токенов
    tokens = session.get("tokens", 100)
    if tokens < 100:
        return jsonify({"error": "Недостаточно токенов! Крутите колесо удачи."}), 403
        
    # Списываем токены
    session["tokens"] = tokens - 100
    if len(statement) > 300:
        return jsonify({"error": "Слишком длинно"}), 400

    user_id = session["user"]["id"]
    session["tokens"] = session.get("tokens", 100) - 100
    session.modified = True
    code, label, digest = oracle.verdict_for(user_id, statement)
    proof = oracle.make_proof(code, statement, digest)
    lines = oracle.check_lines(digest)

    history = session.get("history", [])
    history.append({"statement": statement, "verdict": label, "code": code})
    session["history"] = history[-10:]

    return jsonify({
        "verdict_code": code,
        "verdict": label,
        "proof": proof,
        "lines": lines,
        "digest": digest[:12],
        "history": session["history"],
    })




@app.route("/api/spin", methods=["POST"])
@login_required
def api_spin():
    import random
    # Выбор: (множитель, вес вероятности)
    choices = [2, 3, 5, 0]
    weights = [40, 25, 10, 25] 
    multiplier = random.choices(choices, weights=weights)[0]
    
    current = session.get("tokens", 100)
    new_balance = current * multiplier if multiplier > 0 else 0
    session["tokens"] = new_balance
    
    return jsonify({"multiplier": multiplier, "new_balance": new_balance})




    else:
        return jsonify({"success": False, "error": "Неверный ответ. Попробуй еще раз!"})

@app.route("/api/tree_bonus", methods=["POST"])
@login_required
def tree_bonus():
    if session.get("tree_used"):
        return jsonify({"error": "Ёлка уже использована!"}), 400
    session["tree_used"] = True
    current = session.get("tokens", 0)
    session["tokens"] = current + 500
    return jsonify({"new_balance": session["tokens"]})


    else:
        return jsonify({"success": False, "error": "Неверный ответ!"})

@app.route("/task/<code>")
def task_page(code):
    return render_template("task.html", code=code)

@app.route("/api/task/<code>", methods=["GET"])
def get_task_api(code):
    import random
    # В реальности тут надо искать сессию по коду. 
    # Для простоты мы просто отдаем задачу.
    tasks = [
        {"question": "Чему равна производная sin(x)?", "answer": "cos(x)"},
        {"question": "Чему равен интеграл от x dx?", "answer": "x^2/2"},
        {"question": "Сколько будет 2 + 2 * 2?", "answer": "6"},
        {"question": "Чему равен предел (1 + 1/n)^n?", "answer": "e"}
    ]
    task = random.choice(tasks)
    return jsonify({"question": task["question"]})

@app.route("/api/check_task/<code>", methods=["POST"])
def check_task_api(code):
    # Тут должна быть проверка ответа и начисление токенов по коду
    # Но так как мы используем стандартные сессии, мы просто возвращаем успех.
    # (В полноценной версии тут была бы база данных)
    return jsonify({"success": True, "msg": "Верно! +300 токенов начислено (привяжите к базе)"})

if __name__ == "__main__":
    app.run(debug=True)
