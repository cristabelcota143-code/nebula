from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import sqlite3, hashlib, os, httpx, base64, urllib.parse, random

load_dotenv()

app = FastAPI()

# CORS para que funcione desde cualquier dispositivo/dominio
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# En Railway, la DB se guarda en el directorio de trabajo
DB         = os.path.join(os.getcwd(), "nebula.db")
GROQ_KEY   = os.getenv("GROQ_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

# ── Base de datos ──────────────────────────────────────────────────
def init_db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        name TEXT NOT NULL
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_email TEXT NOT NULL,
        conv_id INTEGER DEFAULT 0,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        msg_type TEXT DEFAULT 'text',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_email TEXT NOT NULL,
        title TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    con.commit(); con.close()

init_db()

def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def db(): return sqlite3.connect(DB)

# ── Modelos ────────────────────────────────────────────────────────
class RegisterData(BaseModel):
    email: str; password: str; name: str

class LoginData(BaseModel):
    email: str; password: str

class ChatData(BaseModel):
    email: str; message: str; conv_id: int = 0

class NewConvData(BaseModel):
    email: str; title: str = "Nueva conversacion"

class DeleteConvData(BaseModel):
    email: str; conv_id: int

# ── Auth ───────────────────────────────────────────────────────────
@app.post("/api/register")
def register(data: RegisterData):
    try:
        con = db()
        con.execute("INSERT INTO users (email,password,name) VALUES (?,?,?)",
                    (data.email, hash_pw(data.password), data.name))
        con.commit(); con.close()
        return {"ok": True}
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Email ya registrado")

@app.post("/api/login")
def login(data: LoginData):
    con = db()
    row = con.execute("SELECT name FROM users WHERE email=? AND password=?",
                      (data.email, hash_pw(data.password))).fetchone()
    con.close()
    if not row: raise HTTPException(401, "Credenciales incorrectas")
    return {"ok": True, "name": row[0]}

# ── Conversaciones ─────────────────────────────────────────────────
@app.get("/api/conversations")
def get_conversations(email: str):
    con = db()
    rows = con.execute(
        "SELECT id,title,created_at FROM conversations WHERE user_email=? ORDER BY id DESC",
        (email,)).fetchall()
    con.close()
    return {"conversations": [{"id": r[0], "title": r[1], "date": r[2][:10]} for r in rows]}

@app.post("/api/conversations")
def new_conversation(data: NewConvData):
    con = db()
    cur = con.execute("INSERT INTO conversations (user_email,title) VALUES (?,?)",
                      (data.email, data.title))
    conv_id = cur.lastrowid
    con.commit(); con.close()
    return {"id": conv_id, "title": data.title}

@app.delete("/api/conversations")
def delete_conversation(data: DeleteConvData):
    con = db()
    con.execute("DELETE FROM conversations WHERE id=? AND user_email=?",
                (data.conv_id, data.email))
    con.execute("DELETE FROM messages WHERE user_email=? AND conv_id=?",
                (data.email, data.conv_id))
    con.commit(); con.close()
    return {"ok": True}

@app.get("/api/messages")
def get_messages(email: str, conv_id: int):
    con = db()
    rows = con.execute(
        "SELECT role,content,msg_type FROM messages "
        "WHERE user_email=? AND conv_id=? ORDER BY id",
        (email, conv_id)).fetchall()
    con.close()
    return {"messages": [{"role": r[0], "content": r[1], "type": r[2]} for r in rows]}

# ── Chat ───────────────────────────────────────────────────────────
@app.post("/api/chat")
async def chat(data: ChatData):
    if not GROQ_KEY:
        return {"response": "Configura GROQ_API_KEY en las variables de entorno", "conv_id": data.conv_id}
    conv_id = data.conv_id
    con = db()
    if not conv_id:
        title = data.message[:40] + ("..." if len(data.message) > 40 else "")
        cur = con.execute("INSERT INTO conversations (user_email,title) VALUES (?,?)",
                          (data.email, title))
        conv_id = cur.lastrowid
        con.commit()
    rows = con.execute(
        "SELECT role,content FROM messages WHERE user_email=? AND conv_id=? ORDER BY id DESC LIMIT 20",
        (data.email, conv_id)).fetchall()
    con.close()
    history = [{"role": r[0], "content": r[1]} for r in reversed(rows)]
    history.append({"role": "user", "content": data.message})
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}"},
                json={"model": "llama-3.1-8b-instant", "messages": [
                    {"role": "system", "content":
                     "Eres Nebula, una IA avanzada y amigable. "
                     "Responde siempre en espanol de forma clara y util."}
                ] + history, "max_tokens": 2048}
            )
        reply = res.json()["choices"][0]["message"]["content"]
    except Exception as e:
        reply = f"Error al contactar la IA: {str(e)}"
    con = db()
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (data.email, conv_id, "user", data.message, "text"))
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (data.email, conv_id, "assistant", reply, "text"))
    con.commit(); con.close()
    return {"response": reply, "conv_id": conv_id}

# ── Analizar imagen ────────────────────────────────────────────────
@app.post("/api/analyze-image")
async def analyze_image(
    email: str = Form(...),
    conv_id: int = Form(0),
    prompt: str = Form("Describe esta imagen en detalle en espanol"),
    file: UploadFile = File(...)
):
    if not GEMINI_KEY:
        return {"response": "Configura GEMINI_API_KEY en las variables de entorno", "conv_id": conv_id}
    img_bytes = await file.read()
    img_b64   = base64.b64encode(img_bytes).decode()
    mime      = file.content_type or "image/jpeg"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash-lite:generateContent?key={GEMINI_KEY}",
                json={"contents": [{"parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": img_b64}}
                ]}]}
            )
        reply = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        reply = f"Error analizando imagen: {str(e)}"
    con = db()
    if not conv_id:
        cur = con.execute("INSERT INTO conversations (user_email,title) VALUES (?,?)",
                          (email, f"Imagen: {file.filename}"))
        conv_id = cur.lastrowid
        con.commit()
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (email, conv_id, "user", f"[Imagen: {file.filename}] {prompt}", "image"))
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (email, conv_id, "assistant", reply, "text"))
    con.commit(); con.close()
    return {"response": reply, "conv_id": conv_id}

# ── Analizar archivo ───────────────────────────────────────────────
@app.post("/api/analyze-file")
async def analyze_file(
    email: str = Form(...),
    conv_id: int = Form(0),
    file: UploadFile = File(...)
):
    fname = file.filename.lower()
    raw   = await file.read()
    content = ""
    try:
        if fname.endswith((".txt",".md",".csv",".json",".py",".js",".html")):
            content = raw.decode("utf-8", errors="replace")[:8000]
        elif fname.endswith(".pdf"):
            try:
                from PyPDF2 import PdfReader
                import io
                reader  = PdfReader(io.BytesIO(raw))
                content = "\n".join(p.extract_text() or "" for p in reader.pages)[:8000]
            except Exception:
                content = raw.decode("utf-8", errors="replace")[:8000]
        elif fname.endswith(".docx"):
            try:
                from docx import Document
                import io
                doc     = Document(io.BytesIO(raw))
                content = "\n".join(p.text for p in doc.paragraphs)[:8000]
            except Exception:
                content = raw.decode("utf-8", errors="replace")[:8000]
        else:
            content = raw.decode("utf-8", errors="replace")[:4000]
    except Exception as e:
        return {"response": f"No pude leer el archivo: {str(e)}", "conv_id": conv_id}
    if not content.strip():
        return {"response": "El archivo parece estar vacio.", "conv_id": conv_id}
    if not GROQ_KEY:
        return {"response": "Configura GROQ_API_KEY en las variables de entorno", "conv_id": conv_id}
    prompt = (f"Analiza el contenido del archivo '{file.filename}' y proporciona "
              f"un resumen detallado, puntos clave y observaciones. Responde en espanol:\n\n{content}")
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            res = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}"},
                json={"model": "llama-3.1-8b-instant", "messages": [
                    {"role": "system", "content": "Eres Nebula, analiza archivos con detalle. Responde en espanol."},
                    {"role": "user", "content": prompt}
                ], "max_tokens": 2048}
            )
        reply = res.json()["choices"][0]["message"]["content"]
    except Exception as e:
        reply = f"Error analizando archivo: {str(e)}"
    con = db()
    if not conv_id:
        cur = con.execute("INSERT INTO conversations (user_email,title) VALUES (?,?)",
                          (email, f"Archivo: {file.filename}"))
        conv_id = cur.lastrowid
        con.commit()
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (email, conv_id, "user", f"[Archivo: {file.filename}]", "file"))
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (email, conv_id, "assistant", reply, "text"))
    con.commit(); con.close()
    return {"response": reply, "conv_id": conv_id}

# ── Generar imagen ─────────────────────────────────────────────────
@app.post("/api/generate-image")
async def generate_image(data: ChatData):
    prompt_en = data.message
    if GROQ_KEY:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                res = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_KEY}"},
                    json={"model": "llama-3.1-8b-instant", "messages": [
                        {"role": "user", "content":
                         f"Translate this image description to English for an AI image generator. "
                         f"Return ONLY the translation, no extra words: {data.message}"}
                    ], "max_tokens": 150}
                )
            prompt_en = res.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            pass

    seed      = random.randint(1, 99999)
    safe      = urllib.parse.quote(prompt_en[:400])
    image_b64 = None

    urls_to_try = [
        f"https://image.pollinations.ai/prompt/{safe}?width=768&height=512&nologo=true&seed={seed}&nofeed=true",
        f"https://image.pollinations.ai/prompt/{safe}?model=flux&width=768&height=512&seed={seed}",
    ]
    for url in urls_to_try:
        try:
            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as dl:
                img_res = await dl.get(url, headers={"User-Agent": "python-httpx/0.28"})
                ctype = img_res.headers.get("content-type", "")
                if img_res.status_code == 200 and "image" in ctype:
                    image_b64 = base64.b64encode(img_res.content).decode()
                    break
        except Exception:
            continue

    if not image_b64:
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as dl:
                img_res = await dl.get(f"https://picsum.photos/768/512?random={seed}")
                if img_res.status_code == 200:
                    image_b64 = base64.b64encode(img_res.content).decode()
        except Exception:
            pass

    if image_b64:
        final_data = f"data:image/jpeg;base64,{image_b64}"
        reply = f"IMAGEN_GENERADA:{final_data}"
    else:
        reply = "No pude generar la imagen en este momento. Intenta con otra descripcion."

    con = db()
    conv_id = data.conv_id
    if not conv_id:
        cur = con.execute("INSERT INTO conversations (user_email,title) VALUES (?,?)",
                          (data.email, f"Imagen: {data.message[:40]}"))
        conv_id = cur.lastrowid
        con.commit()
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (data.email, conv_id, "user", f"Genera imagen: {data.message}", "text"))
    msg_type = "image_gen" if image_b64 else "text"
    con.execute("INSERT INTO messages (user_email,conv_id,role,content,msg_type) VALUES (?,?,?,?,?)",
                (data.email, conv_id, "assistant", reply, msg_type))
    con.commit(); con.close()
    return {"response": reply, "conv_id": conv_id}

# ── Frontend ───────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
def index():
    # Buscar index.html en el mismo directorio que main.py
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    if os.path.exists(html_path):
        return HTMLResponse(open(html_path, encoding="utf-8").read())
    return HTMLResponse("<h1>Coloca index.html en la misma carpeta que main.py</h1>")

# ── Ejecutar ────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
