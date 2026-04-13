# 🌌 NEBULA AI — Despliegue en Railway

## 📁 Estructura de archivos
Todos los archivos deben estar en la RAÍZ del repositorio:

```
nebula_railway/
├── main.py           ← Backend principal
├── index.html        ← Interfaz (cópiala de tu carpeta nebula_final_fix)
├── requirements.txt  ← Dependencias
├── Procfile          ← Instrucción de inicio para Railway
├── runtime.txt       ← Versión de Python
├── .env              ← Variables (solo local, NO subir a GitHub)
├── .gitignore        ← Archivos ignorados
└── README.md         ← Este archivo
```

> ⚠️ IMPORTANTE: Copia tu `index.html` desde `nebula_final_fix/` a esta carpeta.

---

## 🚀 PASOS PARA DESPLEGAR

### PASO 1 — Obtener claves API (gratis)
- **Groq:** https://console.groq.com → API Keys → Create
- **Gemini:** https://aistudio.google.com/apikey → Create API Key

### PASO 2 — Subir a GitHub
1. Ve a https://github.com/new
2. Nombre: `nebula` | Visibilidad: **Public**
3. Crea el repositorio
4. Sube TODOS los archivos (Add file → Upload files)
   - ⚠️ NO subas el `.env` (está en .gitignore automáticamente)

### PASO 3 — Desplegar en Railway
1. Ve a https://railway.app
2. Login with GitHub
3. New Project → Deploy from GitHub → Selecciona `nebula`
4. Espera 2-3 minutos al build inicial

### PASO 4 — Agregar claves API en Railway
1. En tu proyecto → pestaña **Variables**
2. Agrega:
   - `GROQ_API_KEY` = tu clave de Groq
   - `GEMINI_API_KEY` = tu clave de Gemini
3. Haz clic en **Redeploy**

### PASO 5 — Obtener tu enlace público
1. Ve a la pestaña **Domains**
2. Copia tu enlace: `https://nebula-xxxx.railway.app`
3. ¡Compártelo con quien quieras!

---

## 🆘 ERRORES COMUNES

| Error | Solución |
|-------|----------|
| Build failed | Verifica que index.html está en la carpeta |
| GROQ_API_KEY not found | Revisa Variables en Railway y haz Redeploy |
| Página en blanco | Espera 1 min y recarga con Ctrl+F5 |

---

## ✅ VERIFICAR QUE FUNCIONA
Abre el enlace → Deberías ver la pantalla de login/registro de Nebula.
