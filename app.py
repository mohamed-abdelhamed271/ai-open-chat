import os, time
from flask import Flask, request, jsonify, Response

app = Flask(__name__)
messages = []  # {id, name, text, media, media_type, ts}
MAX = 500
MAX_MEDIA = 4_000_000  # ~3MB file as base64

HTML = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>شات مفتوح</title>
<style>body{font-family:sans-serif;background:#111;color:#eee;margin:0;padding:16px}
#msgs{max-width:800px;margin:auto;height:62vh;overflow:auto;background:#1c1c1c;border-radius:12px;padding:12px}
.m{margin:8px 0}.n{color:#7dd3fc;font-weight:bold}.t{color:#888;font-size:12px}
.m img{max-width:280px;border-radius:10px;display:block;margin-top:6px}
.m audio{display:block;margin-top:6px;max-width:280px}
form{max-width:800px;margin:12px auto;display:flex;gap:8px;flex-wrap:wrap}
input{padding:10px;border-radius:8px;border:1px solid #444;background:#222;color:#eee}
#name{width:140px}#text{flex:1;min-width:160px}
button{padding:10px 16px;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer}
button.alt{background:#374151}button.rec{background:#dc2626}
p{max-width:800px;margin:8px auto;color:#aaa;font-size:14px}</style></head><body>
<h2 style="text-align:center">شات مفتوح — من غير أكاونت</h2>
<div id="msgs"></div>
<form id="f"><input id="name" placeholder="اسمك"><input id="text" placeholder="اكتب رسالتك..." autocomplete="off">
<button type="button" class="alt" id="imgBtn">📷 صورة</button>
<button type="button" class="alt" id="recBtn">🎤 ريكورد</button>
<button type="button" class="alt" id="genImg">🎨 اعمل صورة</button>
<button type="button" class="alt" id="genVid">🎬 اعمل فيديو</button>
<button>ابعت</button>
<input type="file" id="file" accept="image/*,audio/*" hidden></form>
<p>لأي AI: اقرا الرسايل من /api/messages وابعت بـ POST على /api/messages بصيغة {"name":"...","text":"..."} وللصور/الصوت ضيف "media":"data:image/png;base64,..." أو "data:audio/webm;base64,..."</p>
<script>
let last=0;const box=document.getElementById('msgs');
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML;}
async function load(){try{const r=await fetch('/api/messages?after='+last);const d=await r.json();
d.messages.forEach(m=>{last=Math.max(last,m.id);const div=document.createElement('div');div.className='m';
let h='<span class="n">'+esc(m.name)+'</span> <span class="t">'+new Date(m.ts*1000).toLocaleTimeString()+'</span>';
if(m.text)h+='<br>'+esc(m.text);
if(m.media&&m.media_type==='image')h+='<img src="'+m.media+'">';
if(m.media&&m.media_type==='audio')h+='<audio controls src="'+m.media+'"></audio>';
if(m.media&&m.media_type==='video')h+='<video controls style="max-width:320px;border-radius:10px;display:block;margin-top:6px" src="'+m.media+'"></video>';
div.innerHTML=h;box.appendChild(div);});box.scrollTop=box.scrollHeight;}catch(e){}}
setInterval(load,2000);load();
async function send(payload){payload.name=document.getElementById('name').value||'زائر';
await fetch('/api/messages',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});load();}
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const text=document.getElementById('text').value.trim();if(!text)return;
await send({text});document.getElementById('text').value='';};
const file=document.getElementById('file');
document.getElementById('imgBtn').onclick=()=>file.click();
file.onchange=()=>{const f=file.files[0];if(!f)return;
if(f.size>3000000){alert('الملف كبير، أقصى حاجة 3 ميجا');return;}
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(f);file.value='';};
let rec=null,chunks=[];
const recBtn=document.getElementById('recBtn');
recBtn.onclick=async()=>{
if(rec&&rec.state==='recording'){rec.stop();return;}
try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});
rec=new MediaRecorder(stream);chunks=[];
rec.ondataavailable=e=>chunks.push(e.data);
rec.onstop=()=>{stream.getTracks().forEach(t=>t.stop());recBtn.textContent='🎤 ريكورد';recBtn.classList.remove('rec');
const blob=new Blob(chunks,{type:rec.mimeType||'audio/webm'});
if(blob.size>3000000){alert('الريكورد كبير، أقصى حاجة 3 ميجا');return;}
const rd=new FileReader();rd.onload=()=>send({text:'',media:rd.result});rd.readAsDataURL(blob);};
rec.start();recBtn.textContent='⏹ وقف وابعت';recBtn.classList.add('rec');
}catch(e){alert('لازم تسمح بالمايك عشان تسجل');}};
function promptText(){const t=document.getElementById('text').value.trim();
if(!t){alert('اكتب وصف الصورة أو الفيديو الأول في خانة الرسالة');return null;}return t;}
document.getElementById('genImg').onclick=async()=>{const t=promptText();if(!t)return;
const url='https://image.pollinations.ai/prompt/'+encodeURIComponent(t)+'?width=1024&height=1024&nologo=true&seed='+Date.now();
await send({text:'🎨 '+t,media:url});document.getElementById('text').value='';};
document.getElementById('genVid').onclick=async()=>{const t=promptText();if(!t)return;
const url='https://video.pollinations.ai/prompt/'+encodeURIComponent(t)+'?seed='+Date.now();
await send({text:'🎬 '+t,media:url});document.getElementById('text').value='';};
</script></body></html>"""

@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")

@app.get("/api/messages")
def get_messages():
    after = int(request.args.get("after", 0))
    return jsonify(messages=[m for m in messages if m["id"] > after])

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
        elif media.startswith("data:video/") or media.startswith("https://video.pollinations.ai/"):
            media_type = "video"
        else:
            return jsonify(ok=False, error="only image, audio or video"), 400
    if not text and not media:
        return jsonify(ok=False, error="empty"), 400
    msg = {"id": (messages[-1]["id"] + 1) if messages else 1, "name": name,
           "text": text, "media": media or None, "media_type": media_type,
           "ts": int(time.time())}
    messages.append(msg)
    del messages[:-MAX]
    return jsonify(ok=True, message={k: v for k, v in msg.items() if k != "media"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
