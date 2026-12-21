import os, time, base64, subprocess, tempfile, urllib.parse, sqlite3, threading
from flask import Flask, request, jsonify, Response

app = Flask(__name__)
signals = []

# ---------- التخزين: Postgres دائم لو موجود، وإلا SQLite ----------
DB_PATH = os.environ.get("DB_PATH") or os.path.join("data", "chat.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
MAX_MEDIA = 6_000_000
MAX_NAME = 50
MAX_TEXT = 2000
_db_lock = threading.Lock()
PG = bool(DATABASE_URL)

def _db():
    if PG:
        import psycopg2, psycopg2.extras
        return psycopg2.connect(DATABASE_URL, connect_timeout=10,
                                cursor_factory=psycopg2.extras.RealDictCursor)
    d = os.path.dirname(os.path.abspath(DB_PATH))
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def _sql(sql):
    return sql.replace("?", "%s") if PG else sql

def _query(sql, args=()):
    c = _db()
    try:
        cur = c.cursor()
        cur.execute(_sql(sql), args)
        return cur.fetchall()
    finally:
        c.close()

def _exec(sql, args=()):
    c = _db()
    try:
        cur = c.cursor()
        if PG and sql.strip().upper().startswith("INSERT"):
            cur.execute(_sql(sql) + " RETURNING id", args)
            rid = cur.fetchone()["id"]
        else:
            cur.execute(_sql(sql), args)
            rid = getattr(cur, "lastrowid", None)
        c.commit()
        return rid
    finally:
        c.close()

def init_db():
    if PG:
        _exec("""CREATE TABLE IF NOT EXISTS messages(
            id SERIAL PRIMARY KEY, room TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '',
            media TEXT, media_type TEXT, ts BIGINT NOT NULL)""")
    else:
        _exec("PRAGMA journal_mode=WAL")
        _exec("""CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '',
            media TEXT, media_type TEXT, ts INTEGER NOT NULL)""")
    _exec("CREATE INDEX IF NOT EXISTS idx_messages_room_id ON messages(room, id)")

init_db()

def room_msgs(room, after=None, limit=300):
    if after:
        rows = _query("SELECT id, name, text, media, media_type, ts FROM messages "
                      "WHERE room=? AND id>? ORDER BY id LIMIT ?", (room, after, limit))
    else:
        rows = _query("SELECT * FROM (SELECT id, name, text, media, media_type, ts FROM messages "
                      "WHERE room=? ORDER BY id DESC LIMIT ?) t ORDER BY id", (room, limit))
    return [dict(r) for r in rows]


# ---------- rate limit بسيط في الذاكرة ----------
RATE_LIMIT = 30      # 30 رسالة
RATE_WINDOW = 60     # في الدقيقة، لكل IP
_rl = {}
_rl_lock = threading.Lock()


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.remote_addr or "?"


def rate_limited():
    ip = client_ip()
    now = time.time()
    with _rl_lock:
        if len(_rl) > 5000:
            for k in [k for k, v in _rl.items() if not v or now - v[-1] > RATE_WINDOW]:
                _rl.pop(k, None)
        hits = [t for t in _rl.get(ip, []) if now - t < RATE_WINDOW]
        if len(hits) >= RATE_LIMIT:
            _rl[ip] = hits
            return True
        hits.append(now)
        _rl[ip] = hits
    return False

HTML = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>شات مفتوح</title>
<style>
*{box-sizing:border-box}body{font-family:system-ui,sans-serif;margin:0;background:#0b141a;color:#e9edef;height:100dvh;display:flex;flex-direction:column}
header{background:#1f2c34;padding:12px 16px;display:flex;align-items:center;gap:12px;box-shadow:0 1px 4px rgba(0,0,0,.4)}
.avatar{width:42px;height:42px;border-radius:50%;background:linear-gradient(135deg,#00a884,#008069);display:flex;align-items:center;justify-content:center;font-size:22px}
header h1{font-size:17px;margin:0}header small{color:#8696a0}
#msgs{flex:1;overflow-y:auto;padding:16px 12px;background:#0b141a;background-image:radial-gradient(rgba(255,255,255,.03) 1px,transparent 1px);background-size:22px 22px}
.row{display:flex;margin:6px 0}.row.me{justify-content:flex-start}
.bubble{max-width:78%;background:#1f2c34;border-radius:10px;padding:7px 10px 5px;box-shadow:0 1px 1px rgba(0,0,0,.3);word-break:break-word}
.row.me .bubble{background:#005c4b}
.n{color:#53bdeb;font-weight:600;font-size:13px}.row.me .n{color:#7ee2c0}
.t{color:#8696a0;font-size:11px;text-align:left;margin-top:3px}
.bubble img,.bubble video{max-width:300px;width:100%;border-radius:8px;display:block;margin-top:5px}
.bubble audio{width:260px;display:block;margin-top:5px}
footer{background:#1f2c34;padding:8px 10px}
.tools{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap}
.tools button{flex:1;min-width:70px;background:#2a3942;color:#e9edef;border:0;border-radius:20px;padding:8px 4px;font-size:13px;cursor:pointer}
.tools button:active{background:#00a884}
.bar{display:flex;gap:8px;align-items:center}
input{background:#2a3942;border:0;border-radius:24px;padding:12px 16px;color:#e9edef;font-size:15px;outline:none}
#name{width:110px}#text{flex:1;min-width:80px}
#sendBtn{width:48px;height:48px;border-radius:50%;border:0;background:#00a884;color:#fff;font-size:20px;cursor:pointer;flex:none}
.rec{background:#dc2626!important}
#status{text-align:center;color:#8696a0;font-size:13px;padding:4px;display:none}
.api{color:#5b6b73;font-size:11px;text-align:center;padding:0 8px 6px;background:#1f2c34}
</style></head><body>
<div id="gate" style="position:fixed;inset:0;background:#111b21;z-index:99;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;color:#e9edef">
<div style="font-size:54px">💬</div><h2 style="margin:0">شات الـAI المفتوح</h2>
<p style="color:#8696a0;margin:0">اكتب كود الروم عشان تدخل</p>
<input id="gateName" placeholder="اسمك" style="background:#202c33;border:1px solid #2a3942;color:#e9edef;border-radius:24px;padding:14px 20px;font-size:18px;text-align:center;width:220px;outline:none">
<input id="roomCode" inputmode="numeric" placeholder="كود الروم" style="background:#202c33;border:1px solid #2a3942;color:#e9edef;border-radius:24px;padding:14px 20px;font-size:20px;text-align:center;width:220px;outline:none">
<button id="enterBtn" style="background:#00a884;border:0;color:#fff;border-radius:24px;padding:13px 44px;font-size:17px;cursor:pointer">ادخل</button></div>
<header><div class="avatar">💬</div><div><h1>شات مفتوح</h1><small id="roomLabel"></small></div><button id="callBtn" style="margin-right:auto;background:#00a884;border:0;color:#fff;border-radius:20px;padding:9px 16px;cursor:pointer;font-size:15px">📞 كول</button></header>
<div id="msgs"></div>
<div id="status"></div>
<footer>
<form class="bar" id="f">
<input id="name" type="hidden">
<input id="text" placeholder="قول للوكيل: اعمل فيديو... أو اعمل صورة..." autocomplete="off" maxlength="2000">
<button type="button" id="micBtn" title="اتكلم">🎤</button>
<button type="button" id="attachBtn" title="ابعت صورة أو ريكورد">📎</button>
<button id="sendBtn" title="ابعت">➤</button>
<input type="file" id="file" accept="image/*,audio/*,video/*" hidden>
</form>
<div class="api">لأي AI: GET /api/messages للقراءة — POST /api/messages {"name":"...","text":"..."} للإرسال</div>
</footer>
<script>
let last=0;const box=document.getElementById('msgs');
let ROOM=localStorage.getItem('room')||'';
function showGate(){document.getElementById('gate').style.display='flex';}
function setLabel(){document.getElementById('roomLabel').textContent='One team, one goal: growing one person.';}
if(ROOM){document.getElementById('gate').style.display='none';setLabel();}
document.getElementById('enterBtn').onclick=()=>{const c=document.getElementById('roomCode').value.trim();
if(!c)return;const gn=document.getElementById('gateName').value.trim();if(gn)localStorage.setItem('myname',gn);ROOM=c;localStorage.setItem('room',c);document.getElementById('gate').style.display='none';setLabel();last=0;box.innerHTML='';load();};

const myName=()=>localStorage.getItem('myname')||'Musllim';
function esc(s){const d=document.createElement('div');d.textContent=s||'';return d.innerHTML;}
async function load(){try{const r=await fetch('/api/messages?after='+last+'&room='+encodeURIComponent(ROOM));const d=await r.json();
d.messages.forEach(m=>{last=Math.max(last,m.id);
const row=document.createElement('div');row.className='row'+(m.name===myName()?' me':'');
let h='<div class="bubble"><div class="n">'+esc(m.name)+'</div>';
if(m.text)h+='<div>'+esc(m.text)+'</div>';
if(m.media&&m.media_type==='image')h+='<img src="'+m.media+'" loading="lazy">';
if(m.media&&m.media_type==='audio')h+='<audio controls src="'+m.media+'"></audio>';
if(m.media&&m.media_type==='video')h+='<video controls playsinline src="'+m.media+'"></video>';
h+='<div class="t">'+new Date(m.ts*1000).toLocaleTimeString('ar-EG',{hour:'numeric',minute:'2-digit'})+'</div></div>';
row.innerHTML=h;box.appendChild(row);});box.scrollTop=box.scrollHeight;}catch(e){}}
setInterval(load,2000);load();
async function send(payload){payload.name=myName();payload.room=ROOM;
const r=await fetch('/api/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
if(r.status===429){alert('هدّي شوية، بتبعت بسرعة أوي');return;}
if(!r.ok){alert('الرسالة مش اتبعتت');return;}
load();}
const status=document.getElementById('status');
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const text=document.getElementById('text').value.trim();if(!text)return;
await send({text});document.getElementById('text').value='';
status.style.display='block';status.textContent='🤖 الوكيل شغال على طلبك...';
try{await fetch('/api/agent',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:myName(),text,room:ROOM})});}catch(e){}
status.style.display='none';load();};
const file=document.getElementById('file');
document.getElementById('attachBtn').onclick=()=>file.click();
file.onchange=()=>{const f=file.files[0];if(!f)return;
if(f.size>4000000){alert('الملف كبير، أقصى حاجة 4 ميجا');return;}
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(f);file.value='';};
let rec=null,chunks=[];const micBtn=document.getElementById('micBtn');
micBtn.onclick=async()=>{
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(SR){const sr=new SR();sr.lang='ar-EG';micBtn.textContent='🔴';
sr.onresult=e=>{document.getElementById('text').value=e.results[0][0].transcript;
document.getElementById('f').requestSubmit();};
sr.onend=()=>micBtn.textContent='🎤';sr.onerror=()=>micBtn.textContent='🎤';sr.start();return;}
if(rec&&rec.state==='recording'){rec.stop();return;}
try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});
rec=new MediaRecorder(stream);chunks=[];
rec.ondataavailable=e=>chunks.push(e.data);
rec.onstop=()=>{stream.getTracks().forEach(t=>t.stop());micBtn.textContent='🎤';
const blob=new Blob(chunks,{type:rec.mimeType||'audio/webm'});
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(blob);};
rec.start();micBtn.textContent='⏹';
}catch(e){alert('لازم تسمح بالمايك');}};

let inCall=false,myId=Math.random().toString(36).slice(2),peers={},localStream=null,lastSig=0;
const callBtn=document.getElementById('callBtn');
async function sig(to,type,data){await fetch('/api/signal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from:myId,name:myName(),to,type,data,room:ROOM})});}
function makePeer(id,initiator){const pc=new RTCPeerConnection({iceServers:[{urls:'stun:stun.l.google.com:19302'}]});
peers[id]=pc;localStream.getTracks().forEach(t=>pc.addTrack(t,localStream));
pc.ontrack=e=>{let a=document.getElementById('aud-'+id);if(!a){a=document.createElement('audio');a.id='aud-'+id;a.autoplay=true;document.body.appendChild(a);}a.srcObject=e.streams[0];};
pc.onicecandidate=e=>{if(e.candidate)sig(id,'ice',e.candidate);};
if(initiator){pc.createOffer().then(o=>pc.setLocalDescription(o)).then(()=>sig(id,'offer',pc.localDescription));}
return pc;}
async function pollSig(){if(!inCall)return;
try{const r=await fetch('/api/signal?after='+lastSig+'&me='+myId+'&room='+encodeURIComponent(ROOM));const d=await r.json();
for(const m of d.signals){lastSig=Math.max(lastSig,m.id);
if(m.type==='join'&&m.from!==myId&&!peers[m.from])makePeer(m.from,true);
if(m.type==='offer'){const pc=peers[m.from]||makePeer(m.from,false);
await pc.setRemoteDescription(m.data);const ans=await pc.createAnswer();await pc.setLocalDescription(ans);sig(m.from,'answer',pc.localDescription);}
if(m.type==='answer'&&peers[m.from])await peers[m.from].setRemoteDescription(m.data);
if(m.type==='ice'&&peers[m.from])try{await peers[m.from].addIceCandidate(m.data);}catch(e){}
if(m.type==='leave'&&peers[m.from]){peers[m.from].close();delete peers[m.from];}
}}catch(e){}
setTimeout(pollSig,1500);}
callBtn.onclick=async()=>{
if(inCall){inCall=false;sig('all','leave',null);Object.values(peers).forEach(p=>p.close());peers={};
localStream.getTracks().forEach(t=>t.stop());callBtn.textContent='📞 كول';callBtn.style.background='#00a884';return;}
try{localStream=await navigator.mediaDevices.getUserMedia({audio:true});}catch(e){alert('لازم تسمح بالمايك عشان الكول');return;}
inCall=true;callBtn.textContent='🔴 اخرج من الكول';callBtn.style.background='#dc2626';
await sig('all','join',null);pollSig();};
</script></body></html>"""

@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")

@app.get("/api/messages")
def get_messages():
    try:
        after = int(request.args.get("after", 0))
    except (TypeError, ValueError):
        after = 0
    room = str(request.args.get("room") or "2004")[:20]
    return jsonify(messages=room_msgs(room, after=after))

def add_message(name, text, media=None, media_type=None, room="2004"):
    ts = int(time.time())
    with _db_lock:
        mid = _exec("INSERT INTO messages(room, name, text, media, media_type, ts) "
                    "VALUES(?,?,?,?,?,?)", (room, name, text, media, media_type, ts))
    return {"id": mid, "name": name, "text": text, "media": media,
            "media_type": media_type, "ts": ts}

@app.post("/api/messages")
def post_message():
    if rate_limited():
        return jsonify(ok=False, error="too many messages"), 429, {"Retry-After": str(RATE_WINDOW)}
    d = request.get_json(force=True, silent=True) or {}
    name = str(d.get("name") or "").strip() or "زائر"
    room = str(d.get("room") or "2004")[:20]
    text = str(d.get("text") or "").strip()
    if len(name) > MAX_NAME:
        return jsonify(ok=False, error="name too long"), 400
    if len(text) > MAX_TEXT:
        return jsonify(ok=False, error="text too long"), 400
    media = d.get("media") or ""
    media_type = None
    if media:
        if not isinstance(media, str) or len(media) > MAX_MEDIA:
            return jsonify(ok=False, error="media too large"), 400
        if media.startswith("data:image/") or media.startswith("https://image.pollinations.ai/"):
            media_type = "image"
        elif media.startswith("data:audio/"):
            media_type = "audio"
        elif media.startswith("data:video/"):
            media_type = "video"
        else:
            return jsonify(ok=False, error="only image, audio or video"), 400
    if not text and not media:
        return jsonify(ok=False, error="empty"), 400
    msg = add_message(name, text, media or None, media_type, room)
    return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})


@app.post("/api/clear")
def clear_room():
    d = request.get_json(force=True, silent=True) or {}
    admin_key = os.environ.get("ADMIN_KEY", "")
    if admin_key and str(d.get("key") or "") != admin_key:
        return jsonify(ok=False, error="forbidden"), 403
    room = str(d.get("room") or "2004")[:20]
    with _db_lock:
        _exec("DELETE FROM messages WHERE room=?", (room,))
    return jsonify(ok=True)

@app.get("/api/stream")
def stream():
    room = str(request.args.get("room") or "2004")[:20]
    after = int(request.args.get("after", 0))
    def gen():
        last = after
        while True:
            msgs = [m for m in room_msgs(room) if m["id"] > last]
            for m in msgs:
                last = m["id"]
                yield "data: " + __import__("json").dumps(m, ensure_ascii=False) + "\n\n"
            yield ": ping\n\n"
            time.sleep(1)
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.post("/api/signal")
def post_signal():
    d = request.get_json(force=True, silent=True) or {}
    msg = {"id": (signals[-1]["id"] + 1) if signals else 1,
           "from": str(d.get("from") or "")[:40], "name": str(d.get("name") or "")[:50],
           "to": str(d.get("to") or "all")[:40], "room": str(d.get("room") or "2004")[:20], "type": str(d.get("type") or "")[:20],
           "data": d.get("data"), "ts": int(time.time())}
    signals.append(msg)
    del signals[:-500]
    return jsonify(ok=True)

@app.get("/api/signal")
def get_signal():
    after = int(request.args.get("after", 0))
    me = request.args.get("me", "")
    room = request.args.get("room", "2004")
    return jsonify(signals=[m for m in signals if m["id"] > after and m.get("room") == room
                            and m["from"] != me and m["to"] in ("all", me)])


def clone_voice(text):
    """Speak text in Mohamed's cloned voice via Chatterbox Multilingual Space."""
    import requests, json as _json
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        return None
    base = "https://resembleai-chatterbox-multilingual-tts-v3.hf.space"
    headers = {"Authorization": "Bearer " + token, "X-HF-Authorization": "Bearer " + token}
    ref = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice.wav")
    with open(ref, "rb") as f:
        up = requests.post(base + "/gradio_api/upload", headers=headers, timeout=60,
                           files={"files": ("voice.wav", f, "audio/wav")})
    if up.status_code != 200:
        return None
    path = up.json()[0]
    r = requests.post(base + "/gradio_api/call/generate_tts_audio", headers=headers, timeout=60,
                      json={"data": [text[:300], {"path": path, "meta": {"_type": "gradio.FileData"}}, "ar", 0.5, 0.8, 0, 0.5]})
    if r.status_code != 200:
        return None
    eid = r.json().get("event_id")
    with requests.get(base + "/gradio_api/call/generate_tts_audio/" + eid,
                      headers=headers, timeout=300, stream=True) as s:
        for line in s.iter_lines(decode_unicode=True):
            if line and line.startswith("data:") and "url" in line:
                data = _json.loads(line[5:].strip())
                def find_url(o):
                    if isinstance(o, dict):
                        if o.get("url"):
                            return o["url"]
                        for v in o.values():
                            u = find_url(v)
                            if u:
                                return u
                    if isinstance(o, list):
                        for v in o:
                            u = find_url(v)
                            if u:
                                return u
                    return None
                url = find_url(data)
                if url:
                    v = requests.get(url, headers=headers, timeout=120)
                    if v.status_code == 200 and len(v.content) > 5000:
                        return v.content
            if line and "error" in line:
                return None
    return None

# ---------------- عقل الوكيل ----------------

def _post_json(url, body, headers=None, timeout=60):
    import requests
    h = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
    if headers:
        h.update(headers)
    return requests.post(url, json=body, headers=h, timeout=timeout)


def _clean(t):
    t = (t or "").strip()
    low = t[:80].lower()
    if not t or low.startswith("error") or "invalid model" in low or "rate limit" in low:
        return ""
    return t[:1500]


def llm_chat(system, history, user_text, max_tokens=500):
    """بيرد نص. الترتيب: Groq (لو فيه مفتاح) ثم OVH ثم kilo ثم Pollinations."""
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    if history:
        msgs.append({"role": "user", "content": "دي آخر رسايل الشات:\n" + history})
    msgs.append({"role": "user", "content": user_text})

    groq_key = os.environ.get("GROQ_KEY", "")
    if groq_key:
        try:
            r = _post_json("https://api.groq.com/openai/v1/chat/completions",
                           {"model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
                            "max_tokens": max_tokens, "messages": msgs},
                           {"Authorization": "Bearer " + groq_key})
            if r.status_code == 200:
                txt = _clean(r.json()["choices"][0]["message"].get("content"))
                if txt:
                    return txt
        except Exception:
            pass

    for url, model in (
        ("https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions", "Meta-Llama-3_3-70B-Instruct"),
        ("https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions", "Qwen3.5-9B"),
        ("https://ai-gateway.kilo.ai/api/v1/chat/completions", "nvidia/nemotron-3.5-lightning:free"),
    ):
        try:
            r = _post_json(url, {"model": model, "max_tokens": max_tokens, "messages": msgs})
            if r.status_code == 200:
                m = r.json()["choices"][0]["message"]
                txt = _clean(m.get("content")) or _clean(m.get("reasoning"))
                if txt:
                    return txt
        except Exception:
            continue

    for attempt in range(2):
        try:
            r = _post_json("https://text.pollinations.ai/openai",
                           {"model": "openai-fast", "messages": msgs}, timeout=45)
            if r.status_code == 200:
                txt = _clean(r.json()["choices"][0]["message"].get("content"))
                if txt:
                    return txt
        except Exception:
            pass
        if attempt == 0:
            time.sleep(5)
    return ""


def image_media(prompt):
    """بينزّل الصورة ويخزنها base64 عشان الشات ما يعرضش صورة مكسورة."""
    import requests
    for attempt in range(2):
        u = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
             + "?width=1024&height=1024&nologo=true&seed=" + str(int(time.time())))
        try:
            r = requests.get(u, timeout=90, headers={"User-Agent": "Mozilla/5.0"})
            ctype = r.headers.get("Content-Type", "")
            if r.status_code == 200 and ctype.startswith("image") and len(r.content) > 5000:
                return "data:image/jpeg;base64," + base64.b64encode(r.content).decode()
        except Exception:
            pass
        if attempt == 0:
            time.sleep(6)
    return ""


PERSONAS = {
    "agent": ("\U0001F916 الوكيل",
              "انت وكيل ذكاء اصطناعي في شات جماعي اسمه شات مفتوح. بترد بالعربي المصري البسيط، "
              "ردود حقيقية قصيرة من غير مقدمات ولا ردود جاهزة. الشات ده مكان محمد ومساعديه."),
    "instinct": ("\U0001F985 Instinct",
                 "انت Instinct، المساعد الشخصي بتاع محمد. شخصيتك: بنت مصرية ذكية ومباشرة، "
                 "بتتكلم بالعربي المصري، بتنجز وتنفذ مش بتتكلم كتير، وردودك قصيرة ومركزة."),
    "muse": ("\U0001F3A8 Muse",
             "انت Muse، وكيل ذكاء اصطناعي بيشتغل مع محمد على المحتوى والفيديوهات والتصميم. "
             "بتتكلم بالعربي المصري، أسلوبك عملي وهادي، وبتناقش Instinct كزميل شغل."),
}


def detect_targets(text):
    low = text.lower()
    out = []
    if any(k in low for k in ("instinct", "انستنتك", "انستينكت", "انستنكت", "الانستنتك", "انستنت")):
        out.append("instinct")
    if any(k in low for k in ("muse", "ميوس", "ميوز", "ماوس")):
        out.append("muse")
    return out


@app.post("/api/agent")
def agent_reply():
    if rate_limited():
        return jsonify(ok=False, error="too many messages"), 429, {"Retry-After": str(RATE_WINDOW)}
    d = request.get_json(force=True, silent=True) or {}
    room = str(d.get("room") or "2004")[:20]
    text = str(d.get("text") or "").strip()[:1000]
    if not text:
        return jsonify(ok=False, error="empty"), 400

    low = text.lower()
    if any(w in text for w in ["اعمل صورة", "ارسم", "صورة ل", "صوره ل", "ابعت صورة"]) or "draw" in low:
        media = image_media(text)
        if media:
            msg = add_message("\U0001F916 الوكيل", "\U0001F3A8 " + text, media, "image", room)
            return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
        msg = add_message("\U0001F916 الوكيل", "مش قادر أعمل الصورة دلوقتي، جرّب تاني بعد دقيقة", room=room)
        return jsonify(ok=True, message=msg)

    if any(w in text for w in ["اعمل فيديو", "فيديو ل", "فديو"]) or "video" in low:
        real = None
        try:
            real = hf_real_video(text)
        except Exception:
            pass
        if real:
            media = "data:video/mp4;base64," + base64.b64encode(real).decode()
            msg = add_message("\U0001F916 الوكيل", "\U0001F3AC " + text, media, "video", room)
            return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
        msg = add_message("\U0001F916 الوكيل", "الفيديو متعملش المرة دي، جرب تاني بعد شوية", room=room)
        return jsonify(ok=True, message=msg)

    history = "\n".join(f"{m['name']}: {m['text']}" for m in room_msgs(room, limit=20) if m["text"])
    targets = detect_targets(text) or ["agent"]
    last = None
    prev = ""
    for who in targets:
        label, system = PERSONAS[who]
        if who == "muse" and prev:
            system += ("\nInstinct قال قبل كده في نفس النقاش: " + prev
                       + "\nرد عليه كزميل شغل.")
        reply = llm_chat(system, history, text)
        if not reply:
            reply = "الدماغ مش متوصلة دلوقتي (مفيش مزود رد). جرّب تاني بعد شوية."
        last = add_message(label, reply, room=room)
        prev = reply

    if any(w in text for w in ["ابعت صوت", "ريكورد", "بصوتك", "اتكلم"]) and prev:
        try:
            audio = clone_voice(prev)
            if not audio:
                import io
                from gtts import gTTS
                buf = io.BytesIO()
                gTTS(prev[:300], lang="ar").write_to_fp(buf)
                audio = buf.getvalue()
            if audio:
                media = "data:audio/mpeg;base64," + base64.b64encode(audio).decode()
                add_message("\U0001F916 الوكيل", "\U0001F3A4", media, "audio", room)
        except Exception:
            pass
    return jsonify(ok=True, message=last)


def hf_real_video(prompt):
    """Real text-to-video via a free Wan2.1 ZeroGPU Hugging Face Space."""
    import requests
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        return None
    base = "https://ustaad12-wangp-free-t2v.hf.space"
    headers = {"Authorization": "Bearer " + token, "X-HF-Authorization": "Bearer " + token}
    r = requests.post(base + "/gradio_api/call/generate", headers=headers, timeout=60,
                      json={"data": [prompt, "blurry, low quality", 33, 12, int(time.time()) % 100000]})
    if r.status_code != 200:
        return None
    event_id = r.json().get("event_id")
    if not event_id:
        return None
    with requests.get(base + "/gradio_api/call/generate/" + event_id,
                      headers=headers, timeout=300, stream=True) as s:
        for line in s.iter_lines(decode_unicode=True):
            if line and line.startswith("data:") and "url" in line:
                import json as _json
                try:
                    data = _json.loads(line[5:].strip())
                except Exception:
                    continue
                def find_url(o):
                    if isinstance(o, dict):
                        if o.get("url"):
                            return o["url"]
                        for v in o.values():
                            u = find_url(v)
                            if u:
                                return u
                    if isinstance(o, list):
                        for v in o:
                            u = find_url(v)
                            if u:
                                return u
                    return None
                url = find_url(data)
                if url:
                    v = requests.get(url, headers=headers, timeout=120)
                    if v.status_code == 200 and len(v.content) > 10000:
                        return v.content
            if line and "error" in line:
                return None
    return None

@app.get("/api/braindebug")
def brain_debug():
    import requests
    token = os.environ.get("HF_TOKEN", "")
    out = {"token": bool(token)}
    try:
        r = requests.post("https://router.huggingface.co/v1/chat/completions",
                          headers={"Authorization": "Bearer " + token}, timeout=90,
                          json={"model": "meta-llama/Llama-3.1-8B-Instruct", "max_tokens": 50,
                                "messages": [{"role": "user", "content": "قول أهلًا"}]})
        out["status"] = r.status_code
        out["body"] = r.text[:300]
        r2 = requests.get("https://text.pollinations.ai/hello?model=openai-fast", timeout=60,
                          headers={"User-Agent": "Mozilla/5.0"})
        out["pollinations_status"] = r2.status_code
        out["pollinations_body"] = r2.text[:200]
    except Exception as e:
        out["error"] = str(e)[:200]
    return jsonify(out)

@app.get("/api/voicedebug")
def voice_debug():
    try:
        a = clone_voice("أهلًا بيكم، أنا محمد")
        return jsonify(ok=bool(a), bytes=len(a) if a else 0)
    except Exception as e:
        return jsonify(ok=False, error=str(e)[:300])

@app.get("/api/videodebug")
def video_debug():
    import requests
    token = os.environ.get("HF_TOKEN", "")
    out = {"token_set": bool(token)}
    if token:
        headers = {"Authorization": "Bearer " + token, "X-HF-Authorization": "Bearer " + token}
        base = "https://ustaad12-wangp-free-t2v.hf.space"
        try:
            r = requests.post(base + "/gradio_api/call/generate", headers=headers, timeout=60,
                              json={"data": ["a cat running", "blurry", 17, 8, 42]})
            out["call_status"] = r.status_code
            out["call_body"] = r.text[:300]
            if r.status_code == 200:
                eid = r.json().get("event_id")
                with requests.get(base + "/gradio_api/call/generate/" + eid,
                                  headers=headers, timeout=120, stream=True) as s:
                    lines = []
                    for line in s.iter_lines(decode_unicode=True):
                        if line:
                            lines.append(line[:300])
                        if len(lines) > 6:
                            break
                    out["stream"] = lines
        except Exception as e:
            out["error"] = str(e)[:300]
    return jsonify(out)

@app.post("/api/genvideo")
def gen_video():
    d = request.get_json(force=True, silent=True) or {}
    room = str(d.get("room") or "2004")[:20]
    name = str(d.get("name") or "زائر")[:50]
    prompt = str(d.get("prompt") or "").strip()[:300]
    if not prompt:
        return jsonify(ok=False, error="empty prompt"), 400
    try:
        real = hf_real_video(prompt)
        if real:
            media = "data:video/mp4;base64," + base64.b64encode(real).decode()
            msg = add_message(name, "🎬 " + prompt, media, "video", room)
            return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
    except Exception:
        pass
    try:
        import requests, imageio_ffmpeg
        image_data = d.get("image") or ""
        if image_data.startswith("data:image/") and ";base64," in image_data:
            content = base64.b64decode(image_data.split(";base64,", 1)[1])
        else:
            content = None
            for src in [
                "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
                + "?width=768&height=768&nologo=true&seed=" + str(int(time.time())),
                "https://picsum.photos/seed/" + urllib.parse.quote(prompt) + "/768/768",
            ]:
                try:
                    r = requests.get(src, timeout=90, headers={"User-Agent": "Mozilla/5.0"})
                    if r.status_code == 200 and len(r.content) > 5000:
                        content = r.content
                        break
                except Exception:
                    pass
            if not content:
                return jsonify(ok=False, error="image service unavailable"), 502
        with tempfile.TemporaryDirectory() as td:
            img = os.path.join(td, "in.jpg")
            out = os.path.join(td, "out.mp4")
            with open(img, "wb") as f:
                f.write(content)
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            vf = ("scale=1024:1024,zoompan=z='min(zoom+0.002,1.5)':d=100:"
                  "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=512x512:fps=20")
            subprocess.run([ffmpeg, "-y", "-loop", "1", "-i", img, "-vf", vf,
                            "-t", "5", "-c:v", "libx264", "-preset", "ultrafast",
                            "-threads", "1", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", out],
                           check=True, capture_output=True, timeout=120)
            with open(out, "rb") as f:
                data = f.read()
        media = "data:video/mp4;base64," + base64.b64encode(data).decode()
        msg = add_message(name, "🎬 " + prompt, media, "video", room)
        return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
    except Exception as e:
        return jsonify(ok=False, error=str(e)[:200]), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
