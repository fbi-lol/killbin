from flask import Flask, request, redirect, render_template_string, session, flash
import sqlite3, time, os
from werkzeug.security import generate_password_hash, check_password_hash
import markdown2

app = Flask(__name__)
app.secret_key = os.urandom(24)
DB_FILE = "killbin.db"

# ---------------- DATABASE INIT ----------------
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            email TEXT UNIQUE,
            is_admin INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS pastes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            content TEXT,
            created_at INTEGER,
            expire_at INTEGER,
            private_password TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ---------------- CREATE DEFAULT ADMINS ----------------
def create_admins():
    admins = [
        ("admin1","password1","admin1@example.com"),
        ("admin2","password2","admin2@example.com"),
        ("admin3","password3","admin3@example.com"),
        ("admin4","password4","admin4@example.com"),
        ("admin5","password5","admin5@example.com")
    ]
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    for username,password,email in admins:
        hashed = generate_password_hash(password)
        try:
            c.execute("INSERT INTO users(username,password,email,is_admin) VALUES (?,?,?,1)", (username,hashed,email))
        except sqlite3.IntegrityError:
            continue
    conn.commit()
    conn.close()

create_admins()

# ---------------- CLEANUP EXPIRED PASTES ----------------
def cleanup_expired():
    now = int(time.time())
    conn = sqlite3.connect(DB_FILE)
    conn.execute("DELETE FROM pastes WHERE expire_at IS NOT NULL AND expire_at < ?", (now,))
    conn.commit()
    conn.close()

# ---------------- TEMPLATES ----------------
HOME_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>KillBin</title>
<link href="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/themes/prism-tomorrow.min.css" rel="stylesheet"/>
<style>
body { margin:0; padding:0; font-family:'Courier New', monospace; background:black; color:#ff0000; overflow-x:hidden; }
canvas#matrix { position:fixed; top:0; left:0; width:100%; height:100%; z-index:-1; }
.container { position:relative; z-index:1; max-width:900px; margin:0 auto; padding:20px; text-align:center; }
h1 { font-size:4em; color:#ff0000; text-shadow:0 0 20px #ff0000,0 0 40px #ff6666; margin:20px 0; animation: glitch 1s infinite; }
@keyframes glitch {0% { text-shadow:0 0 20px #ff0000,0 0 40px #ff6666; } 25% { text-shadow:0 0 25px #ff3333, -2px 0 35px #ff6666; } 50% { text-shadow:2px 0 20px #ff0000, 2px 0 40px #ff9999; } 75% { text-shadow:-1px 0 25px #ff3333, 1px 0 35px #ff6666; } 100% { text-shadow:0 0 20px #ff0000,0 0 40px #ff6666; }}
form { margin:20px auto; background: rgba(0,0,0,0.85); padding:20px; border:2px solid #ff0000; border-radius:12px; box-shadow:0 0 20px #ff0000; }
input[type=text], input[type=password], input[type=email], textarea, select { width:90%; margin:10px 0; background:#111; color:#ff3333; border:1px solid #ff0000; padding:10px; font-family:'Courier New', monospace; font-size:16px; border-radius:5px; }
input[type=submit], button { background:#ff0000; color:black; font-weight:bold; padding:10px 25px; cursor:pointer; border-radius:5px; border:none; font-size:16px; box-shadow:0 0 15px #ff0000; transition:0.2s; }
input[type=submit]:hover, button:hover { background:#cc0000; box-shadow:0 0 25px #ff5555; }
.pastes { margin-top:40px; text-align:left; }
.paste { border-bottom:1px solid #ff0000; padding:10px 0; background:#111; border-radius:5px; padding:15px; margin-bottom:10px; }
a { color:#ff3333; text-decoration:none; }
a:hover { text-decoration:underline; }
.copy-btn { background:#ff0000; color:black; padding:5px 10px; border:none; cursor:pointer; border-radius:5px; box-shadow:0 0 10px #ff0000; transition:0.2s; }
.copy-btn:hover { background:#cc0000; box-shadow:0 0 20px #ff5555; }
.markdown { color:#ff6666; }
pre { background:#111; padding:10px; border-radius:5px; overflow-x:auto; }
code { font-family:'Courier New', monospace; }
nav { margin-bottom:20px; }
nav a { margin:0 15px; color:#ff3333; font-weight:bold; }
</style>
</head>
<body>
<canvas id="matrix"></canvas>
<div class="container">
<h1>☠ KillBin ☠</h1>

<nav>
{% if session.get('user_id') %}
    Welcome, {{ session['username'] }} | <a href="/logout">Logout</a>
    {% if session.get('is_admin') %}
        | <a href="/admin">Admin Panel</a>
    {% endif %}
{% else %}
    <a href="/login">Login</a> | <a href="/register">Register</a>
{% endif %}
</nav>

<form method="GET" action="/">
<input type="text" name="q" placeholder="Search pastes..." style="width:70%;">
<input type="submit" value="Search">
</form>

{% if session.get('user_id') %}
<form method="POST" action="/">
<input type="text" name="title" placeholder="Paste Title" required><br>
<textarea name="content" rows="10" placeholder="Enter your paste..." required></textarea><br>
<label for="expire">Expiration:</label>
<select name="expire">
<option value="3600">1 Hour</option>
<option value="86400">1 Day</option>
<option value="604800">1 Week</option>
<option value="0">Never</option>
</select><br>
<label>Private password (optional):</label>
<input type="password" name="private_password" placeholder="Private paste password"><br>
<input type="submit" value="Submit Paste">
</form>
{% else %}
<p style="color:#ff6666;">Login to create a paste.</p>
{% endif %}

<div class="pastes">
<h2>Recent Pastes:</h2>
{% for paste in pastes %}
<div class="paste">
<a href="/paste/{{ paste['id'] }}"><strong>{{ paste['title'] }}</strong></a> - {{ paste['created_at'] }}
{% if paste['private_password'] %}<span style="color:#ff3333;">(Private)</span>{% endif %}
<div class="markdown">{{ paste['content']|safe }}</div>
<button class="copy-btn" onclick="copyToClipboard(`{{ paste['raw_content']|e }}`)">Copy</button>
</div>
{% endfor %}
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/prism.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-python.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-javascript.min.js"></script>
<script>
const canvas = document.getElementById('matrix');
const ctx = canvas.getContext('2d');
canvas.height = window.innerHeight;
canvas.width = window.innerWidth;
const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%^&*()*&^%";
const fontSize = 14;
const columns = canvas.width / fontSize;
const drops = [];
for(let x=0;x<columns;x++) drops[x]=1;
function draw(){
ctx.fillStyle="rgba(0,0,0,0.05)";
ctx.fillRect(0,0,canvas.width,canvas.height);
ctx.fillStyle="#ff0000";
ctx.font=fontSize+"px monospace";
for(let i=0;i<drops.length;i++){
const text = letters.charAt(Math.floor(Math.random()*letters.length));
ctx.fillText(text,i*fontSize,drops[i]*fontSize);
if(drops[i]*fontSize>canvas.height && Math.random()>0.975)drops[i]=0;
drops[i]++;
}}
setInterval(draw,33);
function copyToClipboard(text){
navigator.clipboard.writeText(text);
alert("Copied to clipboard!");
}
</script>
</body>
</html>
"""

LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Login - KillBin</title>
<style>
body { background:black; color:#ff0000; font-family:'Courier New', monospace; text-align:center; }
form { margin:50px auto; padding:20px; border:2px solid #ff0000; width:300px; border-radius:10px; }
input { width:90%; margin:10px 0; padding:10px; border-radius:5px; background:#111; color:#ff3333; border:1px solid #ff0000; }
input[type=submit] { background:#ff0000; color:black; cursor:pointer; font-weight:bold; }
</style>
</head>
<body>
<h1>Login</h1>
<form method="POST">
<input type="text" name="username" placeholder="Username" required><br>
<input type="password" name="password" placeholder="Password" required><br>
<input type="submit" value="Login">
</form>
<a href="/register" style="color:#ff6666;">Register</a>
</body>
</html>
"""

REGISTER_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Register - KillBin</title>
<style>
body { background:black; color:#ff0000; font-family:'Courier New', monospace; text-align:center; }
form { margin:50px auto; padding:20px; border:2px solid #ff0000; width:300px; border-radius:10px; }
input { width:90%; margin:10px 0; padding:10px; border-radius:5px; background:#111; color:#ff3333; border:1px solid #ff0000; }
input[type=submit] { background:#ff0000; color:black; cursor:pointer; font-weight:bold; }
</style>
</head>
<body>
<h1>Register</h1>
<form method="POST">
<input type="text" name="username" placeholder="Username" required><br>
<input type="email" name="email" placeholder="Email" required><br>
<input type="password" name="password" placeholder="Password" required><br>
<input type="submit" value="Register">
</form>
<a href="/login" style="color:#ff6666;">Login</a>
</body>
</html>
"""

# ---------------- ROUTES ----------------
@app.route("/", methods=["GET","POST"])
def index():
    cleanup_expired()
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row

    if session.get("user_id") and request.method=="POST":
        title = request.form["title"]
        content = request.form["content"]
        expire = int(request.form["expire"])
        private_password = request.form.get("private_password")
        expire_at = int(time.time()) + expire if expire>0 else None
        conn.execute("INSERT INTO pastes(user_id,title,content,created_at,expire_at,private_password) VALUES (?,?,?,?,?,?)",
                     (session["user_id"],title,content,int(time.time()),expire_at,private_password))
        conn.commit()

    q = request.args.get("q","")
    if q:
        pastes = conn.execute("SELECT * FROM pastes WHERE title LIKE ? OR content LIKE ? ORDER BY created_at DESC", ('%'+q+'%','%'+q+'%')).fetchall()
    else:
        pastes = conn.execute("SELECT * FROM pastes ORDER BY created_at DESC").fetchall()
    pastes_list = []
    for p in pastes:
        content_html = markdown2.markdown(p["content"], extras=["fenced-code-blocks"])
        pastes_list.append({**dict(p), "content": content_html, "raw_content": p["content"]})
    conn.close()
    return render_template_string(HOME_TEMPLATE, pastes=pastes_list)

@app.route("/paste/<int:paste_id>")
def view_paste(paste_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    paste = conn.execute("SELECT * FROM pastes WHERE id=?", (paste_id,)).fetchone()
    conn.close()
    if not paste: return "Paste not found", 404
    content_html = markdown2.markdown(paste['content'], extras=["fenced-code-blocks"])
    return f"<html><body style='background:black;color:#ff0000;font-family:monospace;'><h1>{paste['title']}</h1><div>{content_html}</div><a href='/'>Back</a></body></html>"

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["is_admin"] = bool(user["is_admin"])
            return redirect("/")
        else:
            return "Invalid credentials"
    return render_template_string(LOGIN_TEMPLATE)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]
        hashed = generate_password_hash(password)
        conn = sqlite3.connect(DB_FILE)
        try:
            conn.execute("INSERT INTO users(username,password,email) VALUES (?,?,?)", (username,hashed,email))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return "Username or email already exists"
        conn.close()
        return redirect("/login")
    return render_template_string(REGISTER_TEMPLATE)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/admin", methods=["GET","POST"])
def admin_panel():
    if not session.get("is_admin"): return "Access denied",403
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    if request.method=="POST":
        action = request.form.get("action")
        target_id = request.form.get("target_id")
        new_username = request.form.get("new_username")
        if action=="delete_user": conn.execute("DELETE FROM users WHERE id=?", (target_id,))
        elif action=="promote_user": conn.execute("UPDATE users SET is_admin=1 WHERE id=?", (target_id,))
        elif action=="demote_user": conn.execute("UPDATE users SET is_admin=0 WHERE id=?", (target_id,))
        elif action=="delete_paste": conn.execute("DELETE FROM pastes WHERE id=?", (target_id,))
        elif action=="change_username" and new_username:
            conn.execute("UPDATE users SET username=? WHERE id=?", (new_username,target_id))
        conn.commit()
    users = conn.execute("SELECT id,username,email,is_admin FROM users").fetchall()
    pastes = conn.execute("SELECT id,title,user_id,created_at FROM pastes ORDER BY created_at DESC").fetchall()
    conn.close()

    html = "<html><head><title>Admin Panel</title><style>"
    html += "body {background:black;color:#ff0000;font-family:monospace;padding:20px;} button{background:#ff0000;color:black;padding:5px 10px;border:none;border-radius:5px;}"
    html += "</style></head><body><h1>Admin Panel</h1>"
    html += "<h2>Users</h2><ul>"
    for u in users:
        html += f"<li>{u['username']} ({'Admin' if u['is_admin'] else 'User'}) - {u['email']}"
        if u['id'] != session['user_id']:
            html += f"""
            <form method='POST' style='display:inline'>
            <input type='hidden' name='target_id' value='{u['id']}'>
            <input type='text' name='new_username' placeholder='New username'>
            <button name='action' value='change_username'>Change Username</button>
            <button name='action' value='delete_user'>Delete</button>
            <button name='action' value='promote_user'>Promote</button>
            <button name='action' value='demote_user'>Demote</button>
            </form>
            """
        html += "</li>"
    html += "</ul><h2>Pastes</h2><ul>"
    for p in pastes:
        html += f"<li>{p['title']} (ID:{p['id']})"
        html += f"<form method='POST' style='display:inline'><input type='hidden' name='target_id' value='{p['id']}'><button name='action' value='delete_paste'>Delete</button></form></li>"
    html += "</ul><a href='/'>Back to Home</a></body></html>"
    return html

if __name__=="__main__":
    app.run(debug=True)
