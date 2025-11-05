import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import (
    Flask, request, redirect, url_for, session, g, abort,
    render_template_string, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# --------------------------------------------------------------------
# Config
# --------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-this")
DB_PATH = os.environ.get("DB_PATH", "social.db")

# Subidas
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8MB
BASE_STATIC = os.path.join(os.path.dirname(__file__), "static")
UPLOAD_BASE = os.path.join(BASE_STATIC, "uploads")
AVATAR_DIR = os.path.join(UPLOAD_BASE, "avatars")
POSTS_DIR = os.path.join(UPLOAD_BASE, "posts")
ALLOWED_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}

# Asegurar carpetas de estáticos/subidas
for d in (BASE_STATIC, UPLOAD_BASE, AVATAR_DIR, POSTS_DIR):
    os.makedirs(d, exist_ok=True)

# --------------------------------------------------------------------
# DB Helpers
# --------------------------------------------------------------------
def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def column_exists(db, table: str, column: str) -> bool:
    rows = db.execute(f"PRAGMA table_info({table})").fetchall()
    for r in rows:
        if r["name"] == column:
            return True
    return False

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        display_name TEXT NOT NULL,
        bio TEXT DEFAULT '',
        avatar_url TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        image_url TEXT DEFAULT '',
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS reactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        type TEXT NOT NULL DEFAULT 'like',
        created_at TEXT NOT NULL,
        UNIQUE (post_id, user_id, type),
        FOREIGN KEY (post_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL,
        recipient_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (recipient_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE INDEX IF NOT EXISTS idx_posts_user ON posts(user_id);
    CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id);
    CREATE INDEX IF NOT EXISTS idx_reactions_post ON reactions(post_id);
    CREATE INDEX IF NOT EXISTS idx_messages_pair ON messages(sender_id, recipient_id);
    """)
    if not column_exists(db, "posts", "image_url"):
        db.execute("ALTER TABLE posts ADD COLUMN image_url TEXT DEFAULT ''")
    db.commit()

@app.before_request
def ensure_db():
    init_db()

# --------------------------------------------------------------------
# Auth Helpers
# --------------------------------------------------------------------
def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return u

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Debes iniciar sesión.")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

# --------------------------------------------------------------------
# Template (único)
# --------------------------------------------------------------------
TPL = r"""
<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>LAPIZLAZULI - Demo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {
  --bg: #0e0d14;
  --card: #161622;
  --text: #e7e6f2;
  --muted: #a8a6bf;
  --primary: #6a00f4;
  --primary-2: #7b2cbf;
  --primary-3: #9d4edd;
  --primary-4: #3a0ca3;
  --border: #242436;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: radial-gradient(1000px 500px at 10% 10%, rgba(58,12,163,0.25), transparent),
              radial-gradient(800px 400px at 90% 0%, rgba(157,78,221,0.18), transparent),
              linear-gradient(160deg, #0b0a12 0%, #121222 100%);
  color: var(--text);
  font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
}
a { color: var(--primary-3); text-decoration: none; }
a:hover { text-decoration: underline; }
nav {
  background: linear-gradient(90deg, var(--primary-4) 0%, var(--primary-2) 50%, var(--primary) 100%);
  padding: 14px 18px;
  display: flex; align-items: center; justify-content: space-between;
  position: sticky; top: 0; z-index: 10;
}
.brand { font-weight: 800; letter-spacing: 0.5px; color: #fff; }
nav a { color: #fff; margin-right: 14px; font-weight: 600; }
.nav-right a { margin-left: 12px; }
.container { max-width: 980px; margin: 22px auto; padding: 0 14px; }
.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px;
  margin-bottom: 16px;
  box-shadow: 0 10px 30px rgba(61,0,210,0.10);
}
.btn {
  display: inline-block; border: none; background: var(--primary-2);
  color: #fff; padding: 10px 14px; border-radius: 10px; cursor: pointer;
  font-weight: 600;
}
.btn.secondary { background: #232336; color: var(--text); }
.btn.small { padding: 6px 10px; font-size: 13px; }
.btn:hover { filter: brightness(1.08); }
input[type="text"], input[type="password"], textarea {
  width: 100%; background: #121224; color: var(--text);
  border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
}
textarea { min-height: 90px; resize: vertical; }
.row { display: flex; gap: 16px; }
.col { flex: 1; }
.meta { color: var(--muted); font-size: 13px; }
hr.sep { border: none; border-top: 1px solid var(--border); margin: 12px 0; }
.post { margin-bottom: 12px; }
.avatar {
  width: 40px; height: 40px; border-radius: 50%;
  background: linear-gradient(120deg, var(--primary), var(--primary-2));
  display: inline-flex; align-items: center; justify-content: center;
  font-weight: 800; overflow: hidden;
}
.avatar-img { width: 100%; height: 100%; object-fit: cover; display: block; }
.header { display:flex; gap:10px; align-items:center; }
.like { color: #ff6bff; font-weight: 700; }
.flash { background: #1d1530; border-left: 4px solid var(--primary-3); padding: 8px 10px; margin-bottom: 10px; border-radius: 8px; }
ul { padding-left: 18px; }
.thread { max-height: 460px; overflow: auto; padding-right: 6px; }
.msg { padding: 8px 10px; border-radius: 10px; margin: 6px 0; max-width: 70%; }
.msg.me { background: #262444; margin-left: auto; }
.msg.other { background: #1f1d35; }
.search { display: inline-block; }
.search input {
  width: 240px;
  background: rgba(0,0,0,0.18);
  color: #fff;
  border-color: rgba(255,255,255,0.25);
}
.small { font-size: 12px; color: var(--muted); }
.center { text-align: center; }
.footer { color: var(--muted); font-size: 12px; text-align: center; margin: 18px 0; }

.post-image-wrap { position: relative; border-radius: 12px; overflow: hidden; border: 1px solid var(--border); }
.post-image { width: 100%; display: block; }
.overlay-text {
  position: absolute; left: 0; right: 0; bottom: 0;
  padding: 12px; color: #fff; font-weight: 700;
  background: linear-gradient(to top, rgba(0,0,0,0.65), rgba(0,0,0,0.0));
  text-shadow: 0 1px 2px rgba(0,0,0,.8);
}
.form-hint { color: var(--muted); font-size: 12px; margin-top: 6px; }
.result-item { display:flex; align-items:center; justify-content: space-between; gap:12px; }
.result-left { display:flex; align-items:center; gap:10px; }
</style>
</head>
<body>
<nav>
  <div style="display:flex; align-items:center; gap:14px;">
    <a class="brand" href="{{ url_for('home') }}">LAPIZLAZULI</a>
    <form class="search" method="get" action="{{ url_for('search') }}">
      <input type="text" name="q" placeholder="Buscar perfiles..." value="{{ q|default('') }}" aria-label="Buscar perfiles">
    </form>
  </div>
  <div class="nav-right">
    {% if me %}
      <a href="{{ url_for('home') }}">Inicio</a>
      <a href="{{ url_for('messages') }}">Mensajes</a>
      <a href="{{ url_for('profile', username=me['username']) }}">Perfil</a>
      <a href="{{ url_for('logout') }}">Salir</a>
    {% else %}
      <a href="{{ url_for('login') }}">Entrar</a>
      <a href="{{ url_for('register') }}">Crear cuenta</a>
    {% endif %}
  </div>
</nav>

<div class="container">
  {% for m in get_flashed_messages() %}
    <div class="flash">{{ m }}</div>
  {% endfor %}

  {% if view == 'home' %}
    {% if me %}
      <div class="card">
        <form method="post" action="{{ url_for('create_post') }}" enctype="multipart/form-data">
          <label for="content"><b>¿Qué estás pensando?</b></label>
          <textarea name="content" id="content" maxlength="500" placeholder="Escribe algo (opcional si subes imagen)"></textarea>
          <div style="margin-top:8px;">
            <input type="file" name="image" accept="image/*">
            <div class="form-hint">Puedes subir una imagen y opcionalmente escribir texto que se verá encima.</div>
          </div>
          <div style="margin-top:8px;">
            <button class="btn" type="submit">Publicar</button>
          </div>
        </form>
      </div>
      {% for p in posts %}
        <div class="card post">
          <div class="header">
            <div class="avatar">
              {% if p.avatar_url %}
                <img class="avatar-img" src="{{ p.avatar_url }}" alt="avatar">
              {% else %}
                {{ p.initials }}
              {% endif %}
            </div>
            <div>
              <div><a href="{{ url_for('profile', username=p.username) }}"><b>{{ p.display_name }}</b></a> <span class="small">@{{ p.username }}</span></div>
              <div class="meta">{{ p.created_at }}</div>
            </div>
          </div>

          {% if p.image_url %}
            <div class="post-image-wrap" style="margin-top:10px;">
              <img class="post-image" src="{{ p.image_url }}" alt="post">
              {% if p.content %}
                <div class="overlay-text">{{ p.content }}</div>
              {% endif %}
            </div>
          {% elif p.content %}
            <div style="margin-top:10px; white-space: pre-wrap;">{{ p.content }}</div>
          {% endif %}

          <div style="margin-top:8px;">
            {% if me %}
              <form style="display:inline;" method="post" action="{{ url_for('toggle_reaction', post_id=p.id) }}">
                <input type="hidden" name="type" value="like">
                <button class="btn secondary" type="submit">{% if p.liked_by_me %}💜 Quitar like{% else %}💜 Me gusta{% endif %} ({{ p.likes_count }})</button>
              </form>
            {% else %}
              <span class="like">💜 {{ p.likes_count }}</span>
            {% endif %}
            <span style="margin-left:8px;" class="meta">💬 {{ p.comments_count }}</span>
          </div>
          <hr class="sep">
          <div>
            {% for c in p.comments %}
              <div style="margin:6px 0;">
                <b><a href="{{ url_for('profile', username=c.username) }}">{{ c.display_name }}</a></b>:
                <span style="white-space: pre-wrap;">{{ c.content }}</span>
                <span class="small"> · {{ c.created_at }}</span>
              </div>
            {% endfor %}
            {% if me %}
              <form method="post" action="{{ url_for('add_comment', post_id=p.id) }}">
                <input type="text" name="content" placeholder="Escribe un comentario..." maxlength="300" required>
              </form>
            {% endif %}
          </div>
        </div>
      {% endfor %}
    {% else %}
      <div class="card center">
        <h2>Bienvenido a LAPIZLAZULI</h2>
        <p>La mejor red social del fokinword</p>
        <p><a class="btn" href="{{ url_for('register') }}">Crear cuenta</a></p>
      </div>
    {% endif %}

  {% elif view == 'login' %}
    <div class="card">
      <h2>Iniciar sesión</h2>
      <form method="post">
        <label>Usuario</label>
        <input type="text" name="username" required>
        <label>Contraseña</label>
        <input type="password" name="password" required>
        <div style="margin-top:10px;">
          <button class="btn" type="submit">Entrar</button>
          <a class="btn secondary" href="{{ url_for('register') }}">Crear cuenta</a>
        </div>
      </form>
    </div>

  {% elif view == 'register' %}
    <div class="card">
      <h2>Crear cuenta</h2>
      <form method="post">
        <label>Usuario</label>
        <input type="text" name="username" minlength="3" maxlength="20" required>
        <label>Nombre público</label>
        <input type="text" name="display_name" maxlength="40" required>
        <label>Contraseña</label>
        <input type="password" name="password" minlength="6" required>
        <div style="margin-top:10px;">
          <button class="btn" type="submit">Registrarme</button>
          <a class="btn secondary" href="{{ url_for('login') }}">Ya tengo cuenta</a>
        </div>
      </form>
    </div>

  {% elif view == 'profile' %}
    <div class="card">
      <div class="header">
        <div class="avatar" style="width:64px;height:64px;">
          {% if prof.avatar_url %}
            <img class="avatar-img" src="{{ prof.avatar_url }}" alt="avatar">
          {% else %}
            <span style="font-size:20px;">{{ prof.initials }}</span>
          {% endif %}
        </div>
        <div>
          <div><b style="font-size:20px;">{{ prof.display_name }}</b> <span class="small">@{{ prof.username }}</span></div>
          <div class="meta">Miembro desde {{ prof.created_at }}</div>
          {% if me and me['id'] != prof.id %}
            <div style="margin-top:8px;">
              <a class="btn small" href="{{ url_for('thread', username=prof.username) }}">Enviar mensaje</a>
            </div>
          {% endif %}
        </div>
      </div>
      {% if prof.bio %}
        <div style="margin-top:10px; white-space: pre-wrap;">{{ prof.bio }}</div>
      {% endif %}
    </div>

    {% if me and me['id'] == prof.id %}
      <div class="card">
        <h3>Editar perfil</h3>
        <form method="post" action="{{ url_for('edit_profile') }}" enctype="multipart/form-data">
          <label>Nombre público</label>
          <input type="text" name="display_name" maxlength="40" value="{{ prof.display_name }}" required>
          <label style="margin-top:8px;">Descripción</label>
          <textarea name="bio" maxlength="300" placeholder="Cuéntanos sobre ti...">{{ prof.bio }}</textarea>
          <label style="margin-top:8px;">Foto de perfil</label>
          <input type="file" name="avatar" accept="image/*">
          <div class="form-hint">Formatos: PNG/JPG/JPEG/GIF/WEBP. Tamaño máx ~8MB.</div>
          <div style="margin-top:10px;">
            <button class="btn" type="submit">Guardar cambios</button>
          </div>
        </form>
      </div>
    {% endif %}

    {% for p in posts %}
      <div class="card post">
        <div class="meta">{{ p.created_at }}</div>
        {% if p.image_url %}
          <div class="post-image-wrap" style="margin-top:6px;">
            <img class="post-image" src="{{ p.image_url }}" alt="post">
            {% if p.content %}
              <div class="overlay-text">{{ p.content }}</div>
            {% endif %}
          </div>
        {% elif p.content %}
          <div style="margin-top:6px; white-space: pre-wrap;">{{ p.content }}</div>
        {% endif %}
        <div style="margin-top:8px;">
          {% if me %}
            <form style="display:inline;" method="post" action="{{ url_for('toggle_reaction', post_id=p.id) }}">
              <input type="hidden" name="type" value="like">
              <button class="btn secondary" type="submit">{% if p.liked_by_me %}💜 Quitar like{% else %}💜 Me gusta{% endif %} ({{ p.likes_count }})</button>
            </form>
          {% else %}
            <span class="like">💜 {{ p.likes_count }}</span>
          {% endif %}
          <span style="margin-left:8px;" class="meta">💬 {{ p.comments_count }}</span>
        </div>
      </div>
    {% endfor %}

  {% elif view == 'messages' %}
    <div class="row">
      <div class="col">
        <div class="card">
          <h3>Conversaciones</h3>
          <ul>
            {% for u in convos %}
              <li><a href="{{ url_for('thread', username=u.username) }}">{{ u.display_name }} <span class="small">@{{ u.username }}</span></a></li>
            {% endfor %}
            {% if convos|length == 0 %}
              <li class="meta">No tienes conversaciones aún.</li>
            {% endif %}
          </ul>
        </div>
      </div>
      <div class="col">
        <div class="card center">
          <p>Elige una conversación a la izquierda o inicia una desde un perfil.</p>
        </div>
      </div>
    </div>

  {% elif view == 'thread' %}
    <div class="card">
      <h3>Chat con {{ other.display_name }} <span class="small">@{{ other.username }}</span></h3>
      <div class="thread">
        {% for m in messages %}
          <div class="msg {% if m.me %}me{% else %}other{% endif %}">
            <div>{{ m.content }}</div>
            <div class="small">{{ m.created_at }}</div>
          </div>
        {% endfor %}
      </div>
      <form method="post" style="margin-top:10px;">
        <input type="text" name="content" placeholder="Escribe un mensaje..." maxlength="500" required>
      </form>
    </div>

  {% elif view == 'search' %}
    <div class="card">
      <h3>Buscar perfiles</h3>
      <form method="get" action="{{ url_for('search') }}">
        <input type="text" name="q" placeholder="Busca por usuario o nombre..." value="{{ q|default('') }}" autofocus>
      </form>
    </div>
    <div class="card">
      {% if q %}
        <div class="meta">Resultados para "{{ q }}": {{ results|length }}</div>
        <ul style="list-style:none; padding-left:0;">
          {% for u in results %}
            <li class="result-item" style="margin:10px 0;">
              <div class="result-left">
                <div class="avatar">
                  {% if u.avatar_url %}
                    <img class="avatar-img" src="{{ u.avatar_url }}" alt="avatar">
                  {% else %}
                    {{ u.initials }}
                  {% endif %}
                </div>
                <div>
                  <a href="{{ url_for('profile', username=u.username) }}"><b>{{ u.display_name }}</b></a>
                  <span class="small">@{{ u.username }}</span>
                </div>
              </div>
              <div>
                {% if me and u.username != me['username'] %}
                  <a class="btn small" href="{{ url_for('thread', username=u.username) }}">Enviar mensaje</a>
                {% elif not me %}
                  <a class="btn small" href="{{ url_for('login') }}">Entrar para enviar</a>
                {% endif %}
              </div>
            </li>
          {% endfor %}
        </ul>
        {% if results|length == 0 %}
          <div class="meta">Sin resultados.</div>
        {% endif %}
      {% else %}
        <div class="meta">Escribe para buscar perfiles.</div>
      {% endif %}
    </div>
  {% endif %}

  <div class="footer">Demo educativa · Flask + SQLite · Morados/azules</div>
</div>
</body>
</html>
"""

# --------------------------------------------------------------------
# Utilities
# --------------------------------------------------------------------
def fmt_time(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ts

def initials_of(name: str) -> str:
    if not name:
        return "?"
    parts = [p for p in name.strip().split(" ") if p]
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTS

def save_image(file_storage, kind: str) -> str:
    if not file_storage or file_storage.filename == "":
        return ""
    if not allowed_file(file_storage.filename):
        return ""
    filename = secure_filename(file_storage.filename)
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
    name, ext = os.path.splitext(filename)
    safe = f"{name}_{ts}{ext.lower()}"
    if kind == "avatar":
        dst_dir = AVATAR_DIR
        url_prefix = "/static/uploads/avatars"
    else:
        dst_dir = POSTS_DIR
        url_prefix = "/static/uploads/posts"
    os.makedirs(dst_dir, exist_ok=True)
    path = os.path.join(dst_dir, safe)
    file_storage.save(path)
    return f"{url_prefix}/{safe}"

# --------------------------------------------------------------------
# Routes - Usuarios y perfiles
# --------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    me = current_user()
    if request.method == "POST":
        username = request.form.get("username","").strip().lower()
        display_name = request.form.get("display_name","").strip()
        password = request.form.get("password","")
        if not (3 <= len(username) <= 20):
            flash("Usuario debe tener 3-20 caracteres.")
        elif len(password) < 6:
            flash("La contraseña debe tener al menos 6 caracteres.")
        elif not display_name:
            flash("El nombre público es requerido.")
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?, ?, ?, ?)",
                    (username, generate_password_hash(password), display_name, datetime.utcnow().isoformat())
                )
                db.commit()
                flash("Cuenta creada. Ahora inicia sesión.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Ese usuario ya existe.")
    return render_template_string(TPL, view="register", me=me)

@app.route("/login", methods=["GET", "POST"])
def login():
    me = current_user()
    if request.method == "POST":
        username = request.form.get("username","").strip().lower()
        password = request.form.get("password","")
        db = get_db()
        u = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if u and check_password_hash(u["password_hash"], password):
            session["user_id"] = u["id"]
            flash("¡Bienvenido!")
            return redirect(url_for("home"))
        else:
            flash("Credenciales inválidas.")
    return render_template_string(TPL, view="login", me=me)

@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada.")
    return redirect(url_for("home"))

@app.route("/u/<username>")
def profile(username):
    me = current_user()
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not u:
        abort(404)
    posts = fetch_posts(me_id=me["id"] if me else None, user_id=u["id"])
    prof = dict(u)
    prof["initials"] = initials_of(prof["display_name"])
    prof["created_at"] = fmt_time(prof["created_at"])
    return render_template_string(TPL, view="profile", me=me, prof=prof, posts=posts)

@app.route("/profile/edit", methods=["POST"])
@login_required
def edit_profile():
    me = current_user()
    display_name = (request.form.get("display_name") or "").strip()
    bio = (request.form.get("bio") or "").strip()
    avatar_file = request.files.get("avatar")
    avatar_url = save_image(avatar_file, "avatar") if avatar_file else ""
    if not display_name:
        flash("El nombre público es requerido.")
        return redirect(url_for("profile", username=me["username"]))
    db = get_db()
    if avatar_url:
        db.execute("UPDATE users SET display_name = ?, bio = ?, avatar_url = ? WHERE id = ?",
                   (display_name, bio, avatar_url, me["id"]))
    else:
        db.execute("UPDATE users SET display_name = ?, bio = ? WHERE id = ?",
                   (display_name, bio, me["id"]))
    db.commit()
    flash("Perfil actualizado.")
    return redirect(url_for("profile", username=me["username"]))

# --------------------------------------------------------------------
# Routes - Publicaciones, Comentarios, Reacciones
# --------------------------------------------------------------------
def fetch_posts(me_id=None, user_id=None, limit=50):
    db = get_db()
    args = []
    where = ""
    if user_id:
        where = "WHERE p.user_id = ?"
        args.append(user_id)
    rows = db.execute(f"""
        SELECT p.*, u.username, u.display_name, u.avatar_url,
               (SELECT COUNT(*) FROM reactions r WHERE r.post_id = p.id) AS likes_count,
               (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count
        FROM posts p
        JOIN users u ON u.id = p.user_id
        {where}
        ORDER BY p.id DESC
        LIMIT ?
    """, (*args, limit)).fetchall()

    posts = []
    for r in rows:
        item = dict(r)
        item["created_at"] = fmt_time(item["created_at"])
        item["initials"] = initials_of(item["display_name"])
        if me_id:
            liked = db.execute(
                "SELECT 1 FROM reactions WHERE post_id = ? AND user_id = ? AND type = 'like'",
                (item["id"], me_id)
            ).fetchone()
            item["liked_by_me"] = bool(liked)
        else:
            item["liked_by_me"] = False
        comms = db.execute("""
            SELECT c.*, u.username, u.display_name
            FROM comments c
            JOIN users u ON u.id = c.user_id
            WHERE c.post_id = ?
            ORDER BY c.id ASC
        """, (item["id"],)).fetchall()
        item["comments"] = [
            {
                "id": c["id"],
                "content": c["content"],
                "username": c["username"],
                "display_name": c["display_name"],
                "created_at": fmt_time(c["created_at"])
            } for c in comms
        ]
        posts.append(item)
    return posts

@app.route("/", methods=["GET"])
def home():
    me = current_user()
    posts = fetch_posts(me_id=me["id"] if me else None) if me else []
    return render_template_string(TPL, view="home", me=me, posts=posts)

@app.route("/post/create", methods=["POST"])
@login_required
def create_post():
    me = current_user()
    content = (request.form.get("content") or "").strip()
    img_file = request.files.get("image")
    image_url = save_image(img_file, "post") if img_file else ""
    if not content and not image_url:
        flash("Agrega texto o selecciona una imagen.")
        return redirect(url_for("home"))
    if content and len(content) > 500:
        flash("Máximo 500 caracteres.")
        return redirect(url_for("home"))
    db = get_db()
    db.execute(
        "INSERT INTO posts (user_id, content, image_url, created_at) VALUES (?, ?, ?, ?)",
        (me["id"], content, image_url, datetime.utcnow().isoformat())
    )
    db.commit()
    return redirect(url_for("home"))

@app.route("/comment/<int:post_id>", methods=["POST"])
@login_required
def add_comment(post_id):
    me = current_user()
    content = (request.form.get("content") or "").strip()
    if not content:
        flash("Comentario vacío.")
        return redirect(url_for("home"))
    db = get_db()
    post = db.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
    if not post:
        flash("Publicación no encontrada.")
        return redirect(url_for("home"))
    db.execute(
        "INSERT INTO comments (post_id, user_id, content, created_at) VALUES (?, ?, ?, ?)",
        (post_id, me["id"], content, datetime.utcnow().isoformat())
    )
    db.commit()
    return redirect(url_for("home"))

@app.route("/react/<int:post_id>", methods=["POST"])
@login_required
def toggle_reaction(post_id):
    me = current_user()
    rtype = request.form.get("type","like")
    if rtype != "like":
        rtype = "like"
    db = get_db()
    exists = db.execute(
        "SELECT id FROM reactions WHERE post_id = ? AND user_id = ? AND type = ?",
        (post_id, me["id"], rtype)
    ).fetchone()
    if exists:
        db.execute("DELETE FROM reactions WHERE id = ?", (exists["id"],))
    else:
        db.execute(
            "INSERT OR IGNORE INTO reactions (post_id, user_id, type, created_at) VALUES (?, ?, ?, ?)",
            (post_id, me["id"], rtype, datetime.utcnow().isoformat())
        )
    db.commit()
    return redirect(url_for("home"))

# --------------------------------------------------------------------
# Búsqueda de perfiles
# --------------------------------------------------------------------
@app.route("/search", methods=["GET"])
def search():
    me = current_user()
    q = (request.args.get("q") or "").strip()
    results = []
    if q:
        db = get_db()
        pattern = f"%{q.lower()}%"
        rows = db.execute("""
            SELECT username, display_name, avatar_url, created_at
            FROM users
            WHERE LOWER(username) LIKE ? OR LOWER(display_name) LIKE ?
            ORDER BY username ASC
            LIMIT 30
        """, (pattern, pattern)).fetchall()
        for u in rows:
            results.append({
                "username": u["username"],
                "display_name": u["display_name"],
                "avatar_url": u["avatar_url"],
                "initials": initials_of(u["display_name"])
            })
    return render_template_string(TPL, view="search", me=me, q=q, results=results)

# --------------------------------------------------------------------
# Routes - Mensajería privada
# --------------------------------------------------------------------
@app.route("/messages")
@login_required
def messages():
    me = current_user()
    db = get_db()
    convos = db.execute("""
        SELECT DISTINCT
            CASE WHEN m.sender_id = ? THEN m.recipient_id ELSE m.sender_id END AS other_id
        FROM messages m
        WHERE m.sender_id = ? OR m.recipient_id = ?
    """, (me["id"], me["id"], me["id"])).fetchall()
    users = []
    for row in convos:
        u = db.execute("SELECT id, username, display_name FROM users WHERE id = ?", (row["other_id"],)).fetchone()
        if u:
            users.append(u)
    return render_template_string(TPL, view="messages", me=me, convos=users)

@app.route("/messages/<username>", methods=["GET", "POST"])
@login_required
def thread(username):
    me = current_user()
    db = get_db()
    other = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not other:
        abort(404)
    if request.method == "POST":
        content = (request.form.get("content") or "").strip()
        if content:
            db.execute(
                "INSERT INTO messages (sender_id, recipient_id, content, created_at) VALUES (?, ?, ?, ?)",
                (me["id"], other["id"], content, datetime.utcnow().isoformat())
            )
            db.commit()
        return redirect(url_for("thread", username=username))
    msgs = db.execute("""
        SELECT * FROM messages
        WHERE (sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?)
        ORDER BY id ASC
    """, (me["id"], other["id"], other["id"], me["id"])).fetchall()
    messages = []
    for m in msgs:
        messages.append({
            "id": m["id"],
            "content": m["content"],
            "created_at": fmt_time(m["created_at"]),
            "me": m["sender_id"] == me["id"]
        })
    return render_template_string(TPL, view="thread", me=me, other=other, messages=messages)

# --------------------------------------------------------------------
# Entry
# --------------------------------------------------------------------
if __name__ == "__main__":
    import os
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True) if os.path.dirname(DB_PATH) else None
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)


