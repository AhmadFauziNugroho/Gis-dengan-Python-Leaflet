import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
import osmnx as ox
from geopy.distance import geodesic
from folium.plugins import MarkerCluster

# CONFIG

st.set_page_config(
    page_title="WebGIS Analisis Lokasi – Jawa Barat",
    layout="wide"
)


st.markdown("""
<style>
html, body, [class*="css"] {
    font-family: 'Segoe UI', sans-serif;
}

h1,h2,h3 {
    font-weight: 700;
}

/* INFO CARD */
.info-box {
    padding: 15px;
    border-radius: 12px;
    background: #f5f7fa;
    border: 1px solid #dfe3e8;
    margin-bottom: 10px;
}
</style>
""", unsafe_allow_html=True)

# HEADER
st.markdown("""
<div style='padding:20px; background:#1f2937; border-radius:12px; margin-bottom:15px'>
<h2 style='color:white; margin-bottom:5px;'>WebGIS Analisis Lokasi – Jawa Barat</h2>
<p style='color:#9ca3af; margin-top:-8px;'>Analisis dan visualisasi lokasi berbasis data administratif dan POI OpenStreetMap</p>
</div>
""", unsafe_allow_html=True)


# LOAD DATA
@st.cache_data
def load_gadm():
    kec = gpd.read_file("data/gadm36_IDN_3_JABAR.geojson")
    kel = gpd.read_file("data/gadm36_IDN_4_JABAR.geojson")
    return kec, kel

kec_gdf, kel_gdf = load_gadm()

# BUILD LOKASI CEPAT (KOTA/KAB)
@st.cache_data
def build_kota_locations(_kec_gdf):
    lokasi = {}
    for kota in sorted(_kec_gdf["NAME_2"].unique()):
        subset = _kec_gdf[_kec_gdf["NAME_2"] == kota]
        centroid = subset.geometry.unary_union.centroid
        lokasi[kota] = (centroid.y, centroid.x)
    return lokasi

kota_locations = build_kota_locations(kec_gdf)

# SIDEBAR – INPUT LOKASI (HANYA LOKASI CEPAT)
st.sidebar.title("Pengaturan Lokasi")

kota_aktif = st.sidebar.selectbox(
    "Pilih Kota/Kabupaten",
    sorted(kota_locations.keys())
)


radius_km = st.sidebar.slider(
    "Radius Analisis (km)",
    1.0, 20.0, 5.0, 0.5
)

kategori = st.sidebar.multiselect(
    "Kategori Lokasi (POI)",
    ["Pendidikan", "Kesehatan", "Ibadah", "Perdagangan", "Transportasi"]
)

# INFORMASI ADMINISTRATIF
st.subheader("📌 Informasi Administratif")

# Filter Kecamatan
kec_filtered = kec_gdf[kec_gdf["NAME_2"] == kota_aktif]
kec_list = sorted(kec_filtered["NAME_3"].unique())

kec_sel = st.selectbox("Kecamatan", kec_list)

# Filter Kelurahan
kel_filtered = kel_gdf[
    (kel_gdf["NAME_2"] == kota_aktif) &
    (kel_gdf["NAME_3"] == kec_sel)
]

kel_list = sorted(kel_filtered["NAME_4"].unique())
kel_sel = st.selectbox("Kelurahan", kel_list)

info = kel_filtered[kel_filtered["NAME_4"] == kel_sel].iloc[0]

# TITIK ANALISIS = CENTROID KELURAHAN
kel_geom = kel_filtered[kel_filtered["NAME_4"] == kel_sel].geometry.iloc[0]
centroid = kel_geom.centroid

lat = centroid.y
lon = centroid.x


st.markdown(f"""
<div class='info-box'>
<b>Provinsi :</b> {info['NAME_1']}<br>
<b>Kota/Kabupaten :</b> {info['NAME_2']}<br>
<b>Kecamatan :</b> {info['NAME_3']}<br>
<b>Kelurahan :</b> {info['NAME_4']}
</div>
""", unsafe_allow_html=True)

# AMBIL POI OSM
def ambil_poi_osm(lat, lon, radius_km, kategori):
    tags = {}

    if "Pendidikan" in kategori:
        tags.setdefault("amenity", []).extend(["school", "college", "university"])
    if "Kesehatan" in kategori:
        tags.setdefault("amenity", []).extend(["hospital", "clinic", "pharmacy"])
    if "Ibadah" in kategori:
        tags.setdefault("amenity", []).extend(["mosque", "church", "temple"])
    if "Perdagangan" in kategori:
        tags.setdefault("shop", []).extend(["supermarket", "mall"])
    if "Transportasi" in kategori:
        tags.setdefault("amenity", []).extend(["bus_station", "parking"])

    if not tags:
        return gpd.GeoDataFrame(columns=["nama", "geometry"], crs="EPSG:4326")

    try:
        gdf = ox.features_from_point(
            (lat, lon),
            tags=tags,
            dist=radius_km * 1000
        )
    except Exception:
        return gpd.GeoDataFrame(columns=["nama", "geometry"], crs="EPSG:4326")

    if gdf.empty:
        return gpd.GeoDataFrame(columns=["nama", "geometry"], crs="EPSG:4326")

    gdf = gdf[gdf.geometry.type == "Point"].copy()
    gdf["nama"] = gdf.get("name", "POI").fillna("POI")

    return gdf[["nama", "geometry"]]
# AMBIL DATA POI
poi_gdf = ambil_poi_osm(lat, lon, radius_km, kategori)
# HITUNG JARAK POI
if not poi_gdf.empty:
    poi_gdf["jarak_km"] = [
        geodesic((lat, lon), (g.y, g.x)).km
        for g in poi_gdf.geometry
    ]
else:
    st.info("Tidak ditemukan POI pada radius dan kategori yang dipilih.")

# TABS: PETA & TABEL
tab1, tab2 = st.tabs(["🌍 Peta Interaktif", "📊 Daftar POI"])
# PETA
with tab1:
    st.subheader("Peta Interaktif")

    m = folium.Map(location=[lat, lon], zoom_start=12, tiles="CartoDB Dark_Matter")
    folium.TileLayer("OpenStreetMap").add_to(m)
    folium.TileLayer("CartoDB Positron").add_to(m)

    folium.Marker(
        [lat, lon],
        tooltip="Lokasi Analisis",
        icon=folium.Icon(color="blue")
    ).add_to(m)

    folium.Circle(
        [lat, lon],
        radius=radius_km * 1000,
        color="yellow",
        fill=False,
        weight=2
    ).add_to(m)

    if not poi_gdf.empty:
        cluster = MarkerCluster().add_to(m)

        for _, row in poi_gdf.iterrows():
            folium.Marker(
                [row.geometry.y, row.geometry.x],
                tooltip=f"{row['nama']} ({row['jarak_km']:.2f} km)",
                icon=folium.Icon(color="red")
            ).add_to(cluster)

    folium.LayerControl().add_to(m)
    st_folium(m, height=600, width=1100)

# TABEL POI
with tab2:
    st.subheader("Daftar POI Ditemukan")

    if poi_gdf.empty:
        st.info("Tidak ada POI ditemukan.")
    else:
        st.dataframe(
            poi_gdf[["nama", "jarak_km"]]
            .sort_values("jarak_km")
            .reset_index(drop=True)
        )
