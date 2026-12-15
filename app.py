import os, sqlite3, secrets, random, hmac
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request, session, redirect, render_template_string, abort, g
app=Flask(__name__)
app.secret_key=os.environ['SECRET_KEY']
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax')
DB=os.environ.get('DB_PATH','/data/santa.db')
ADMIN=os.environ['ADMIN_PASSWORD']
def db():
    if 'db' not in g:
        os.makedirs(os.path.dirname(os.path.abspath(DB)),exist_ok=True)
        g.db=sqlite3.connect(DB,timeout=20)
        g.db.row_factory=sqlite3.Row
        g.db.executescript("CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY,name TEXT UNIQUE,token TEXT UNIQUE,age INTEGER,wish TEXT,recipient INTEGER,ready INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,phase TEXT); INSERT OR IGNORE INTO settings VALUES(1,'registration');")
    return g.db
@app.teardown_appcontext
def close(e):
    if 'db' in g: g.db.close()
def phase():
    return db().execute('SELECT phase FROM settings').fetchone()[0]
def csrf():
    if 'csrf' not in session: session['csrf']=secrets.token_urlsafe(24)
    return session['csrf']
@app.before_request
def protect():
    if request.method=='POST' and not hmac.compare_digest(request.form.get('csrf',''),csrf()): abort(403)
BASE="""<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1"><title>VBRANDU Secret Santa</title><style>
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top,#244e40,#081f19 75%);color:#fff8e8;font:16px system-ui;min-height:100vh}main{max-width:760px;margin:auto;padding:48px 20px}header{text-align:center;letter-spacing:4px;color:#e6c77d}h1{font: bold clamp(40px,8vw,76px) Georgia;margin:18px 0;text-align:center}h2{font-family:Georgia}section{background:#ffffff0c;border:1px solid #bda66b66;border-radius:24px;padding:24px;margin:20px 0}input,textarea,button{font:inherit;padding:13px;border-radius:10px;width:100%;margin:7px 0;border:1px solid #cbbd99}button{background:#a52c37;color:white;border:0;font-weight:bold;cursor:pointer}a{color:#f0d08b;overflow-wrap:anywhere}small{color:#ddd}summary{cursor:pointer;font-size:24px}details[open] div{animation:reveal .8s ease-out}@keyframes reveal{from{opacity:0;transform:scale(.7)}to{opacity:1;transform:scale(1)}}footer{text-align:center;color:#c9bda5;margin-top:30px}</style></head><body><main><header>VBRANDU • CHRISTMAS 2026</header><h1>Secret Santa</h1><p style="text-align:center">A little mystery. A lot of joy. 🎄</p>CONTENT<footer>23 December 2026 · 2 PM IST · Minimum gift ₹499</footer></main></body></html>"""
def page(content,**kw):
    return render_template_string(BASE.replace('CONTENT',content),csrf=csrf(),**kw)
def form(body):
    return '<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">'+body+'</form>'
@app.route('/')
def home():
    return page('<section><h2>Welcome to the celebration</h2><p>Registration: December 16 · Reveal: December 17</p><p>Use your personal invitation link from Christina to join the game.</p><a href="/admin">Admin access</a></section>')
@app.route('/admin',methods=['GET','POST'])
def admin():
    if not session.get('admin'):
        if request.method=='POST':
            if request.form.get('email','').lower()=='christina@vbrandu.co' and hmac.compare_digest(request.form.get('password',''),ADMIN):
                session['admin']=True
                return redirect('/admin')
            abort(403)
        return page('<section><h2>Admin login</h2>'+form('<input name="email" type="email" required placeholder="Email"><input name="password" type="password" required placeholder="Password"><button>Sign in</button>')+'</section>')
    c=db()
    if request.method=='POST':
        action=request.form.get('action')
        c.execute('BEGIN IMMEDIATE')
        if action=='add' and phase()=='registration':
            for name in request.form.get('names','').splitlines():
                if name.strip(): c.execute('INSERT OR IGNORE INTO people(name,token) VALUES(?,?)',(name.strip()[:100],secrets.token_urlsafe(32)))
        elif action=='draw' and phase()=='registration':
            rows=c.execute('SELECT id FROM people').fetchall()
            if len(rows)<2 or c.execute('SELECT COUNT(*) FROM people WHERE wish IS NULL').fetchone()[0]: abort(400,'At least two employees and all registrations required.')
            ids=[r[0] for r in rows]; random.SystemRandom().shuffle(ids)
            for i,p in enumerate(ids): c.execute('UPDATE people SET recipient=? WHERE id=?',(ids[(i+1)%len(ids)],p))
            c.execute("UPDATE settings SET phase='reveal'")
        elif action=='logout': session.clear()
        c.commit()
        return redirect('/admin')
    rows=c.execute('SELECT * FROM people ORDER BY name').fetchall()
    return page('<section><h2>Admin dashboard</h2><p>Phase: {{phase}}</p>'+form('<textarea name="names" placeholder="One employee name per line"></textarea><button name="action" value="add">Add employees</button>')+form('<button name="action" value="draw">Lock registrations & reveal assignments</button>')+'<p>Only draw once everyone has registered. Share each private link individually.</p>{% for p in rows %}<section><b>{{p.name}}</b> · {{ "Registered" if p.wish else "Pending" }} · {{ "Gift ready" if p.ready else "Not ready" }}<p><a href="{{request.url_root}}join/{{p.token}}">{{request.url_root}}join/{{p.token}}</a></p></section>{% endfor %}'+form('<button name="action" value="logout">Sign out</button>')+'</section>',rows=rows,phase=phase())
@app.route('/join/<token>',methods=['GET','POST'])
def join(token):
    c=db(); p=c.execute('SELECT * FROM people WHERE token=?',(token,)).fetchone()
    if not p: abort(404)
    if request.method=='POST':
        c.execute('BEGIN IMMEDIATE')
        if phase()=='registration':
            age=request.form.get('age',type=int); wish=request.form.get('wish','').strip()
            if age is None or not 1<=age<=120 or not wish or len(wish)>500: abort(400)
            c.execute('UPDATE people SET age=?,wish=? WHERE id=?',(age,wish,p['id']))
        elif request.form.get('ready')=='yes': c.execute('UPDATE people SET ready=1 WHERE id=?',(p['id'],))
        c.commit(); return redirect(request.path)
    if phase()=='registration':
        return page('<section><h2>Hello, {{p.name}}!</h2><p>Tell Santa what you would love to receive. Minimum gift value ₹499.</p>'+form('<input name="age" type="number" min="1" max="120" required placeholder="Age" value="{{p.age or \'\'}}"><textarea name="wish" required maxlength="500" placeholder="Your wishlist">{{p.wish or \'\'}}</textarea><button>Save my wishlist</button>')+'{% if p.wish %}<p>Registration saved. Keep this link for reveal day!</p>{% endif %}</section>',p=p)
    target=c.execute('SELECT name,wish FROM people WHERE id=?',(p['recipient'],)).fetchone()
    return page('<section><h2>Hello, {{p.name}}!</h2><details><summary>🎁 Open your secret assignment</summary><div><h2>{{target.name}}</h2><p>Wishlist: {{target.wish}}</p><p>Keep your identity a secret!</p></div></details>'+form('<button name="ready" value="yes">My gift is ready</button>')+'{% if p.ready %}<p>Gift readiness confirmed!</p>{% endif %}</section>',p=p,target=target)
@app.after_request
def headers(response):
    response.headers['Cache-Control']='no-store'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Content-Type-Options']='nosniff'
    return response
