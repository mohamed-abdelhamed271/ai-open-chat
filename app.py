import os, time, base64, subprocess, tempfile, urllib.parse
from flask import Flask, request, jsonify, Response

app = Flask(__name__)
messages = []
MAX = 500
MAX_MEDIA = 6_000_000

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
<header><div class="avatar">💬</div><div><h1>شات مفتوح</h1><small>جماعي — من غير أكاونت ولا باسورد</small></div></header>
<div id="msgs"></div>
<div id="status"></div>
<footer>
<div class="tools">
<button id="imgBtn">📷 صورة</button>
<button id="recBtn">🎤 ريكورد</button>
<button id="genImg">🎨 اعمل صورة</button>
<button id="genVid">🎬 اعمل فيديو</button>
<button id="agentBtn">🤖 الوكيل: شغال</button>
</div>
<form class="bar" id="f">
<input id="name" placeholder="اسمك">
<input id="text" placeholder="اكتب رسالة..." autocomplete="off">
<button id="sendBtn" title="ابعت">➤</button>
<input type="file" id="file" accept="image/*,audio/*,video/*" hidden>
</form>
<div class="api">لأي AI: GET /api/messages للقراءة — POST /api/messages {"name":"...","text":"..."} للإرسال</div>
</footer>
<script>
let last=0;const box=document.getElementById('msgs');
const myName=()=>document.getElementById('name').value||'زائر';
function esc(s){const d=document.createElement('div');d.textContent=s||'';return d.innerHTML;}
async function load(){try{const r=await fetch('/api/messages?after='+last);const d=await r.json();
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
async function send(payload){payload.name=myName();
await fetch('/api/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});load();}
let agentOn=true;const agentBtn=document.getElementById('agentBtn');
agentBtn.onclick=()=>{agentOn=!agentOn;agentBtn.textContent=agentOn?'🤖 الوكيل: شغال':'🤖 الوكيل: واقف';};
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const text=document.getElementById('text').value.trim();if(!text)return;
await send({text});document.getElementById('text').value='';
if(agentOn){status.style.display='block';status.textContent='🤖 الوكيل بيكتب...';
try{await fetch('/api/agent',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:myName(),text})});}catch(e){}
status.style.display='none';load();}};
const file=document.getElementById('file');
document.getElementById('imgBtn').onclick=()=>file.click();
file.onchange=()=>{const f=file.files[0];if(!f)return;
if(f.size>4000000){alert('الملف كبير، أقصى حاجة 4 ميجا');return;}
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(f);file.value='';};
let rec=null,chunks=[];const recBtn=document.getElementById('recBtn');
recBtn.onclick=async()=>{
if(rec&&rec.state==='recording'){rec.stop();return;}
try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});
rec=new MediaRecorder(stream);chunks=[];
rec.ondataavailable=e=>chunks.push(e.data);
rec.onstop=()=>{stream.getTracks().forEach(t=>t.stop());recBtn.textContent='🎤 ريكورد';recBtn.classList.remove('rec');
const blob=new Blob(chunks,{type:rec.mimeType||'audio/webm'});
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(blob);};
rec.start();recBtn.textContent='⏹ وقف وابعت';recBtn.classList.add('rec');
}catch(e){alert('لازم تسمح بالمايك عشان تسجل');}};
function promptText(){const t=document.getElementById('text').value.trim();
if(!t){alert('اكتب وصف الصورة أو الفيديو الأول في خانة الرسالة');return null;}return t;}
const status=document.getElementById('status');
document.getElementById('genImg').onclick=async()=>{const t=promptText();if(!t)return;
status.style.display='block';status.textContent='🎨 جاري عمل الصورة...';
const url='https://image.pollinations.ai/prompt/'+encodeURIComponent(t)+'?width=1024&height=1024&nologo=true&seed='+Date.now();
await send({text:'🎨 '+t,media:url});document.getElementById('text').value='';status.style.display='none';};
document.getElementById('genVid').onclick=async()=>{const t=promptText();if(!t)return;
status.style.display='block';status.textContent='🎬 جاري عمل الفيديو، استنى شوية...';
try{let imgData='';
try{const imgUrl='https://image.pollinations.ai/prompt/'+encodeURIComponent(t)+'?width=768&height=768&nologo=true&seed='+Date.now();
const ir=await fetch(imgUrl);if(ir.ok){const ib=await ir.blob();
imgData=await new Promise(res=>{const rd=new FileReader();rd.onload=()=>res(rd.result);rd.readAsDataURL(ib);});}}catch(e){}
const r=await fetch('/api/genvideo',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name:myName(),prompt:t,image:imgData})});const d=await r.json();
if(!d.ok)alert('الفيديو متعملش: '+(d.error||'حاول تاني'));
else document.getElementById('text').value='';
}catch(e){alert('الفيديو متعملش، حاول تاني');}
status.style.display='none';load();};
</script></body></html>"""

@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")

@app.get("/api/messages")
def get_messages():
    after = int(request.args.get("after", 0))
    return jsonify(messages=[m for m in messages if m["id"] > after])

def add_message(name, text, media=None, media_type=None):
    msg = {"id": (messages[-1]["id"] + 1) if messages else 1, "name": name,
           "text": text, "media": media, "media_type": media_type,
           "ts": int(time.time())}
    messages.append(msg)
    del messages[:-MAX]
    return msg

@app.post("/api/messages")
def post_message():
    d = request.get_json(force=True, silent=True) or {}
    name = str(d.get("name") or "زائر")[:50]
    text = str(d.get("text") or "").strip()[:2000]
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
    msg = add_message(name, text, media or None, media_type)
    return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})

@app.post("/api/agent")
def agent_reply():
    d = request.get_json(force=True, silent=True) or {}
    text = str(d.get("text") or "").strip()[:1000]
    if not text:
        return jsonify(ok=False, error="empty"), 400
    # image / video requests
    low = text.lower()
    if any(w in text for w in ["اعمل صورة", "ارسم", "صورة ل", "صوره ل"]) or "draw" in low:
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(text)
               + "?width=1024&height=1024&nologo=true&seed=" + str(int(time.time())))
        msg = add_message("🤖 الوكيل", "🎨 " + text, url, "image")
        return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
    history = "\n".join(f"{m['name']}: {m['text']}" for m in messages[-12:] if m["text"])
    prompt = ("انت وكيل ذكاء اصطناعي ودود في شات جماعي، بترد بالعربي المصري البسيط وباختصار. "
              "لو طلب صورة أو فيديو قول إنك هتعمله. دي آخر رسايل:\n" + history
              + "\nرد على آخر رسالة بس:")
    try:
        import requests
        r = requests.get("https://text.pollinations.ai/" + urllib.parse.quote(prompt) + "?model=openai",
                         timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        reply = r.text.strip()[:1500] if r.status_code == 200 else ""
    except Exception:
        reply = ""
    if not reply:
        reply = "أهلًا بيك ❤️ أنا الوكيل، اكتبلي اللي عايزه وأنا أساعدك، أو اطلب صورة وهعملها لك."
    msg = add_message("🤖 الوكيل", reply)
    return jsonify(ok=True, message=msg)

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
    name = str(d.get("name") or "زائر")[:50]
    prompt = str(d.get("prompt") or "").strip()[:300]
    if not prompt:
        return jsonify(ok=False, error="empty prompt"), 400
    try:
        real = hf_real_video(prompt)
        if real:
            media = "data:video/mp4;base64," + base64.b64encode(real).decode()
            msg = add_message(name, "🎬 " + prompt, media, "video")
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
        msg = add_message(name, "🎬 " + prompt, media, "video")
        return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})
    except Exception as e:
        return jsonify(ok=False, error=str(e)[:200]), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
