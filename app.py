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
    history = session.get("history", [])
    return render_template("magic.html", user=session["user"], history=history, tokens=session.get("tokens", 100))

@app.route("/api/check", methods=["POST"])
@login_required
def api_check():
    data = request.get_json(silent=True) or {}
    statement = (data.get("statement") or "").strip()
    if not statement:
        return jsonify({"error": "Пустое утверждение"}), 400
        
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
    if "tokens" not in session:
        session["tokens"] = 100
    
    if session["tokens"] < 100:
        return jsonify({"error": "Недостаточно токенов! Нужно 100."}), 400

    # Крутим колесо: 0 - проигрыш, 2, 3, 5 - выигрыш
    outcomes = [0, 2, 3, 5]
    weights = [0.2, 0.4, 0.3, 0.1] # Шансы: 0 - 20%, x2 - 40%, x3 - 30%, x5 - 10%
    result = random.choices(outcomes, weights)[0]

    if result == 0:
        session["tokens"] = 0
        msg = "💥 Ой! Выпал ноль. Все токены сгорели."
    else:
        session["tokens"] = session["tokens"] * result
        msg = f"🎉 Успех! Множитель x{result}."
    
    session.modified = True
    return jsonify({
        "result": result, 
        "tokens": session["tokens"],
        "message": msg
    })

@app.route("/api/tokens", methods=["GET"])
@login_required
def api_tokens():
    return jsonify({"tokens": session.get("tokens", 100)})



@app.route("/debug")
def debug():
    import os
    return {
        "has_client_id": bool(os.getenv("YANDEX_CLIENT_ID")),
        "client_id_val": os.getenv("YANDEX_CLIENT_ID"),
        "has_secret": bool(os.getenv("YANDEX_CLIENT_SECRET")),
        "secret_val": os.getenv("YANDEX_CLIENT_SECRET")
    }

@app.route("/api/spin", methods=["POST"])
@login_required
def api_spin():
    import random
    prizes = [50, 100, 200, 500, 0]
    prize = random.choices(prizes, weights=[30, 30, 20, 10, 10])[0]
    
    current_tokens = session.get("tokens", 100)
    session["tokens"] = current_tokens + prize
    
    return jsonify({"prize": prize, "new_balance": session["tokens"]})

if __name__ == "__main__":
    app.run(debug=True)
