import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
import osmnx as ox
from geopy.distance import geodesic

# ======================================================
# CONFIG
# ======================================================
st.set_page_config(
    page_title="WebGIS Analisis Lokasi – Jawa Barat",
    layout="wide"
)

# ======================================================
# LOAD DATA
# ======================================================
@st.cache_data
def load_gadm():
    kec = gpd.read_file("data/gadm36_IDN_3_JABAR.geojson")
    kel = gpd.read_file("data/gadm36_IDN_4_JABAR.geojson")
    return kec, kel


kec_gdf, kel_gdf = load_gadm()

# ======================================================
# BUILD LOKASI CEPAT (KOTA/KAB)
# ======================================================
@st.cache_data
def build_kota_locations(_kec_gdf):
    lokasi = {}
    for kota in sorted(_kec_gdf["NAME_2"].unique()):
        subset = _kec_gdf[_kec_gdf["NAME_2"] == kota]
        centroid = subset.geometry.unary_union.centroid
        lokasi[kota] = (centroid.y, centroid.x)
    return lokasi


kota_locations = build_kota_locations(kec_gdf)

# ======================================================
# SIDEBAR – INPUT LOKASI
# ======================================================
st.sidebar.title("Pengaturan Lokasi")

metode = st.sidebar.radio(
    "Metode input lokasi",
    ["Lokasi Cepat", "Input Manual"]
)

if metode == "Lokasi Cepat":
    kota_aktif = st.sidebar.selectbox(
        "Pilih Kota/Kabupaten",
        sorted(kota_locations.keys())
    )
    lat, lon = kota_locations[kota_aktif]

else:
    lat = st.sidebar.number_input(
        "Latitude",
        value=-6.900000,
        format="%.6f"
    )
    lon = st.sidebar.number_input(
        "Longitude",
        value=107.600000,
        format="%.6f"
    )

    # cari kota terdekat dari input manual
    kota_aktif = (
        kec_gdf
        .distance(gpd.points_from_xy([lon], [lat])[0])
        .idxmin()
    )
    kota_aktif = kec_gdf.loc[kota_aktif, "NAME_2"]

radius_km = st.sidebar.slider(
    "Radius Analisis (km)",
    1.0, 20.0, 5.0, 0.5
)

kategori = st.sidebar.multiselect(
    "Kategori Lokasi (POI)",
    ["Pendidikan", "Kesehatan", "Ibadah", "Perdagangan", "Transportasi"]
)

# ======================================================
# INFORMASI ADMINISTRATIF (FILTER BENAR)
# ======================================================
st.title("WebGIS Analisis Lokasi – Jawa Barat")
st.subheader("Informasi Administratif")

# FILTER KECAMATAN BERDASARKAN KOTA
kec_filtered = kec_gdf[kec_gdf["NAME_2"] == kota_aktif]
kec_list = sorted(kec_filtered["NAME_3"].unique())

kec_sel = st.selectbox(
    "Kecamatan",
    kec_list
)

# FILTER KELURAHAN BERDASARKAN KECAMATAN
kel_filtered = kel_gdf[
    (kel_gdf["NAME_2"] == kota_aktif) &
    (kel_gdf["NAME_3"] == kec_sel)
]

kel_list = sorted(kel_filtered["NAME_4"].unique())

kel_sel = st.selectbox(
    "Kelurahan",
    kel_list
)

info = kel_filtered[kel_filtered["NAME_4"] == kel_sel].iloc[0]

st.markdown(
    f"""
**Provinsi:** {info['NAME_1']}  
**Kota/Kabupaten:** {info['NAME_2']}  
**Kecamatan:** {info['NAME_3']}  
**Kelurahan:** {info['NAME_4']}
"""
)

# ======================================================
# AMBIL POI OSM
# ======================================================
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

    # Jika user belum pilih kategori
    if not tags:
        return gpd.GeoDataFrame(
            columns=["nama", "geometry"],
            crs="EPSG:4326"
        )

    try:
        gdf = ox.features_from_point(
            (lat, lon),
            tags=tags,
            dist=radius_km * 1000
        )
    except Exception:
        # TIDAK ADA POI → kembalikan GeoDataFrame kosong
        return gpd.GeoDataFrame(
            columns=["nama", "geometry"],
            crs="EPSG:4326"
        )

    if gdf.empty:
        return gpd.GeoDataFrame(
            columns=["nama", "geometry"],
            crs="EPSG:4326"
        )

    gdf = gdf[gdf.geometry.type == "Point"].copy()
    gdf["nama"] = gdf.get("name", "POI").fillna("POI")

    return gdf[["nama", "geometry"]]



poi_gdf = ambil_poi_osm(lat, lon, radius_km, kategori)

if poi_gdf.empty:
    st.info("Tidak ditemukan POI pada radius dan kategori yang dipilih.")

if not poi_gdf.empty:
    poi_gdf["jarak_km"] = [
        geodesic((lat, lon), (g.y, g.x)).km
        for g in poi_gdf.geometry
    ]

# ======================================================
# PETA
# ======================================================
st.subheader("Peta Interaktif")

m = folium.Map(location=[lat, lon], zoom_start=12)

folium.Marker(
    [lat, lon],
    tooltip="Lokasi Analisis",
    icon=folium.Icon(color="blue")
).add_to(m)

folium.Circle(
    [lat, lon],
    radius=radius_km * 1000,
    color="blue",
    fill=False
).add_to(m)

for _, row in poi_gdf.iterrows():
    folium.Marker(
        [row.geometry.y, row.geometry.x],
        tooltip=f"{row['nama']} ({row['jarak_km']:.2f} km)",
        icon=folium.Icon(color="red")
    ).add_to(m)

st_folium(m, height=600, width=1100)
