import feedparser
from urllib.parse import quote_plus
import os
import json
import re
import time
from datetime import datetime
from urllib.parse import urlparse

import pandas as pd
import requests
import trafilatura

from bs4 import BeautifulSoup
from htmldate import find_date
from openai import OpenAI
from tqdm import tqdm


# ============================================================
# CONFIGURACIÓN
# ============================================================

OBJETIVO_SENALES = 525

ARCHIVO_SALIDA = "senales_actividad_fisica.csv"

# Podés cambiar el modelo desde una variable de entorno.
# Por defecto usamos un modelo económico para procesar muchas señales.
MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")

MAX_ARTICLE_CHARS = 7000

MAX_SENALES_POR_DOMINIO = 50

client = OpenAI()


# ============================================================
# TEMÁTICA NÚCLEO + 15 TEMÁTICAS ADYACENTES
# ============================================================

TEMATICAS = [

    # NÚCLEO
    "Actividad física",

    # 15 ADYACENTES
    "Sedentarismo",
    "Wearables y monitoreo corporal",
    "Fitness digital",
    "Videojuegos activos y exergaming",
    "Movilidad activa",
    "Urbanismo y caminabilidad",
    "Trabajo y actividad física",
    "Educación física",
    "Salud mental y ejercicio",
    "Envejecimiento activo",
    "Redes sociales y fitness",
    "Realidad virtual y ejercicio",
    "Deporte y tecnología",
    "Accesibilidad e inclusión",
    "Políticas públicas de actividad física",
]


STEEP_VALIDOS = [
    "Social",
    "Tecnológico",
    "Económico",
    "Ambiental",
    "Político",
]


UTILIDADES_VALIDAS = [
    "Muy útil",
    "útil",
    "pobre",
    "no es útil",
]


# ============================================================
# PALABRAS PARA ENCONTRAR CITAS INTERESANTES
# ============================================================

PALABRAS_CLAVE = [

    "physical activity",
    "exercise",
    "fitness",
    "sedentary",
    "sedentary behavior",
    "sedentary behaviour",

    "walking",
    "running",
    "cycling",
    "movement",

    "wearable",
    "smartwatch",
    "fitness tracker",

    "virtual reality",
    "exergaming",

    "active transport",
    "active mobility",
    "walkability",
    "bike lane",

    "physical education",

    "mental health",

    "older adults",
    "ageing",
    "aging",

    "public health",

    "sports technology",

    "screen time",

    "remote work",

    "government",
    "policy",
]


# ============================================================
# BÚSQUEDAS
#
# GDELT nos sirve como "descubridor" de artículos.
# Después nosotros abrimos el artículo ORIGINAL.
#
# Las búsquedas están repartidas entre STEEP para no buscar
# solamente tecnología.
# ============================================================

BUSQUEDAS = [

    # ========================================================
    # SOCIAL
    # ========================================================

    {
        "query": '"physical activity"',
        "steep": "Social"
    },

    {
        "query": '"sedentary behavior"',
        "steep": "Social"
    },

    {
        "query": '"sedentary behaviour"',
        "steep": "Social"
    },

    {
        "query": '"screen time" AND exercise',
        "steep": "Social"
    },

    {
        "query": '"mental health" AND exercise',
        "steep": "Social"
    },

    {
        "query": '"older adults" AND exercise',
        "steep": "Social"
    },

    {
        "query": '"physical education" AND students',
        "steep": "Social"
    },

    {
        "query": '"social media" AND fitness',
        "steep": "Social"
    },


    # ========================================================
    # TECNOLÓGICO
    # ========================================================

    {
        "query": 'wearable AND fitness',
        "steep": "Tecnológico"
    },

    {
        "query": '"fitness tracker"',
        "steep": "Tecnológico"
    },

    {
        "query": '"smartwatch" AND exercise',
        "steep": "Tecnológico"
    },

    {
        "query": '"virtual reality" AND exercise',
        "steep": "Tecnológico"
    },

    {
        "query": 'exergaming',
        "steep": "Tecnológico"
    },

    {
        "query": '"active video games"',
        "steep": "Tecnológico"
    },

    {
        "query": '"artificial intelligence" AND fitness',
        "steep": "Tecnológico"
    },

    {
        "query": '"artificial intelligence" AND exercise',
        "steep": "Tecnológico"
    },

    {
        "query": '"sports technology"',
        "steep": "Tecnológico"
    },


    # ========================================================
    # ECONÓMICO
    # ========================================================

    {
        "query": '"fitness industry"',
        "steep": "Económico"
    },

    {
        "query": '"fitness market"',
        "steep": "Económico"
    },

    {
        "query": '"wellness industry" AND fitness',
        "steep": "Económico"
    },

    {
        "query": '"gym industry"',
        "steep": "Económico"
    },

    {
        "query": '"sports technology" AND market',
        "steep": "Económico"
    },

    {
        "query": '"fitness app" AND market',
        "steep": "Económico"
    },

    {
        "query": '"wearable technology" AND market',
        "steep": "Económico"
    },


    # ========================================================
    # AMBIENTAL
    # ========================================================

    {
        "query": 'walkability AND city',
        "steep": "Ambiental"
    },

    {
        "query": '"active transport"',
        "steep": "Ambiental"
    },

    {
        "query": '"active transportation"',
        "steep": "Ambiental"
    },

    {
        "query": '"bike lanes" AND health',
        "steep": "Ambiental"
    },

    {
        "query": '"urban mobility" AND walking',
        "steep": "Ambiental"
    },

    {
        "query": '"green space" AND "physical activity"',
        "steep": "Ambiental"
    },

    {
        "query": '"walkable cities"',
        "steep": "Ambiental"
    },

    {
        "query": '"cycling infrastructure" AND health',
        "steep": "Ambiental"
    },


    # ========================================================
    # POLÍTICO
    # ========================================================

    {
        "query": '"physical activity" AND policy',
        "steep": "Político"
    },

    {
        "query": '"physical activity guidelines"',
        "steep": "Político"
    },

    {
        "query": '"public health" AND exercise AND government',
        "steep": "Político"
    },

    {
        "query": '"active mobility" AND policy',
        "steep": "Político"
    },

    {
        "query": '"active transport" AND government',
        "steep": "Político"
    },

    {
        "query": '"sedentary behavior" AND policy',
        "steep": "Político"
    },

    {
        "query": '"physical education" AND government',
        "steep": "Político"
    },

    {
        "query": '"exercise guidelines" AND government',
        "steep": "Político"
    },
]


# ============================================================
# FUNCIONES GENERALES
# ============================================================

def limpiar_texto(texto):

    if not texto:
        return ""

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def obtener_dominio(url):

    try:

        dominio = urlparse(url).netloc

        dominio = dominio.replace(
            "www.",
            ""
        )

        return dominio

    except Exception:

        return ""


# ============================================================
# BUSCAR ARTÍCULOS EN GDELT
# ============================================================

def buscar_google_news(query, maxrecords=100):

    query_codificada = quote_plus(query)

    url = (
        "https://news.google.com/rss/search"
        f"?q={query_codificada}"
        "&hl=en-US"
        "&gl=US"
        "&ceid=US:en"
    )

    try:

        feed = feedparser.parse(url)

        articulos = []

        for entry in feed.entries[:maxrecords]:

            link = entry.get("link", "")

            titulo = entry.get("title", "")

            fecha = entry.get("published", "")

            fuente = ""

            if hasattr(entry, "source"):
                try:
                    fuente = entry.source.get("title", "")
                except:
                    fuente = ""

            articulos.append({

                "url": link,

                "title": titulo,

                "domain": fuente,

                "published": fecha,
            })

        return articulos

    except Exception as e:

        print(
            f"\n⚠ Error buscando '{query}': {e}"
        )

        return []

# ============================================================
# DESCARGAR ARTÍCULO ORIGINAL
# ============================================================

def descargar_articulo(url):

    headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 "
            "Chrome/131 Safari/537.36"
        )
    }

    try:

        response = requests.get(
            url,
            headers=headers,
            timeout=25,
            allow_redirects=True
        )

        response.raise_for_status()

        html = response.text

        texto = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=False,
            favor_precision=True
        )

        texto = limpiar_texto(texto)

        # Fallback con BeautifulSoup
        if len(texto) < 500:

            soup = BeautifulSoup(
                html,
                "html.parser"
            )

            for elemento in soup([
                "script",
                "style",
                "nav",
                "footer",
                "header",
                "aside",
            ]):
                elemento.decompose()

            parrafos = soup.find_all("p")

            texto = " ".join(
                p.get_text(" ", strip=True)
                for p in parrafos
            )

            texto = limpiar_texto(texto)

        if len(texto) < 500:
            return None

        # IMPORTANTE:
        # ahora devuelve SIEMPRE 3 valores
        return (
            html,
            texto,
            response.url
        )

    except Exception:
        return None


# ============================================================
# FECHA DE PUBLICACIÓN
#
# IMPORTANTE:
#
# NO usamos datetime.now().
#
# Esto intenta obtener la fecha ORIGINAL de la página.
# ============================================================

def obtener_fecha_publicacion(html):

    if not html:

        return None

    try:

        fecha = find_date(

            html,

            extensive_search=True,

            original_date=True
        )

        if fecha:

            return fecha

        return None

    except Exception:

        return None


# ============================================================
# DIVIDIR ARTÍCULO EN ORACIONES
# ============================================================

def obtener_oraciones(texto):

    texto = limpiar_texto(
        texto
    )

    oraciones = re.split(
        r'(?<=[.!?])\s+',
        texto
    )

    resultado = []

    for oracion in oraciones:

        oracion = oracion.strip()

        if (
            len(oracion) >= 70
            and len(oracion) <= 550
        ):

            resultado.append(
                oracion
            )

    return resultado


# ============================================================
# GENERAR CITAS CANDIDATAS
#
# GPT NO ESCRIBE LA CITA.
#
# Python toma frases REALES del artículo.
# GPT solamente elige un número.
# ============================================================

def generar_citas_candidatas(texto):

    oraciones = obtener_oraciones(
        texto
    )

    relevantes = []

    otras = []

    for oracion in oraciones:

        lower = oracion.lower()

        coincide = any(

            palabra.lower() in lower

            for palabra in PALABRAS_CLAVE
        )

        if coincide:

            relevantes.append(
                oracion
            )

        else:

            otras.append(
                oracion
            )


    # Primero damos prioridad a las relacionadas
    # explícitamente con nuestro tema.

    candidatos = relevantes[:20]


    # Si tenemos pocas, completamos con otras
    # frases del artículo.

    if len(candidatos) < 12:

        faltan = 12 - len(candidatos)

        candidatos.extend(
            otras[:faltan]
        )


    return candidatos[:20]


# ============================================================
# EXTRAER JSON DE LA RESPUESTA
# ============================================================

def extraer_json(texto):

    if not texto:

        return None

    texto = texto.strip()

    texto = texto.replace(
        "```json",
        ""
    )

    texto = texto.replace(
        "```",
        ""
    )

    texto = texto.strip()


    # Primero intentamos directo.

    try:

        return json.loads(
            texto
        )

    except Exception:

        pass


    # Si agregó texto alrededor,
    # buscamos el objeto JSON.

    match = re.search(
        r"\{.*\}",
        texto,
        re.DOTALL
    )

    if not match:

        return None

    try:

        return json.loads(
            match.group()
        )

    except Exception:

        return None


# ============================================================
# CONSULTAR GPT
# ============================================================

def consultar_ia(
    titulo_articulo,
    texto,
    steep_sugerido,
    citas
):

    if not citas:

        return None


    # ----------------------------------------
    # Armamos las citas numeradas.
    # ----------------------------------------

    citas_texto = "\n\n".join(

        f"{i}. {cita}"

        for i, cita in enumerate(citas)
    )


    texto_recortado = texto[
        :MAX_ARTICLE_CHARS
    ]


    prompt = f"""
Estamos construyendo un corpus académico de señales para una materia de
Diseño de Futuros.

TEMÁTICA NÚCLEO:

Actividad física


TEMÁTICAS PERMITIDAS:

{json.dumps(TEMATICAS, ensure_ascii=False, indent=2)}


ARTÍCULO ORIGINAL:

Título:
{titulo_articulo}

Texto:
{texto_recortado}


POSIBLES CITAS TEXTUALES EXTRAÍDAS DIRECTAMENTE DEL ARTÍCULO:

{citas_texto}


El artículo fue descubierto originalmente mediante una búsqueda asociada a:

{steep_sugerido}


Necesito detectar UNA señal de cambio presente relevante para estudiar
posibles futuros relacionados con la actividad física.


REGLAS:

1. "titulo":
Debe ser una frase corta y descriptiva DE LA SEÑAL.
NO copies el titular periodístico.
Tiene que describir qué está cambiando.

2. "cita_indice":
NO escribas una cita.
Elegí únicamente el número de una de las citas textuales proporcionadas.
Tiene que ser la que mejor demuestra la señal.

3. "por_que_importa":
Máximo dos oraciones.
Explicá qué posibilidad, transformación o tensión abre esta señal
para el futuro de la actividad física.
No atribuyas al artículo algo que no afirma.

4. "tematica":
Elegí EXACTAMENTE una de las temáticas de la lista.

5. "steep":
Elegí EXACTAMENTE uno:
Social
Tecnológico
Económico
Ambiental
Político

No estás obligado a conservar el STEEP sugerido por la búsqueda.
Clasificá según el contenido real del artículo.

6. "pertinencia":
Número entero del 1 al 10 que indica qué tan dentro de la temática
seleccionada está la señal.

1 = casi marginal
10 = totalmente central

7. "utilidad":
Elegí EXACTAMENTE una:
Muy útil
útil
pobre
no es útil

Esto representa cuánta potencia tiene la señal para generar
especulación sobre futuros.


Respondé EXCLUSIVAMENTE un JSON válido con esta estructura:

{{
    "titulo": "",
    "cita_indice": 0,
    "por_que_importa": "",
    "tematica": "",
    "steep": "",
    "pertinencia": 0,
    "utilidad": ""
}}
"""


    # ----------------------------------------
    # Reintentos
    # ----------------------------------------

    for intento in range(3):

        try:

            response = client.responses.create(

                model=MODEL,

                input=prompt,

                max_output_tokens=500
            )

            contenido = response.output_text

            resultado = extraer_json(
                contenido
            )

            if resultado:

                return resultado


        except Exception as e:

            print(
                f"\n⚠ Error OpenAI "
                f"(intento {intento + 1}/3): {e}"
            )


        time.sleep(
            2 ** intento
        )


    return None


# ============================================================
# VALIDAR RESPUESTA DE IA
# ============================================================

def validar_resultado(
    resultado,
    citas
):

    if not resultado:

        return False


    campos = [

        "titulo",
        "cita_indice",
        "por_que_importa",
        "tematica",
        "steep",
        "pertinencia",
        "utilidad",
    ]


    for campo in campos:

        if campo not in resultado:

            return False


    # ----------------------------------------
    # Temática válida
    # ----------------------------------------

    if resultado["tematica"] not in TEMATICAS:

        return False


    # ----------------------------------------
    # STEEP válido
    # ----------------------------------------

    if resultado["steep"] not in STEEP_VALIDOS:

        return False


    # ----------------------------------------
    # Pertinencia válida
    # ----------------------------------------

    try:

        pertinencia = int(
            resultado["pertinencia"]
        )

    except Exception:

        return False


    if not 1 <= pertinencia <= 10:

        return False


    # ----------------------------------------
    # Utilidad válida
    # ----------------------------------------

    if resultado["utilidad"] not in UTILIDADES_VALIDAS:

        return False


    # ----------------------------------------
    # Índice de cita válido
    # ----------------------------------------

    try:

        indice = int(
            resultado["cita_indice"]
        )

    except Exception:

        return False


    if not 0 <= indice < len(citas):

        return False


    # ----------------------------------------
    # Campos de texto
    # ----------------------------------------

    if len(
        resultado["titulo"].strip()
    ) < 8:

        return False


    if len(
        resultado["por_que_importa"].strip()
    ) < 15:

        return False


    return True


# ============================================================
# NÚCLEO O ADYACENTE
# ============================================================

def obtener_tipo_tematica(
    tematica
):

    if tematica == "Actividad física":

        return "núcleo"

    return "adyacente"


# ============================================================
# CREAR FILA EXACTA DE LA CONSIGNA
# ============================================================

def crear_fila(
    articulo,
    resultado,
    citas,
    fecha_publicacion
):

    url = articulo.get(
        "url",
        ""
    )


    fuente = (
        articulo.get("domain")
        or obtener_dominio(url)
    )


    indice_cita = int(
        resultado["cita_indice"]
    )


    # ----------------------------------------
    # La cita sale literalmente del artículo.
    # ----------------------------------------

    cita_real = citas[
        indice_cita
    ]


    # ----------------------------------------
    # TIMESTAMP = cuándo NOSOTROS
    # encontramos la señal.
    #
    # NO es la fecha de publicación.
    # ----------------------------------------

    timestamp = datetime.now(
    ).astimezone(
    ).isoformat(
        timespec="seconds"
    )


    fila = {

        "Título":
            resultado["titulo"].strip(),

        "Link":
            url,

        "Cita":
            cita_real,

        "Por qué importa":
            resultado[
                "por_que_importa"
            ].strip(),

        "Timestamp":
            timestamp,

        "Fecha de publicación":
            fecha_publicacion,

        "Temática":
            resultado["tematica"],

        "Núcleo o adyacente":
            obtener_tipo_tematica(
                resultado["tematica"]
            ),

        "STEEP":
            resultado["steep"],

        "Pertinencia":
            int(
                resultado["pertinencia"]
            ),

        "Utilidad":
            resultado["utilidad"],

        "Fuente":
            fuente,

        "Origen":
            "scraper",

        "Estado":
            "sin verificar",
    }


    return fila


# ============================================================
# GUARDAR CSV
# ============================================================

def guardar_csv(
    filas
):

    columnas = [

        "Título",
        "Link",
        "Cita",
        "Por qué importa",
        "Timestamp",
        "Fecha de publicación",
        "Temática",
        "Núcleo o adyacente",
        "STEEP",
        "Pertinencia",
        "Utilidad",
        "Fuente",
        "Origen",
        "Estado",
    ]


    df = pd.DataFrame(
        filas,
        columns=columnas
    )


    if not df.empty:

        df = df.drop_duplicates(
            subset=["Link"]
        )


    df.to_csv(

        ARCHIVO_SALIDA,

        index=False,

        encoding="utf-8-sig"
    )


    return df


# ============================================================
# MOSTRAR RESUMEN
# ============================================================

def mostrar_resumen(
    df
):

    print()
    print("========================================")
    print(" RESUMEN DEL CORPUS")
    print("========================================")
    print()


    print(
        f"Señales guardadas: {len(df)}"
    )


    if df.empty:

        return


    print()
    print("Distribución STEEP:")
    print()


    print(
        df["STEEP"]
        .value_counts()
        .to_string()
    )


    print()
    print(
        f"Fuentes distintas: "
        f"{df['Fuente'].nunique()}"
    )


    print()
    print(
        "Distribución núcleo/adyacente:"
    )

    print()


    print(
        df["Núcleo o adyacente"]
        .value_counts()
        .to_string()
    )


    print()
    print(
        "Temáticas:"
    )

    print()


    print(
        df["Temática"]
        .value_counts()
        .to_string()
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("==============================================")
    print(" SCRAPER DE SEÑALES — ACTIVIDAD FÍSICA")
    print("==============================================")
    print()


    # ----------------------------------------
    # Verificar API key
    # ----------------------------------------

    if not os.getenv(
        "OPENAI_API_KEY"
    ):

        print(
            "❌ No encuentro OPENAI_API_KEY."
        )

        print()

        print(
            'En Git Bash ejecutá:'
        )

        print()

        print(
            'export OPENAI_API_KEY="tu-key"'
        )

        return


    print(
        f"Modelo IA: {MODEL}"
    )

    print(
        f"Objetivo: {OBJETIVO_SENALES} señales válidas"
    )

    print()


    # ========================================================
    # PASO 1 — DESCUBRIMIENTO
    # ========================================================

    print(
        "PASO 1: buscando artículos..."
    )

    print()


    candidatos = []

    urls_vistas = set()


    for busqueda in BUSQUEDAS:

        print(
            f"→ {busqueda['steep']}: "
            f"{busqueda['query']}"
        )


        articulos = buscar_google_news(
            busqueda["query"],
            maxrecords=100
            )


        print(
            f"   encontrados: {len(articulos)}"
        )


        for articulo in articulos:

            url = articulo.get(
                "url"
            )


            if not url:

                continue


            if url in urls_vistas:

                continue


            urls_vistas.add(
                url
            )


            articulo[
                "steep_sugerido"
            ] = busqueda["steep"]


            candidatos.append(
                articulo
            )


        # GDELT es público:
        # no lo bombardeamos.

        time.sleep(
            1
        )


    print()

    print(
        f"Artículos candidatos únicos: "
        f"{len(candidatos)}"
    )

    print()


    if not candidatos:

        print(
            "❌ No se encontraron artículos."
        )

        print(
            "Puede haber un problema temporal con GDELT."
        )

        return


    # ========================================================
    # PASO 2 — PROCESAMIENTO
    # ========================================================

    print(
        "PASO 2: descargando y analizando..."
    )

    print()


    filas = []

    dominios_contados = {}


    for articulo in tqdm(

        candidatos,

        desc="Procesando",

        unit="artículo"
    ):


        # ------------------------------------
        # Ya llegamos a 525
        # ------------------------------------

        if len(filas) >= OBJETIVO_SENALES:

            break


        url = articulo.get(
            "url",
            ""
        )


        dominio = (

            articulo.get("domain")

            or obtener_dominio(url)
        )


        # ------------------------------------
        # Evitar que una fuente domine
        # ------------------------------------

        cantidad_dominio = (
            dominios_contados.get(
                dominio,
                0
            )
        )


        if (
            cantidad_dominio
            >= MAX_SENALES_POR_DOMINIO
        ):

            continue


        # ------------------------------------
        # Descargar original
        # ------------------------------------

        resultado_descarga = descargar_articulo(url)

        if not resultado_descarga:
            continue

        html, texto, url_final = resultado_descarga

        articulo["url"] = url_final


        if not texto:

            continue


        # ------------------------------------
        # Fecha publicación
        # ------------------------------------

        fecha_publicacion = (
            obtener_fecha_publicacion(
                html
            )
        )


        # Si no encontramos fecha original:
        # descartamos.
        #
        # NO usamos el timestamp como reemplazo.

        if not fecha_publicacion:

            continue


        # ------------------------------------
        # Citas literales
        # ------------------------------------

        citas = generar_citas_candidatas(
            texto
        )


        if len(citas) < 3:

            continue


        # ------------------------------------
        # GPT
        # ------------------------------------

        titulo_articulo = (
            articulo.get(
                "title",
                ""
            )
        )


        steep_sugerido = (
            articulo.get(
                "steep_sugerido",
                ""
            )
        )


        resultado = consultar_ia(

            titulo_articulo,

            texto,

            steep_sugerido,

            citas
        )


        if not validar_resultado(
            resultado,
            citas
        ):

            continue


        # ------------------------------------
        # Mantenemos señales desde
        # pertinencia 4 en adelante.
        #
        # Como queremos 525 para luego
        # poder descartar algunas,
        # no filtramos demasiado fuerte.
        # ------------------------------------

        if int(
            resultado["pertinencia"]
        ) < 4:

            continue


        # Las marcadas por IA como
        # directamente "no es útil"
        # no tiene sentido guardarlas.

        if (
            resultado["utilidad"]
            == "no es útil"
        ):

            continue


        # ------------------------------------
        # Crear fila
        # ------------------------------------

        fila = crear_fila(

            articulo,

            resultado,

            citas,

            fecha_publicacion
        )


        filas.append(
            fila
        )


        dominios_contados[
            dominio
        ] = cantidad_dominio + 1


        # ------------------------------------
        # GUARDADO INCREMENTAL
        #
        # Guarda después de CADA señal.
        #
        # Si se corta en la 293,
        # las 293 siguen estando.
        # ------------------------------------

        df = guardar_csv(
            filas
        )


        # Mostrar progreso cada 10
        if len(filas) % 10 == 0:

            tqdm.write(
                f"✅ {len(filas)}/"
                f"{OBJETIVO_SENALES} "
                f"señales válidas guardadas"
            )


    # ========================================================
    # FINAL
    # ========================================================

    df = guardar_csv(
        filas
    )


    print()
    print()
    print("==============================================")
    print(" TERMINADO")
    print("==============================================")


    mostrar_resumen(
        df
    )


    print()

    print(
        f"CSV creado:"
    )

    print(
        ARCHIVO_SALIDA
    )

    print()


    if len(df) < OBJETIVO_SENALES:

        print(
            "⚠ No llegó a 525 señales."
        )

        print(
            "Esto puede pasar porque varios artículos "
            "bloquean scraping, no tienen fecha detectable "
            "o fueron descartados por calidad."
        )

        print()

        print(
            "Igualmente TODO lo conseguido quedó guardado."
        )


# ============================================================
# EJECUTAR
# ============================================================

if __name__ == "__main__":

    main()