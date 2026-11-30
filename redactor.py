import os
import re
import time
import requests
from supabase import create_client, Client

url_db = (os.environ.get("SUPABASE_URL") or "").strip()
key_db = (os.environ.get("SUPABASE_KEY") or "").strip()
groq_key = (os.environ.get("GROQ_KEY") or "").strip()

supabase: Client = create_client(url_db, key_db) if url_db and key_db else None

MAX_NUEVOS_POR_EJECUCION = 180

def detectar_modelos_groq():
    respaldo = [
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "llama-3.3-70b-versatile"
    ]
    if not groq_key:
        return respaldo
    try:
        res = requests.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {groq_key}"},
            timeout=10
        )
        if res.status_code == 200:
            data = res.json().get("data", [])
            ids_disponibles = [
                m["id"] for m in data
                if m.get("id") and not any(
                    x in m["id"].lower()
                    for x in ["whisper", "guard", "tts", "playai", "embed", "safeguard", "orpheus"]
                )
            ]
            if ids_disponibles:
                ordenados = []
                for pref in ["gpt-oss-20b", "gpt-oss", "qwen", "llama-3.3", "llama-3.1", "llama"]:
                    for mid in ids_disponibles:
                        if pref in mid.lower() and mid not in ordenados:
                            ordenados.append(mid)
                return ordenados or respaldo
    except Exception:
        pass
    return respaldo

MODELOS_DISPONIBLES = detectar_modelos_groq()
print(f"[IA] Modelos Groq detectados: {MODELOS_DISPONIBLES}")

def limpiar_respuesta_ia(texto):
    if not texto:
        return ""
    limpio = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    limpio = limpio.replace('"', "").replace("«", "").replace("»", "").strip()
    lineas = [l.strip() for l in limpio.splitlines() if l.strip()]
    return lineas[0] if lineas else ""

def redactar_rompehielos(empresa, contexto, origen=""):
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
    contexto_seguro = (contexto or "").strip() or "Transitario internacional, gestion de fletes maritimos/aereos y despachos de aduanas."
    es_oferta_empleo = "oferta empleo" in (origen or "").lower()

    prompt = """Eres un operador de trafico y comercio exterior en Espana escribiendo a otro companero del sector.
Escribe UNA SOLA FRASE corta (maximo 20 palabras) para abrir un correo B2B directo, natural y humano.
REGLAS ESTRICTAS:
1. PROHIBIDO usar frases tipicas de IA o aduladoras como "He estado analizando su solida trayectoria", "Me impresiona", "Espero que este mensaje le encuentre bien" o "Estimados".
2. Habla de forma directa, natural y profesional (puedes tutear con respeto o usar plural neutro de equipo: "vi que moveis...", "vi que llevais...").
3. Si el origen indica Oferta Empleo, menciona de forma natural que viste que estan ampliando equipo de trafico/pricing.
4. Si no, menciona un detalle concreto de su operativa segun el contexto (fletes maritimos, grupaje, despachos de aduanas, carga aerea, puerto concreto).
5. NO saludes ("Hola", "Buenos dias") ni te despidas. NO uses comillas.
6. Ejemplo bueno: Vi que llevais bastante operativa de grupaje maritimo y despachos aduaneros y queria haceros una pregunta rapida.
7. Ejemplo bueno (empleo): Vi que estais ampliando el equipo de trafico y cotizaciones y queria haceros una consulta rapida sobre vuestro flujo."""

    for modelo in MODELOS_DISPONIBLES:
        data = {
            "model": modelo,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Empresa: '{empresa}'. Origen: '{origen}'. Contexto web: '{contexto_seguro[:400]}'"}
            ],
            "temperature": 0.45
        }
        try:
            res = requests.post(url, headers=headers, json=data, timeout=20)
            if res.status_code == 200:
                contenido = res.json()['choices'][0]['message']['content']
                frase = limpiar_respuesta_ia(contenido)
                if len(frase) > 15:
                    return frase
            elif res.status_code == 429:
                print(f"[RATE LIMIT] Esperando 3s en {modelo}...")
                time.sleep(3)
                continue
        except Exception:
            continue
    return None

print("[INICIO] Generando aperturas naturales para prospectos...")

try:
    if not supabase:
        print("[ERROR] Faltan credenciales de Supabase.")
        exit(1)

    res = supabase.table("prospectos").select("*").eq("estado", "PENDIENTE").limit(350).execute()
    clientes = res.data or []

    if not clientes:
        print("[OK] No hay clientes nuevos para procesar.")

    procesados = 0
    for c in clientes:
        if c.get('cuerpo_email'):
            continue

        if procesados >= MAX_NUEVOS_POR_EJECUCION:
            break

        print(f"[PROCESANDO] {c['empresa']}")
        rompehielos = redactar_rompehielos(c['empresa'], c.get('contexto_empresa', ''), c.get('origen', ''))

        if not rompehielos:
            print("[AVISO] Fallo en la IA. Saltando al siguiente.")
            continue

        supabase.table("prospectos").update({
            "cuerpo_email": rompehielos
        }).eq("id", c['id']).execute()
        procesados += 1
        print(f"[OK {procesados}/{MAX_NUEVOS_POR_EJECUCION}] {rompehielos}")
        time.sleep(1.5)

    print(f"[COMPLETADO] Total aperturas generadas hoy: {procesados}")

except Exception as e:
    print(f"[ERROR GENERAL] {e}")
