import os, sqlite3, secrets, random, hmac
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request, session, redirect, render_template_string, abort, g
app=Flask(__name__)
app.secret_key=os.environ['SECRET_KEY']
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax',PERMANENT_SESSION_LIFETIME=60*60*24*45)
DB=os.environ.get('DB_PATH','/data/santa.db')
ADMIN=os.environ['ADMIN_PASSWORD']
def db():
    if 'db' not in g:
        os.makedirs(os.path.dirname(os.path.abspath(DB)),exist_ok=True)
        g.db=sqlite3.connect(DB,timeout=20)
        g.db.row_factory=sqlite3.Row
        g.db.executescript("CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY,name TEXT UNIQUE,token TEXT UNIQUE,age INTEGER,wish TEXT,recipient INTEGER,ready INTEGER DEFAULT 0,designation TEXT DEFAULT '',claimed INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,phase TEXT); INSERT OR IGNORE INTO settings VALUES(1,'registration');")
        cols=[r[1] for r in g.db.execute('PRAGMA table_info(people)')]
        for col,ddl in (('designation',"TEXT DEFAULT ''"),('claimed','INTEGER DEFAULT 0'),('gift_stage','INTEGER DEFAULT 0')):
            if col not in cols: g.db.execute('ALTER TABLE people ADD COLUMN %s %s'%(col,ddl)); g.db.commit()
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
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top,#244e40,#081f19 75%);color:#fff8e8;font:16px system-ui;min-height:100vh}main{max-width:760px;margin:auto;padding:48px 20px}header{text-align:center;letter-spacing:4px;color:#e6c77d}h1{font: bold clamp(40px,8vw,76px) Georgia;margin:18px 0;text-align:center}h2{font-family:Georgia}section{background:#ffffff0c;border:1px solid #bda66b66;border-radius:24px;padding:24px;margin:20px 0}input,textarea,button{font:inherit;padding:13px;border-radius:10px;width:100%;margin:7px 0;border:1px solid #cbbd99}button{background:#a52c37;color:white;border:0;font-weight:bold;cursor:pointer}a{color:#f0d08b;overflow-wrap:anywhere}small{color:#ddd}summary{cursor:pointer;font-size:24px}details[open] div{animation:reveal .8s ease-out}@keyframes reveal{from{opacity:0;transform:scale(.7)}to{opacity:1;transform:scale(1)}}footer{text-align:center;color:#c9bda5;margin-top:30px}[hidden]{display:none!important}section{box-shadow:0 12px 40px #0004}button:hover{filter:brightness(1.12)}h2{color:#f0d08b} .event-clock{text-align:center;color:#e6c77d;font-weight:600;padding:12px;border:1px solid #bda66b66;border-radius:16px}@media(max-width:600px){main{padding:24px 14px}header{letter-spacing:2px;font-size:13px}section{padding:16px;border-radius:18px;margin:14px 0}h2{font-size:22px}summary{font-size:20px}.gift{font-size:72px!important}form[style*=flex]{flex-wrap:wrap}form[style*=flex] input,form[style*=flex] button{flex:1 1 100%}.event-clock{font-size:14px;padding:10px}input,textarea,button{font-size:16px;min-height:44px}footer{font-size:13px}img,table{max-width:100%}}</style></head><body><main><header>VBRANDU • CHRISTMAS 2026</header><h1>Secret Santa</h1><p style="text-align:center">A little mystery. A lot of joy. 🎄</p><div class="event-clock" id="eventClock"></div><script>function updateClock(){const d=Math.max(0,Date.parse("2026-12-23T14:00:00+05:30")-Date.now());document.getElementById("eventClock").textContent=d?Math.floor(d/86400000)+" days · "+Math.floor(d/3600000%24)+" hours · "+Math.floor(d/60000%60)+" minutes until gift exchange":"Gift exchange time!"}updateClock();setInterval(updateClock,1000)</script>CONTENT<footer>23 December 2026 · 2 PM IST · Minimum gift ₹499</footer></main></body></html>"""
def page(content,**kw):
    return render_template_string(BASE.replace('CONTENT',content),csrf=csrf(),**kw)
def form(body):
    return '<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">'+body+'</form>'
@app.route('/',methods=['GET','POST'])
def home():
    c=db()
    if session.get('pid') and c.execute('SELECT 1 FROM people WHERE id=? AND claimed=1',(session['pid'],)).fetchone(): return redirect('/play')
    session.pop('pid',None)
    if request.method=='POST':
        name=request.form.get('name','').strip()
        designation=request.form.get('designation','').strip()
        wishes=[request.form.get('wish'+str(i),'').strip() for i in range(1,4)]
        if not name or len(name)>100 or not designation or len(designation)>100 or any(not w or len(w)>160 or ' | ' in w for w in wishes): abort(400)
        c.execute('BEGIN IMMEDIATE')
        if phase()!='registration': abort(403)
        existing=c.execute('SELECT id,claimed FROM people WHERE lower(name)=lower(?)',(name,)).fetchone()
        if existing and existing['claimed']:
            c.rollback()
            return page('<section><h2>Already registered</h2><p>Use your original browser or contact Christina for help.</p><a href="/">Go back</a></section>'),409
        if existing:
            pid=existing['id']
            c.execute('UPDATE people SET designation=?,wish=?,claimed=1 WHERE id=?',(designation,' | '.join(wishes),pid))
        else:
            pid=c.execute('INSERT INTO people(name,designation,wish,token,claimed) VALUES(?,?,?,?,1)',(name,designation,' | '.join(wishes),secrets.token_urlsafe(32))).lastrowid
        c.commit()
        session.permanent=True; session['pid']=pid
        return redirect('/play')
    if phase()!='registration':
        return page('<section><h2>Registration closed</h2><p>Use your original browser or contact Christina for help.</p></section><a href="/admin">Admin access</a>')
    return page('<section><h2>Join the Christmas mission</h2><p>Minimum gift value ₹499.</p>'+form('<label>Full name</label><input name="name" required maxlength="100" placeholder="Full name"><label>Designation</label><input name="designation" required maxlength="100" placeholder="Designation">{% for i in range(1,4) %}<label>Gift preference {{i}}</label><textarea name="wish{{i}}" required maxlength="160" placeholder="Gift option {{i}}"></textarea>{% endfor %}<button>Join Secret Santa 🎄</button>')+'</section><p style="text-align:center"><a href="/admin">Admin access</a></p>')
@app.route('/play',methods=['GET','POST'])
def play():
    c=db(); p=c.execute('SELECT * FROM people WHERE id=? AND claimed=1',(session.get('pid') or 0,)).fetchone()
    if not p: return redirect('/')
    if request.method=='POST':
        c.execute('BEGIN IMMEDIATE')
        if phase()=='registration':
            wishes=[request.form.get('wish'+str(i),'').strip() for i in range(1,4)]
            if any(not w or len(w)>160 or ' | ' in w for w in wishes): abort(400)
            wish=' | '.join(wishes)
            c.execute('UPDATE people SET wish=? WHERE id=?',(wish,p['id']))
        elif phase()=='reveal' and request.form.get('ready')=='yes': c.execute('UPDATE people SET ready=1,gift_stage=3 WHERE id=?',(p['id'],))
        elif phase()=='reveal' and request.form.get('stage') in ('0','1','2','3'):
            stage=int(request.form['stage']); c.execute('UPDATE people SET gift_stage=?,ready=? WHERE id=?',(stage,int(stage==3),p['id']))
        c.commit(); return redirect('/play')
    if phase()=='registration':
        return page('<section><h2>Hello, {{p.name}}!</h2><p>Give Santa three gift options. Minimum gift value ₹499.</p>'+form('{% set wishes=(p.wish or \'\').split(\' | \') %}{% for i in range(3) %}<label>Gift wish {{i+1}}</label><textarea name="wish{{i+1}}" required maxlength="160" placeholder="Enter gift option {{i+1}}">{{wishes[i] if i < wishes|length else \'\'}}</textarea>{% endfor %}<button>Save my wishlist</button>')+'{% if p.wish %}<p>Registration saved. Come back to this same link on reveal day!</p>{% endif %}</section>',p=p)
    if phase()!='reveal':
        return page('<section><h2>Hello, {{p.name}}!</h2><p>Registration locked. Return when the game starts.</p><a href="/play">Check reveal status</a></section>',p=p)
    target=c.execute('SELECT name,wish FROM people WHERE id=?',(p['recipient'],)).fetchone()
    return page('<section><h2>Hello, {{p.name}}!</h2><style>.santa-stage{text-align:center;position:relative;overflow:hidden;padding:24px 8px}.gift{font-size:100px;line-height:1.4;display:block}.gift.shake{animation:shake .35s infinite alternate}@keyframes shake{from{transform:rotate(-12deg) scale(1.05)}to{transform:rotate(12deg) scale(.95)}}.snowflake{position:absolute;top:-25px;pointer-events:none;animation:fall 3s linear forwards}@keyframes fall{to{transform:translateY(480px) rotate(360deg);opacity:.2}}.recipient{border:1px solid #e6c77d;border-radius:18px;padding:22px;background:#153c30}.recipient.show{animation:pop .8s cubic-bezier(.2,.8,.2,1.3)}@keyframes pop{from{opacity:0;transform:scale(.5)}to{opacity:1;transform:scale(1)}}.recipient h2{font-size:clamp(30px,7vw,54px);color:#f0d08b}.santa-stage button{max-width:360px}</style><div class="santa-stage" id="santaStage"><div id="gift" class="gift">🎁</div><p id="countdown" aria-live="polite">Santa has a surprise for you!</p><button type="button" id="openGift">Reveal my Secret Santa assignment</button><div class="recipient" id="recipient" hidden><p>🎅 HO HO HO! YOU ARE THE SECRET SANTA FOR</p><h2>{{target.name}}</h2><p>Gift wishlist:</p><ol style="text-align:left">{% for wish in (target.wish or \'\').split(\' | \') %}<li>{{wish}}</li>{% endfor %}</ol><p>Choose any one gift.</p><p>Keep your identity a secret!</p></div><button type="button" id="replay" hidden>Replay celebration</button></div><script>(()=>{const stage=document.getElementById("santaStage"),gift=document.getElementById("gift"),count=document.getElementById("countdown"),open=document.getElementById("openGift"),replay=document.getElementById("replay"),recipient=document.getElementById("recipient");let busy=false;function music(){try{const A=window.AudioContext||window.webkitAudioContext;if(!A)return;const a=new A();a.resume().catch(()=>{});const notes=[64,64,64,64,64,64,64,67,60,62,64,65,65,65,65,65,64,64,64,64,62,62,64,62,67];let t=a.currentTime+.08;notes.forEach((n,i)=>{const d=[2,5,10,24].includes(i)?.48:.24;const o=a.createOscillator(),g=a.createGain();o.type="sine";o.frequency.value=440*Math.pow(2,(n-69)/12);g.gain.setValueAtTime(.001,t);g.gain.exponentialRampToValueAtTime(.16,t+.015);g.gain.exponentialRampToValueAtTime(.001,t+d);o.connect(g);g.connect(a.destination);o.start(t);o.stop(t+d+.02);t+=d+.035});setTimeout(()=>a.close().catch(()=>{}),10000)}catch(e){}}function reveal(){if(busy)return;busy=true;open.hidden=true;replay.hidden=true;recipient.hidden=true;recipient.classList.remove("show");gift.hidden=false;gift.classList.add("shake");music();let n=3;count.textContent="Santa is coming in "+n;for(let i=0;i<45;i++){const s=document.createElement("span");s.className="snowflake";s.textContent=i%3===0?"✦":"❄";s.style.left=Math.random()*100+"%";s.style.animationDelay=Math.random()*2+"s";stage.appendChild(s);setTimeout(()=>s.remove(),5500)}const timer=setInterval(()=>{n--;if(n>0){count.textContent="Santa is coming in "+n;return}clearInterval(timer);gift.classList.remove("shake");gift.hidden=true;count.textContent="Merry Christmas!";recipient.hidden=false;recipient.classList.add("show");replay.hidden=false;busy=false},1000)}open.addEventListener("click",reveal);replay.addEventListener("click",reveal)})();</script>'+form('<h2>Gift preparation tracker</h2><p>Current status: {{ ["Planning","Purchased","Wrapped","Ready"][3 if p.ready else p.gift_stage] }}</p><button name="stage" value="1">Gift purchased</button><button name="stage" value="2">Gift wrapped</button><button name="ready" value="yes">My gift is ready</button>')+'{% if p.ready %}<p>Gift readiness confirmed!</p>{% endif %}</section>',p=p,target=target)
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
                n,_,d=name.partition(',')
                if n.strip(): c.execute('INSERT OR IGNORE INTO people(name,designation,token) VALUES(?,?,?)',(n.strip()[:100],d.strip()[:100],secrets.token_urlsafe(32)))
        elif action=='release' and phase()=='registration': c.execute('UPDATE people SET claimed=0 WHERE id=?',(request.form.get('id',type=int),))
        elif action=='delete' and phase() in ('registration','locked'): c.execute('DELETE FROM people WHERE id=?',(request.form.get('id',type=int),))
        elif action=='restart' and phase()=='reveal' and request.form.get('confirm_restart')=='yes':
            c.execute('UPDATE people SET recipient=NULL,ready=0,gift_stage=0')
            c.execute("UPDATE settings SET phase='registration'")
        elif action=='open' and phase()=='locked':
            c.execute("UPDATE settings SET phase='registration'")
        elif action=='lock' and phase()=='registration':
            c.execute("UPDATE settings SET phase='locked'")
        elif action=='update':
            name=request.form.get('name','').strip()
            designation=request.form.get('designation','').strip()
            wishes=[request.form.get('wish'+str(i),'').strip() for i in range(1,4)]
            if not name or len(name)>100 or not designation or len(designation)>100 or any(not w or len(w)>160 or ' | ' in w for w in wishes): abort(400)
            pid=request.form.get('id',type=int)
            if c.execute('SELECT 1 FROM people WHERE lower(name)=lower(?) AND id!=?',(name,pid)).fetchone(): abort(409)
            c.execute('UPDATE people SET name=?,designation=?,wish=? WHERE id=?',(name,designation,' | '.join(wishes),pid))
        elif action=='draw' and phase()=='locked':
            rows=c.execute('SELECT id FROM people').fetchall()
            if len(rows)<2 or c.execute('SELECT COUNT(*) FROM people WHERE wish IS NULL OR claimed=0').fetchone()[0]: abort(400,'At least two employees and all registrations required.')
            ids=[r[0] for r in rows]; random.SystemRandom().shuffle(ids)
            for i,p in enumerate(ids): c.execute('UPDATE people SET recipient=? WHERE id=?',(ids[(i+1)%len(ids)],p))
            c.execute("UPDATE settings SET phase='reveal'")
        elif action=='logout': session.clear()
        c.commit()
        return redirect('/admin')
    rows=c.execute('SELECT * FROM people ORDER BY name').fetchall()
    return page('<section><h2>Admin dashboard</h2><p>Phase: {{phase}}</p><section><h2>Mission overview</h2><p>{{rows|length}} employees · {{rows|selectattr("claimed")|list|length}} joined · {{rows|selectattr("ready")|list|length}} gifts ready</p></section><p>Share this one link with everyone: <a href="{{request.url_root}}">{{request.url_root}}</a></p>'+form('<textarea name="names" placeholder="One per line: Name, Designation"></textarea><button name="action" value="add">Add employees</button>')+form('{% if phase=="registration" %}<button name="action" value="lock">Lock registrations</button>{% elif phase=="locked" %}<button name="action" value="open">Open registrations</button><button name="action" value="draw">Start game & enable reveal</button>{% else %}<p>Game started — assignments locked.</p><label><input type="checkbox" name="confirm_restart" value="yes" required style="width:auto"> Confirm reset of all assignments and gift readiness. Employee details will be kept.</label><button name="action" value="restart">Restart game &amp; reopen registrations</button>{% endif %}')+'<p>Only draw once everyone has registered.</p>{% for p in rows %}<section><b>{{p.name}}</b>{% if p.designation %} · {{p.designation}}{% endif %}<br>{{ "Joined" if p.claimed else "Not joined" }} · {{ "Registered" if p.wish else "Pending" }} · {{ "Gift ready" if p.ready else "Not ready" }}'+'<form method="post" style="display:flex;gap:8px"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="id" value="{{p.id}}"><button name="action" value="release">Reset join</button>{% if phase in ("registration","locked") %}<button name="action" value="delete">Remove employee</button>{% endif %}</form><details><summary>Update employee</summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="id" value="{{p.id}}"><label>Full name</label><input name="name" value="{{p.name}}" required maxlength="100"><label>Designation</label><input name="designation" value="{{p.designation}}" required maxlength="100">{% set wishes=(p.wish or "").split(" | ") %}{% for i in range(3) %}<label>Wish {{i+1}}</label><textarea name="wish{{i+1}}" required maxlength="160">{{wishes[i] if i < wishes|length else ""}}</textarea>{% endfor %}<button name="action" value="update">Save employee changes</button></form></details></section>{% endfor %}'+form('<button name="action" value="logout">Sign out</button>')+'</section>',rows=rows,phase=phase())
@app.after_request
def headers(response):
    response.headers['Cache-Control']='no-store'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Content-Type-Options']='nosniff'
    return response
