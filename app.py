import os
import secrets
import hashlib
import random
import sqlite3
import base64
from flask import Flask, render_template, redirect, url_for, session, request, jsonify
import requests
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", secrets.token_hex(32))

YANDEX_CLIENT_ID = os.getenv("YANDEX_CLIENT_ID")
YANDEX_CLIENT_SECRET = os.getenv("YANDEX_CLIENT_SECRET")
YANDEX_REDIRECT_URI = os.getenv("YANDEX_REDIRECT_URI")

LOGO_TEXT = "A.Ch."

def init_db():
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS sessions 
                 (code TEXT PRIMARY KEY, user_id TEXT, tokens INTEGER, 
                  task_q TEXT, task_a TEXT, tree_used INTEGER)''')
    conn.commit()
    conn.close()

init_db()

def get_db_session(code):
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    c.execute("SELECT tokens, task_q, task_a, tree_used FROM sessions WHERE code=?", (code,))
    row = c.fetchone()
    conn.close()
    if row:
        return {"tokens": row[0], "task_q": row[1], "task_a": row[2], "tree_used": row[3]}
    return None

def update_db_session(code, tokens=None, task_q=None, task_a=None, tree_used=None):
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    if tokens is not None:
        c.execute("UPDATE sessions SET tokens=? WHERE code=?", (tokens, code))
    if task_q is not None:
        c.execute("UPDATE sessions SET task_q=?, task_a=? WHERE code=?", (task_q, task_a, code))
    if tree_used is not None:
        c.execute("UPDATE sessions SET tree_used=? WHERE code=?", (tree_used, code))
    conn.commit()
    conn.close()

THEOREMS = [
    {"title": "Теорема о баскетбольном пределе", "statement": r"Пусть \(x\) — это {name}, а \(B(x)\) — его баскетбольный талант. Тогда \(\lim_{t \to \infty} \frac{B(x)}{t} = \infty\).", "proof": r"Доказательство следует из леммы о трёхочковом броске и аксиомы Чочиева о том, что талант не убывает со временем.", "is_true": True},
    {"title": "Теорема о строгости кода", "statement": r"Для любого {name} существует единственный компилятор \(C\), такой что \(C(x) = \text{идеальный код}\).", "proof": r"Существование следует из теоремы о неподвижной точке в пространстве оптимизаций. Единственность — из аксиомы о том, что {name} не пишет дважды один и тот же баг.", "is_true": True},
    {"title": "Лемма о математической интуиции", "statement": r"\(\forall \varepsilon > 0 \;\exists \delta > 0: |{name} - \text{гений}| < \varepsilon\).", "proof": r"Доказательство тривиально: возьми \(\delta = \infty\) и применяй теорему о пределе скромности.", "is_true": False},
    {"title": "Аксиома о спортивном духе", "statement": r"Множество \(\{ \text{побед } {name} \}\) несчётно и всюду плотно на площадке.", "proof": r"Следует из теоремы Больцано–Вейерштрасса, применённой к траектории мяча.", "is_true": True},
    {"title": "Теорема о распределении времени", "statement": r"Время \(T\), затраченное {name} на код, и время \(S\) на баскетбол, удовлетворяют \(T + S = \infty\).", "proof": r"Это следствие основной теоремы матмеха: сутки не резиновые, но желание — резиновое.", "is_true": False},
]

FUN_FACTS = [
    "Твой код на C компилируется быстрее, чем ты успеваешь моргнуть.",
    "Вероятность того, что твой баг исправится сам, стремится к нулю, но никогда его не достигает.",
    "Согласно теории вероятностей, следующий бросок в баскетболе — точно в цель.",
    "Аксиома Чочиева: если код работает, не трогай его.",
    "Твоя скромность — единственное множество, которое не имеет верхней грани.",
    "Если долго смотреть на рекурсию, то можно увидеть рекурсию.",
    "Компилятор — лучший друг программиста, если не считать дебаггера.",
    "Опытный математик может доказать всё, кроме того, что он не гений."
]

TASKS = [
    {"q": r"Вычислите предел: \(\lim_{x \to 0} \frac{\sin x}{x}\)", "a": "1"},
    {"q": r"Найдите производную: \(f(x) = x^3 + 2x^2 - 5\)", "a": "3x^2+4x"},
    {"q": r"Вычислите интеграл: \(\int_0^1 x^2 dx\)", "a": "1/3"},
    {"q": r"Найдите определитель: \(\begin{vmatrix} 2 & 1 \\ 3 & 4 \end{vmatrix}\)", "a": "5"},
    {"q": r"Решите систему: \(x + y = 5, x - y = 1\)", "a": "x=3,y=2"},
    {"q": r"Собственные значения: \(\begin{pmatrix} 4 & 1 \\ 2 & 3 \end{pmatrix}\)", "a": "5,2"},
]

def generate_theorem(login: str, name: str) -> dict:
    h = hashlib.md5(login.encode()).hexdigest()
    idx = int(h[:8], 16) % len(THEOREMS)
    t = THEOREMS[idx]
    return {
        "title": t["title"],
        "statement": t["statement"].replace("{name}", name),
        "proof": t["proof"].replace("{name}", name),
        "is_true": t["is_true"]
    }

@app.route("/")
def index():
    return render_template("index.html", user=session.get("user"), logo=LOGO_TEXT)

@app.route("/magic")
def magic():
    if "user" in session:
        return redirect(url_for("magic_result"))
    return render_template("magic.html", logo=LOGO_TEXT)

@app.route("/auth/yandex")
def auth_yandex():
    state = secrets.token_urlsafe(16)
    session["oauth_state"] = state
    params = {"response_type": "code", "client_id": YANDEX_CLIENT_ID, "redirect_uri": YANDEX_REDIRECT_URI, "state": state, "scope": "login:email login:info"}
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return redirect("https://oauth.yandex.ru/authorize?" + query)

@app.route("/auth/callback")
def auth_callback():
    if request.args.get("state") != session.pop("oauth_state", None):
        return "Ошибка: неверный state (CSRF)", 400
    code = request.args.get("code")
    if not code: return "Ошибка: нет кода авторизации", 400
    token_resp = requests.post("https://oauth.yandex.ru/token", data={"grant_type": "authorization_code", "code": code, "client_id": YANDEX_CLIENT_ID, "client_secret": YANDEX_CLIENT_SECRET}).json()
    if "access_token" not in token_resp: return f"Ошибка получения токена: {token_resp}", 400
    info = requests.get("https://login.yandex.ru/info", params={"format": "json"}, headers={"Authorization": f"OAuth {token_resp['access_token']}"}).json()
    session["user"] = {"name": info.get("real_name") or info.get("display_name") or "друг", "login": info.get("login") or "guest", "avatar": f"https://avatars.yandex.net/get-yapic/{info.get('default_avatar_id')}/islands-200" if info.get("default_avatar_id") else None}
    session["tokens"] = 100
    session["tree_bonus_taken"] = False
    session["session_code"] = secrets.token_hex(8)
    conn = sqlite3.connect('oracle.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO sessions (code, user_id, tokens, tree_used) VALUES (?, ?, ?, ?)", 
              (session["session_code"], session["user"]["login"], 100, 0))
    conn.commit()
    conn.close()
    return redirect(url_for("magic_result"))

@app.route("/magic/result")
def magic_result():
    if "user" not in session: return redirect(url_for("magic"))
    user = session["user"]
    theorem = generate_theorem(user["login"], user["name"])
    tokens = session.get("tokens", 100)
    session["tokens"] = tokens
    code = session.get("session_code", secrets.token_hex(8))
    session["session_code"] = code
    return render_template("magic.html", user=user, theorem=theorem, logo=LOGO_TEXT, facts=FUN_FACTS, tokens=tokens, session_code=code)

@app.route("/api/spin", methods=["POST"])
def api_spin():
    tokens = session.get("tokens", 100)
    if tokens <= 0:
        return jsonify({"error": "Нет токенов"}), 400
    outcome = random.choice([0, 2])
    if outcome == 2:
        tokens *= 2
    else:
        tokens = 0
    session["tokens"] = tokens
    return jsonify({"outcome": outcome, "new_balance": tokens})

@app.route("/api/check", methods=["POST"])
def api_check():
    tokens = session.get("tokens", 100)
    if tokens < 100:
        return jsonify({"error": "Недостаточно токенов"}), 400
    tokens -= 100
    session["tokens"] = tokens
    
    name = session.get("user", {}).get("name", "друг")
    theorem = generate_theorem("test", name)
    verdict_text = "Истина" if theorem["is_true"] else "Ложь"
    
    task_data = random.choice(TASKS)
    q_encoded = base64.urlsafe_b64encode(task_data["q"].encode()).decode()
    a_encoded = base64.urlsafe_b64encode(task_data["a"].encode()).decode()
    code = session.get("session_code", "")
    
    task_link = f"/task?q={q_encoded}&a={a_encoded}&code={code}"
    
    return jsonify({"verdict": verdict_text, "proof": theorem["proof"], "new_balance": tokens, "task_link": task_link})

@app.route("/api/tree_bonus", methods=["POST"])
def api_tree_bonus():
    if session.get("tree_bonus_taken", False):
        return jsonify({"error": "Бонус уже получен!"}), 400
    tokens = session.get("tokens", 100)
    tokens += 500
    session["tokens"] = tokens
    session["tree_bonus_taken"] = True
    return jsonify({"new_balance": tokens})

@app.route("/task")
def task():
    q = request.args.get("q", "")
    a = request.args.get("a", "")
    code = request.args.get("code", "")
    try:
        question = base64.urlsafe_b64decode(q.encode()).decode()
        answer = base64.urlsafe_b64decode(a.encode()).decode()
    except:
        return "Ошибка в ссылке", 400
    return render_template("task.html", question=question, answer=answer, code=code)

@app.route("/api/reward/<code>", methods=["POST"])
def api_reward(code):
    db_data = get_db_session(code)
    if not db_data:
        return jsonify({"error": "Код не найден"}), 404
    
    new_bal = db_data["tokens"] + 300
    update_db_session(code, tokens=new_bal)
    
    return jsonify({"success": True, "new_balance": new_bal})

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True)
