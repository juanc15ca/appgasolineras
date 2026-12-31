import streamlit as st
import math
import ssl
import json
import http.client
import urllib.parse
import urllib.request
import pandas as pd
import folium
from streamlit_folium import st_folium
from streamlit_js_eval import get_geolocation

# 1. CONFIGURACIÓN DE LA PÁGINA
st.set_page_config(page_title="Gasolineras Pro", page_icon="⛽", layout="centered")

# --- BLOQUE DE ESTILO CSS PARA COMPACTAR ---
st.markdown("""
    <style>
    .block-container { 
        padding-top: 3.5rem !important;
        padding-bottom: 0rem; 
    }
    h1 {
        padding-top: 0.5rem;
        margin-top: 0rem;
    }
    .stVerticalBlock { gap: 0.4rem; }
    .stAlert { margin-bottom: -10px; padding: 0.5rem; }
    .coord-text { font-size: 0.8rem; color: #666; margin-top: -10px; margin-bottom: 5px; }
    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
    """, unsafe_allow_html=True)

# 2. INICIALIZACIÓN DE MEMORIA
if 'lat' not in st.session_state: st.session_state.lat = None
if 'lon' not in st.session_state: st.session_state.lon = None
if 'resultados_busqueda' not in st.session_state: st.session_state.resultados_busqueda = None

# 3. FUNCIONES LÓGICAS
def calcular_bbox(lat: float, lon: float, radio_km: float) -> tuple[str, str, str, str]:
    """Calcula el rectángulo (x0, x1, y0, y1) alrededor de lat/lon para el radio dado."""
    delta_lat = radio_km / 111.0
    cos_lat = math.cos(math.radians(lat))
    delta_lon = radio_km / (111.0 * max(abs(cos_lat), 0.1))

    y0 = round(lat - delta_lat, 6)
    y1 = round(lat + delta_lat, 6)
    x0 = round(lon - delta_lon, 6)
    x1 = round(lon + delta_lon, 6)
    return str(x0), str(x1), str(y0), str(y1)

@st.cache_data(ttl=900)
def get_estaciones_por_coords(lat: float, lon: float, radio_km: float, id_producto: str = "4") -> list:
    host = "geoportalgasolineras.es"
    path = "/geoportal/rest/busquedaEstaciones"

    x0, x1, y0, y1 = calcular_bbox(lat, lon, radio_km)

    payload = {
        "tipoEstacion": "EESS",
        "idProvincia": "",
        "idMunicipio": "",
        "idProducto": id_producto,
        "rotulo": "",
        "calle": "",
        "codPostal": "",
        "conPlanesDescuento": False,
        "eessEconomicas": False,
        "horarioFinal": "",
        "horarioInicial": "",
        "idOperador": "",
        "idTipoDestinatario": None,
        "nombrePlan": "",
        "numero": "",
        "tipoServicio": None,
        "tipoVenta": "P",
        "x0": x0,
        "x1": x1,
        "y0": y0,
        "y1": y1
    }
    body = json.dumps(payload).encode("utf-8")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    conn = http.client.HTTPSConnection(host, context=ctx, timeout=40)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": "https://geoportalgasolineras.es",
        "Referer": "https://geoportalgasolineras.es/geoportal-instalaciones/Inicio",
        "Connection": "close"
    }
    conn.request("POST", path, body=body, headers=headers)
    resp = conn.getresponse()
    raw = resp.read()
    status = resp.status
    conn.close()

    if status != 200 or not raw:
        raise RuntimeError(f"El servidor del Geoportal devolvió HTTP {status}.")

    texto = raw.decode("utf-8", errors="replace").strip()
    data = json.loads(texto)

    # Extrae la lista independientemente de si viene anidada en dict o directa
    estaciones = data.get("estaciones", [])
    if isinstance(estaciones, dict):
        return estaciones.get("listaEstaciones", [])
    return estaciones

def geocodificar(direccion: str) -> tuple[float, float] | None:
    try:
        params = urllib.parse.urlencode({"q": direccion, "limit": 1})
        url = f"https://photon.komoot.io/api/?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data["features"]:
                lon, lat = data["features"][0]["geometry"]["coordinates"]
                return lat, lon
    except Exception:
        pass
    return None

def distancia_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    return R * 2 * math.asin(math.sqrt(a))

# 4. INTERFAZ DE USUARIO
st.title("⛽ Gasolineras")

modo_ubicacion = st.radio("Buscar por:", ["Dirección", "GPS Real"], horizontal=True)

if modo_ubicacion == "Dirección":
    direccion_input = st.text_input("📍 Ubicación:", value="Avenida Doctor Fedriani 47, Sevilla")
    if st.button("📍 Fijar"):
        coords = geocodificar(direccion_input)
        if coords:
            st.session_state.lat, st.session_state.lon = coords
            st.success("✅ Fijada")
        else:
            st.warning("No se encontró esa dirección.")
else:
    loc = get_geolocation()
    if loc:
        st.session_state.lat = loc['coords']['latitude']
        st.session_state.lon = loc['coords']['longitude']
        st.success("📍 GPS Conectado")
    else:
        st.info("⌛ Obteniendo posición...")
    
    if st.button("🔄 Actualizar GPS"):
        st.rerun()

if st.session_state.lat:
    st.markdown(f'<p class="coord-text">Coords: {round(st.session_state.lat, 4)}, {round(st.session_state.lon, 4)}</p>', unsafe_allow_html=True)

# Parámetros en columnas
c1, c2 = st.columns([2, 1])
with c1:
    combustible_opcion = st.selectbox(
        "Combustible:",
        ["4", "1"],
        format_func=lambda x: "Diésel (Gasóleo A)" if x == "4" else "Gasolina 95 (ID 1)"
    )
with c2:
    radio_input = st.number_input("Radio (km):", 1, 50, 5)

# 5. BOTÓN DE BÚSQUEDA
if st.button("🚀 BUSCAR AHORA", use_container_width=True):
    if st.session_state.lat and st.session_state.lon:
        with st.spinner("Buscando en Geoportal..."):
            try:
                estaciones = get_estaciones_por_coords(
                    lat=round(st.session_state.lat, 4),
                    lon=round(st.session_state.lon, 4),
                    radio_km=radio_input,
                    id_producto=combustible_opcion
                )
                resultados = []

                for item in estaciones:
                    try:
                        # Soporta tanto la estructura detallada (item["estacion"]) como la plana
                        est = item.get("estacion", item)
                        precio = item.get("precio")
                        g_lat = float(est["coordenadaY_dec"])
                        g_lon = float(est["coordenadaX_dec"])
                        dist = distancia_km(st.session_state.lat, st.session_state.lon, g_lat, g_lon)

                        if dist <= radio_input and precio is not None:
                            resultados.append({
                                "Precio": float(precio),
                                "Distancia": round(dist, 2),
                                "Rótulo": est.get("rotulo", f"E.S. #{est.get('id', '')}"),
                                "Dirección": est.get("direccion", ""),
                                "lat": g_lat,
                                "lon": g_lon
                            })
                    except Exception:
                        continue

                if resultados:
                    df = pd.DataFrame(resultados).sort_values("Precio").head(15).reset_index(drop=True)
                    df['Ranking'] = df.index + 1
                    df['Maps'] = df.apply(lambda r: f"https://www.google.com/maps/dir/?api=1&destination={r['lat']},{r['lon']}", axis=1)
                    st.session_state.resultados_busqueda = df
                else:
                    st.session_state.resultados_busqueda = None
                    st.warning("Sin resultados en ese radio.")
            except Exception as e:
                st.error(f"Error: {e}")
    else:
        st.warning("Primero fija una dirección o conecta el GPS.")

# 6. RESULTADOS
# 6. RESULTADOS
if st.session_state.resultados_busqueda is not None:
    df = st.session_state.resultados_busqueda
    st.subheader("📋 Top 15 Económicas")
    st.dataframe(
        df[["Ranking", "Precio", "Distancia", "Rótulo", "Maps"]],
        column_config={"Maps": st.column_config.LinkColumn("📍 Ir")},
        use_container_width=True,
        hide_index=True
    )

    st.subheader("📍 Mapa")
    m = folium.Map(location=[st.session_state.lat, st.session_state.lon], zoom_start=13)
    
    # Marcador de tu ubicación (rojo)
    folium.Marker(
        [st.session_state.lat, st.session_state.lon],
        popup="Tu ubicación",
        icon=folium.Icon(color='red', icon='home')
    ).add_to(m)

    # Marcadores numerados de las gasolineras
    for _, row in df.iterrows():
        folium.Marker(
            location=[row['lat'], row['lon']],
            popup=folium.Popup(f"<b>{row['Rótulo']}</b><br>{row['Precio']} €<br>{row['Distancia']} km", max_width=200),
            tooltip=f"{row['Ranking']}. {row['Rótulo']} - {row['Precio']} €",
            icon=folium.DivIcon(
                icon_size=(26, 26),
                icon_anchor=(13, 13),
                html=f"""
                <div style="
                    font-family: Arial, sans-serif;
                    color: white;
                    background-color: #007bff;
                    border-radius: 50%;
                    width: 24px;
                    height: 24px;
                    line-height: 22px;
                    text-align: center;
                    font-weight: bold;
                    font-size: 12px;
                    border: 2px solid white;
                    box-shadow: 0 1px 4px rgba(0,0,0,0.4);
                ">{row['Ranking']}</div>
                """
            )
        ).add_to(m)

    st_folium(m, width=700, height=350, returned_objects=[])

    st.subheader("📊 Comparativa")
    df['Etiqueta'] = df['Ranking'].astype(str) + ". " + df['Rótulo']
    st.bar_chart(df, x="Etiqueta", y="Precio")
