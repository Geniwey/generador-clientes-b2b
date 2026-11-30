import os
import time
import requests
import re
import warnings
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from googlesearch import search
from ddgs import DDGS
from supabase import create_client, Client

warnings.filterwarnings("ignore")

url_db = os.environ.get("SUPABASE_URL")
key_db = os.environ.get("SUPABASE_KEY")
supabase: Client = create_client(url_db, key_db) if url_db and key_db else None

APOLLO_KEY = os.environ.get("APOLLO_KEY")
HUNTER_KEY = os.environ.get("HUNTER_KEY")
SERPAPI_KEY = os.environ.get("SERPAPI_KEY")

OBJETIVO_NUEVOS_LUNES = 180
guardados_hoy = 0

ciudades = [
    "Barcelona", "Madrid", "Valencia", "Algeciras", "Bilbao", "Vigo",
    "Zaragoza", "Las Palmas", "Sevilla", "Tarragona", "Alicante",
    "Castellon", "Malaga", "Murcia", "A Coruna", "Santander"
]

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
}

DOMINIOS_PROHIBIDOS = [
    "paginasamarillas", "einforma", "infocif", "empresite", "axesor", "iberinform",
    "kompass", "europages", "linkedin", "facebook", "instagram", "twitter", "youtube",
    "google", "boe.es", "agenciatributaria", "correos.es", "sentry", "wix", "example",
    "wordpress", "cloudflare", "github", "amazonaws", "cs.money", "steampowered",
    "wikipedia", "tripadvisor", "booking", "amazon", "ebay", "aliexpress", "milanuncios",
    "wallapop", "infojobs", "indeed", "glassdoor", "randstad", "adecco", "manpower",
    "hays", "michaelpage", "turijobs", "tecnoempleo", "jobatus", "jooble", "computrabajo",
    "expansion.com", "eleconomista", "cincodias", "diariodelpuerto", "elvigia",
    "veintepies", "transportexxi"
]

EXTENSIONES_BASURA = [
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js",
    ".pdf", ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".zip", ".json", ".map"
]

PALABRAS_BASURA_EMAIL = [
    "download", "pdf", "test", "bot", "noreply", "no-reply", "sentry", "daemon",
    "mailer", "example", "react", "lodash", "webpack", "babel", "jquery", "bootstrap",
    "tailwind", "angular", "vue", "next", "nuxt", "vite", "rollup", "eslint",
    "prettier", "axios", "swiper", "polyfill", "core-js", "moment", "dayjs",
    "privacidad", "privacy", "rgpd", "lopd", "protecciondedatos", "dpo",
    "webmaster", "postmaster", "abuse", "hostmaster", "root", "support@wix"
]

PREFIJOS_RECEPCION_PROHIBIDOS = [
    "info", "contacto", "contact", "administracion", "contabilidad", "facturacion",
    "factura", "rrhh", "empleo", "cv", "seleccion", "recepcion", "secretaria",
    "marketing", "comunicacion", "prensa", "web", "soporte", "support",
    "atencioncliente", "cliente", "clientes", "admin", "general", "oficina"
]

PALABRAS_SECTOR_LOGISTICO = [
    "transitario", "transitarios", "aduana", "aduanas", "aduanero", "flete", "fletes",
    "maritimo", "marítimo", "aereo", "aéreo", "logistica", "logística", "contenedor",
    "contenedores", "importacion", "importación", "exportacion", "exportación",
    "freight", "forwarder", "forwarding", "customs", "cargo", "shipping", "nvocc",
    "grupaje", "consignatario", "despacho", "mercancias", "mercancías", "transporte internacional"
]

def dominio_limpio(url):
    if not url:
        return ""
    if not url.startswith("http"):
        url = "https://" + url
    try:
        netloc = urlparse(url).netloc.lower().replace("www.", "")
        return netloc.split(":")[0]
    except Exception:
        return ""

def es_web_valida(url):
    dom = dominio_limpio(url)
    if not dom or "." not in dom:
        return False
    return not any(prohibido in dom for prohibido in DOMINIOS_PROHIBIDOS)

def es_email_valido(email):
    if not email or "null" in email.lower():
        return False
    e = email.lower().strip()
    if len(e) < 6 or len(e) > 85 or "@" not in e:
        return False

    if not re.match(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,10}$", e):
        return False

    if any(e.endswith(ext) or ext in e for ext in EXTENSIONES_BASURA):
        return False
    if any(prohibido in e for prohibido in DOMINIOS_PROHIBIDOS):
        return False
    if any(basura in e for basura in PALABRAS_BASURA_EMAIL):
        return False

    partes = e.split('@')
    if len(partes) != 2:
        return False
    local_part, dom_part = partes[0], partes[1]

    # Bloquea buzones genericos de recepcion (info@, contacto@, administracion@, etc.)
    if local_part in PREFIJOS_RECEPCION_PROHIBIDOS:
        return False
    if any(local_part.startswith(p + ".") or local_part.startswith(p + "_") for p in ["info", "contacto", "admin", "rrhh", "contabilidad"]):
        return False

    # Bloquea versiones de paquetes JS tipo react-dom@18.2.0
    if re.match(r"^\d+(\.\d+)+$", dom_part):
        return False
    if re.match(r"^\d{2,}", local_part):
        return False
    if re.match(r"^[0-9a-f]{12,}$", local_part):
        return False

    return True

def es_empresa_del_sector(nombre_empresa, dominio, texto_web):
    combinado = f"{nombre_empresa or ''} {dominio or ''} {texto_web or ''}".lower()
    return any(palabra in combinado for palabra in PALABRAS_SECTOR_LOGISTICO)

def extraer_contexto(url):
    if not url or url == "null":
        return "", False
    if not url.startswith('http'):
        url = 'https://' + url
    try:
        res = requests.get(url, headers=headers, timeout=4)
        soup = BeautifulSoup(res.text, 'html.parser')
        for s in soup(["script", "style", "noscript", "svg", "footer", "nav"]):
            s.extract()
        texto = soup.get_text(separator=' ', strip=True)
        texto_limpio = re.sub(r'\s+', ' ', texto)[:650]
        if len(texto_limpio) > 40:
            return texto_limpio, True
    except Exception:
        pass
    return "Operador logistico, transitario y despacho de aduanas en comercio exterior.", False

def guardar(empresa, email, origen, cargo="Operaciones / Trafico", tel=None, web=None, contexto_precalculado=None):
    global guardados_hoy
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    if not supabase or not es_email_valido(email):
        return

    email_limpio = email.lower().strip()
    dom = dominio_limpio(web) or email_limpio.split("@")[1]
    nombre_limpio = (empresa or "Agencia Logistica").split("|")[0].split("-")[0].strip()[:80]
    if len(nombre_limpio) < 2:
        nombre_limpio = "Agencia Logistica"

    if contexto_precalculado is not None:
        contexto = contexto_precalculado
    else:
        contexto, leido_real = extraer_contexto(web)
        if leido_real and not es_empresa_del_sector(nombre_limpio, dom, contexto):
            print(f"[DESCARTADO] {nombre_limpio} ({dom})")
            return

    try:
        supabase.table("prospectos").insert({
            "empresa": nombre_limpio,
            "email": email_limpio,
            "origen": origen,
            "estado": "PENDIENTE",
            "cargo_contacto": cargo,
            "telefono": tel,
            "contexto_empresa": contexto
        }).execute()
        guardados_hoy += 1
        print(f"[CAZADO {guardados_hoy}/{OBJETIVO_NUEVOS_LUNES}] {nombre_limpio} | {email_limpio} | {origen}")
    except Exception as e:
        error_msg = str(e).lower()
        if "duplicate" not in error_msg and "unique" not in error_msg:
            print(f"[ERROR DB] {email_limpio}: {e}")

def priorizar_emails(lista_emails):
    prioridades = [
        "pricing", "cotizaciones", "quotes", "trafico", "aduanas", "operaciones",
        "maritimo", "aereo", "import", "export", "fletes", "gerencia", "direccion", "comercial"
    ]
    ordenados = sorted(
        lista_emails,
        key=lambda x: next((i for i, p in enumerate(prioridades) if p in x.lower()), 99)
    )
    return ordenados[:3]

def buscar_correos_por_web(dominio, nombre_empresa, origen_base, tel=None, web_full=None):
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    if not dominio or any(p in dominio for p in DOMINIOS_PROHIBIDOS):
        return

    contexto, leido_real = extraer_contexto(web_full or f"https://{dominio}")
    if leido_real and not es_empresa_del_sector(nombre_empresa, dominio, contexto):
        print(f"[DESCARTADO] {nombre_empresa} ({dominio})")
        return

    encontrado = False
    if HUNTER_KEY:
        try:
            url_h = f"https://api.hunter.io/v2/domain-search?domain={dominio}&api_key={HUNTER_KEY}"
            correos = requests.get(url_h, timeout=4).json().get('data', {}).get('emails', [])
            for c in correos[:3]:
                guardar(nombre_empresa, c.get('value'), f"Hunter ({origen_base})", c.get('position', 'Operaciones'), tel, web_full, contexto)
                encontrado = True
        except Exception:
            pass

    if not encontrado:
        base_url = f"https://{dominio}"
        urls_a_mirar = [web_full] if web_full else []
        urls_a_mirar.extend([
            f"{base_url}/contacto", f"{base_url}/contact",
            f"{base_url}/equipo", f"{base_url}/servicios", f"{base_url}/aviso-legal"
        ])

        emails_hallados = set()
        for u in urls_a_mirar:
            if not u:
                continue
            try:
                html = requests.get(u, headers=headers, timeout=3).text
                soup_clean = BeautifulSoup(html, 'html.parser')
                for tag in soup_clean(["script", "style"]):
                    tag.extract()
                mailtos = " ".join(
                    a.get("href", "") for a in soup_clean.find_all("a", href=True) if "mailto:" in a.get("href", "").lower()
                )
                texto_sin_js = soup_clean.get_text(" ") + " " + mailtos
                hallados = re.findall(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", texto_sin_js)
                for e in hallados:
                    if es_email_valido(e):
                        emails_hallados.add(e.lower())
                if emails_hallados:
                    break
            except Exception:
                continue

        for e in priorizar_emails(list(emails_hallados)):
            guardar(nombre_empresa, e, f"Web ({origen_base})", "Departamento de Trafico / Pricing", tel, web_full, contexto)

def motor_apollo():
    if not APOLLO_KEY or guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    print("[MOTOR 1] Apollo B2B (Decisores con nombre)...")
    for pagina in [1, 2, 3]:
        if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
            break
        try:
            url = "https://api.apollo.io/v1/mixed_people/search"
            data = {
                "api_key": APOLLO_KEY,
                "q_keywords": "transitario aduanas freight forwarder logistica maritima",
                "person_titles": ["Pricing", "Operations", "Operaciones", "Seafreight", "Airfreight", "Aduanas", "Trafico", "CEO", "Director", "Gerente"],
                "person_locations": ["Spain"],
                "page": pagina,
                "per_page": 50
            }
            req = requests.post(url, headers={"Content-Type": "application/json"}, json=data, timeout=8)
            resultados = req.json().get('people', [])

            for p in resultados:
                if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
                    break
                org = p.get('organization', {})
                guardar(
                    org.get('name', 'Agencia Transitaria'),
                    p.get('email'),
                    "Apollo B2B",
                    p.get('title', 'Responsable Operaciones'),
                    web=org.get('website_url')
                )
        except Exception as e:
            print(f"[ERROR APOLLO] pag {pagina}: {e}")

def motor_ofertas_empleo():
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    print("[MOTOR 2] Radar de Ofertas de Empleo Activas (Dolor Real)...")
    queries_empleo = [
        'transitario ("buscamos" OR "incorporar" OR "vacante") ("pricing" OR "cotizaciones") Espana',
        'transitario ("trabaja con nosotros" OR "empleo") ("trafico maritimo" OR "agente de aduanas")',
        'agencia de aduanas ("buscamos" OR "oferta de empleo") ("operaciones" OR "despachos" OR "trafico")'
    ]
    for q in queries_empleo:
        if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
            break
        try:
            resultados = DDGS().text(q, max_results=8)
            for r in resultados:
                if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
                    break
                web = r.get('href', '')
                if web and es_web_valida(web):
                    dominio = dominio_limpio(web)
                    buscar_correos_por_web(dominio, r.get('title', 'Agencia Transitaria'), "Oferta Empleo (Dolor Real)", web_full=web)
            time.sleep(1.2)
        except Exception:
            pass

def motor_serpapi(ciudad):
    if not SERPAPI_KEY or guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    print(f"[MOTOR 3] Google Maps para {ciudad}...")
    try:
        res = requests.get(
            f"https://serpapi.com/search.json?engine=google_maps&q=transitario agente de aduanas {ciudad} Espana&api_key={SERPAPI_KEY}",
            timeout=6
        ).json()

        locales = res.get('local_results', [])
        for lugar in locales:
            if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
                break
            web = lugar.get('website')
            if web and es_web_valida(web):
                dominio = dominio_limpio(web)
                buscar_correos_por_web(dominio, lugar.get('title'), f"Maps {ciudad}", lugar.get('phone'), web)
    except Exception as e:
        print(f"[ERROR SERPAPI] {ciudad}: {e}")

def motor_censos_y_federaciones(ciudad):
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    print(f"[MOTOR 4] Censos y federaciones para {ciudad}...")
    queries = [
        f'transitario "aduanas" "{ciudad}" ("trafico@" OR "operaciones@" OR "pricing@" OR "aduanas@")',
        f'"agente de aduanas" OR "ATEIA" "{ciudad}" contacto departamento',
        f'operador logistico maritimo aereo "{ciudad}" "contenedores" contacto'
    ]
    for q in queries:
        if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
            break
        try:
            resultados = DDGS().text(q, max_results=6)
            for r in resultados:
                if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
                    break
                web = r.get('href', '')
                if web and es_web_valida(web):
                    dominio = dominio_limpio(web)
                    buscar_correos_por_web(dominio, r.get('title', f'Transitaria {ciudad}'), f"Censo/DDG {ciudad}", web_full=web)
            time.sleep(1)
        except Exception:
            pass

def motor_google_dorking(ciudad):
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        return
    print(f"[MOTOR 5] Google Dorking Operativo para {ciudad}...")
    try:
        query = f'("trafico@" OR "aduanas@" OR "pricing@" OR "operaciones@") ("transitario" OR "aduana") "{ciudad}"'
        for web in search(query, num_results=5, sleep_interval=1.5):
            if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
                break
            if not es_web_valida(web):
                continue
            dominio = dominio_limpio(web)
            buscar_correos_por_web(dominio, f"Transitaria {ciudad}", f"Dorking {ciudad}", web_full=web)
    except Exception:
        pass

print(f"[INICIO] Objetivo lunes: {OBJETIVO_NUEVOS_LUNES} leads operativos limpios")
motor_apollo()
motor_ofertas_empleo()
for ciudad in ciudades:
    if guardados_hoy >= OBJETIVO_NUEVOS_LUNES:
        print(f"[FIN] Objetivo semanal alcanzado: {guardados_hoy}/{OBJETIVO_NUEVOS_LUNES}")
        break
    motor_serpapi(ciudad)
    motor_censos_y_federaciones(ciudad)
    motor_google_dorking(ciudad)

print(f"[COMPLETADO] Total prospectos operativos guardados: {guardados_hoy}")
