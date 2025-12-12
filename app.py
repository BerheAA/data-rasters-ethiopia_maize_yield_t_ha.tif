
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import plotly.express as px
import rioxarray as rxr
import xarray as xr
import streamlit as st
from rasterstats import zonal_stats


DATA_DIR = Path("data")
RASTER_DIR = DATA_DIR / "rasters"
SHAPE_DIR = DATA_DIR / "shapes"

ET0_RASTER_PATH = RASTER_DIR / "ethiopia_et0_mean_mm_day_5km.tif"
SOILN_RASTER_PATH = RASTER_DIR / "ethiopia_soil_N_supply_kgNha.tif"

CROP_CONFIG = {
    "Maize": {
        "baseline_yield_path": RASTER_DIR / "ethiopia_maize_yield_t_ha.tif",
        "N_uptake": 22.0,
        "NUE_default": 0.50,
    },
    "Wheat": {
        "baseline_yield_path": RASTER_DIR / "ethiopia_wheat_yield_t_ha.tif",
        "N_uptake": 20.0,
        "NUE_default": 0.45,
    },
    "Sorghum": {
        "baseline_yield_path": RASTER_DIR / "ethiopia_sorghum_yield_t_ha.tif",
        "N_uptake": 19.0,
        "NUE_default": 0.45,
    },
    "Barley": {
        "baseline_yield_path": RASTER_DIR / "ethiopia_barley_yield_t_ha.tif",
        "N_uptake": 19.0,
        "NUE_default": 0.42,
    },
}

ADMIN_CONFIG = {
    "Region": {
        "path": SHAPE_DIR / "eth_admin1.shp",
        "name_col": "NAME1_",
    },
    "Zone": {
        "path": SHAPE_DIR / "eth_admin2.shp",
        "name_col": "NAME1_",
    },
    "Woreda": {
        "path": SHAPE_DIR / "eth_admin2.shp",
        "name_col": "NAME1_",
    },
}


@st.cache_data(show_spinner=False)
def load_raster(path: Path):
    if not path.exists():
        st.error(f"Raster not found: {path}. Please check that the file exists in data/rasters.")
        st.stop()
    da = rxr.open_rasterio(path).squeeze()
    return da


@st.cache_data(show_spinner=False)
def load_yield_and_soilN_for_source(
    crop_name: str,
    yield_source: str,
    model_scenario: str | None,
):
    cfg = CROP_CONFIG[crop_name]

    if yield_source == "Baseline raster" or not model_scenario:
        yield_path = cfg["baseline_yield_path"]
    else:
        model_prefix = "apsim" if yield_source == "APSIM scenario" else "dssat"
        fname = f"{model_prefix}_{crop_name.lower()}_{model_scenario}_tha.tif"
        yield_path = RASTER_DIR / fname

    y = load_raster(yield_path)
    soilN = load_raster(SOILN_RASTER_PATH)
    y, soilN = xr.align(y, soilN, join="exact")
    return y, soilN, yield_path


def compute_n_requirement(
    yield_da,
    soilN_da,
    N_uptake,
    NUE,
    manure_N=0.0,
    legume_N=0.0,
):
    N_demand = yield_da * float(N_uptake)
    N_supply = soilN_da + float(manure_N) + float(legume_N)
    N_req = (N_demand - N_supply) / float(NUE)

    N_req = N_req.clip(min=0)
    N_req = N_req.where(np.isfinite(N_req))
    N_req.name = "N_fert_req_kgN_ha"
    N_req.rio.write_crs(yield_da.rio.crs, inplace=True)
    return N_req


def _auto_detect_name_column(gdf, preferred):
    cols = list(gdf.columns)
    if preferred in cols:
        return preferred
    for cand in ["NAME1_", "NAME_1", "NAME", "ADM1_NAME", "ADM2_NAME", "ADM_NAME"]:
        if cand in cols:
            return cand
    for c in cols:
        if c != "geometry":
            return c
    raise ValueError("No suitable name column found in admin shapefile.")


@st.cache_data(show_spinner=False)
def load_admin_geometries(admin_level: str):
    cfg = ADMIN_CONFIG[admin_level]
    shp_path = cfg["path"]
    preferred = cfg.get("name_col")
    if not shp_path.exists():
        st.error(f"Shapefile for {admin_level} not found: {shp_path}")
        st.stop()
    gdf = gpd.read_file(shp_path)
    name_col = _auto_detect_name_column(gdf, preferred)
    if name_col != preferred:
        st.warning(
            f"For {admin_level}, preferred name_col '{preferred}' not found. "
            f"Using '{name_col}' instead."
        )
    return gdf, name_col


def compute_zonal_stats(N_req_da, admin_level: str):
    tmp_tif = RASTER_DIR / "_tmp_nreq_for_zonal.tif"
    N_req_da.rio.to_raster(tmp_tif)

    gdf, name_col = load_admin_geometries(admin_level)

    zs = zonal_stats(
        vectors=gdf,
        raster=str(tmp_tif),
        stats=["mean", "min", "max", "sum"],
        geojson_out=True,
        nodata=0,
    )
    gdf_stats = gpd.GeoDataFrame.from_features(zs)

    gdf_stats["admin_name"] = gdf_stats[name_col]
    gdf_stats["mean_Nreq_kgN_ha"] = gdf_stats["mean"]
    gdf_stats["min_Nreq_kgN_ha"] = gdf_stats["min"]
    gdf_stats["max_Nreq_kgN_ha"] = gdf_stats["max"]
    gdf_stats["sum_Nreq_kgN"] = gdf_stats["sum"]

    keep_cols = [
        "admin_name",
        "mean_Nreq_kgN_ha",
        "min_Nreq_kgN_ha",
        "max_Nreq_kgN_ha",
        "sum_Nreq_kgN",
        "geometry",
    ]
    return gdf_stats[keep_cols]


def make_raster_quicklook(da, title=None):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5, 4))
    da.plot(ax=ax)
    if title:
        ax.set_title(title)
    plt.tight_layout()
    return fig


def plot_choropleth_from_stats(
    gdf_stats,
    value_col="mean_Nreq_kgN_ha",
    title="",
):
    geojson = json.loads(gdf_stats.to_json())
    fig = px.choropleth(
        gdf_stats,
        geojson=geojson,
        locations="admin_name",
        featureidkey="properties.admin_name",
        color=value_col,
        projection="mercator",
        labels={value_col: "Mean N req (kg N/ha)"},
        title=title,
    )
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(margin=dict(r=0, t=40, l=0, b=0))
    return fig


def plot_bar_charts(gdf_stats, admin_level, crop):
    df = gdf_stats.drop(columns="geometry").copy()
    df_sorted = df.sort_values("mean_Nreq_kgN_ha", ascending=False)
    df_top = df_sorted.head(15)

    fig_mean = px.bar(
        df_top,
        x="admin_name",
        y="mean_Nreq_kgN_ha",
        labels={"admin_name": admin_level, "mean_Nreq_kgN_ha": "Mean N req (kg N/ha)"},
        title=f"{crop}: Mean N requirement by {admin_level} (top 15)",
    )
    fig_mean.update_layout(xaxis_tickangle=-45, margin=dict(b=120, t=40))

    fig_sum = px.bar(
        df_top,
        x="admin_name",
        y="sum_Nreq_kgN",
        labels={"admin_name": admin_level, "sum_Nreq_kgN": "Total N req (kg N)"},
        title=f"{crop}: Total N requirement by {admin_level} (top 15)",
    )
    fig_sum.update_layout(xaxis_tickangle=-45, margin=dict(b=120, t=40))

    return fig_mean, fig_sum


st.set_page_config(
    page_title="Ethiopia ET₀ & N Requirement Dashboard",
    layout="wide",
)

st.title("🌍 Ethiopia: ET₀ & Gridded Fertilizer N Requirement Explorer")

st.sidebar.header("Scenario controls")

crop = st.sidebar.selectbox("Crop", list(CROP_CONFIG.keys()))
cfg_crop = CROP_CONFIG[crop]

yield_source = st.sidebar.selectbox(
    "Yield source",
    ["Baseline raster", "APSIM scenario", "DSSAT scenario"],
)

model_scenario = None
if yield_source != "Baseline raster":
    model_scenario = st.sidebar.text_input(
        "Model scenario ID (used in raster filename)",
        value="scenA",
        help="Must match the suffix used when rasterizing APSIM/DSSAT outputs, e.g. 'rcp45_2050'.",
    )

yield_factor = st.sidebar.slider(
    "Target yield multiplier",
    min_value=0.5,
    max_value=1.5,
    value=1.0,
    step=0.1,
)

N_uptake = st.sidebar.slider(
    "N uptake per ton of grain (kg N/t)",
    min_value=15.0,
    max_value=30.0,
    value=float(cfg_crop["N_uptake"]),
    step=0.5,
)

NUE = st.sidebar.slider(
    "N use efficiency (NUE)",
    min_value=0.30,
    max_value=0.80,
    value=float(cfg_crop["NUE_default"]),
    step=0.02,
)

manure_N = st.sidebar.slider(
    "Manure N supply (kg N/ha)",
    min_value=0,
    max_value=100,
    value=0,
    step=5,
)

legume_N = st.sidebar.slider(
    "Legume N credit (kg N/ha)",
    min_value=0,
    max_value=100,
    value=0,
    step=5,
)

admin_level = st.sidebar.selectbox(
    "Admin level for summary",
    ["Region", "Zone", "Woreda"],
)

show_et0 = st.sidebar.checkbox("Show ET₀ quicklook map", value=False)

st.sidebar.markdown("---")
st.sidebar.caption(
    "Scenario = crop + yield source + yield multiplier + NUE + manure + legume N.\n"
    "All maps & tables update to match."
)

with st.spinner("Loading yield & soil N and computing N requirement..."):
    yield_da, soilN_da, yield_path_used = load_yield_and_soilN_for_source(
        crop, yield_source, model_scenario
    )
    yield_scenario = yield_da * yield_factor
    yield_scenario.name = f"{crop}_yield_target_scenario_tha"

    N_req_da = compute_n_requirement(
        yield_scenario,
        soilN_da,
        N_uptake=N_uptake,
        NUE=NUE,
        manure_N=manure_N,
        legume_N=legume_N,
    )

with st.spinner("Computing zonal statistics..."):
    gdf_stats = compute_zonal_stats(N_req_da, admin_level)
    df_stats_table = gdf_stats.drop(columns="geometry").copy()
    df_stats_sorted = df_stats_table.sort_values("mean_Nreq_kgN_ha", ascending=False)

tab_map, tab_table, tab_assumptions = st.tabs(["🗺️ Map", "📊 Table & Bars", "⚙️ Assumptions"])

with tab_map:
    st.subheader(f"{crop}: Mean N requirement (kg N/ha) by {admin_level}")
    fig_choro = plot_choropleth_from_stats(
        gdf_stats,
        value_col="mean_Nreq_kgN_ha",
        title=f"{crop} N requirement (kg N/ha) – {admin_level}",
    )
    st.plotly_chart(fig_choro, use_container_width=True)

    if show_et0:
        st.subheader("ET₀ mean (mm/day) – quicklook")
        if ET0_RASTER_PATH.exists():
            et0_da = load_raster(ET0_RASTER_PATH)
            fig_et0 = make_raster_quicklook(et0_da, title="ET₀ mean (mm/day)")
            st.pyplot(fig_et0)
        else:
            st.warning("ET₀ raster not found. Generate it first with your GEE script.")

with tab_table:
    st.subheader(f"{crop}: N requirement statistics by {admin_level}")
    st.dataframe(df_stats_sorted, use_container_width=True)

    st.download_button(
        label=f"Download {admin_level} N requirement stats (CSV)",
        data=df_stats_sorted.to_csv(index=False),
        file_name=f"ethiopia_{crop.lower()}_{admin_level.lower()}_Nreq_stats.csv",
        mime="text/csv",
    )

    st.markdown("---")
    st.subheader(f"{crop}: Bar charts (top 15 {admin_level}s)")

    fig_mean, fig_sum = plot_bar_charts(gdf_stats, admin_level, crop)
    st.plotly_chart(fig_mean, use_container_width=True)
    st.plotly_chart(fig_sum, use_container_width=True)

with tab_assumptions:
    st.subheader("Model assumptions & inputs")

    st.markdown("### 1. N requirement equation")
    st.latex(
        r"""
        N_{\text{fert,req}} = 
        \max\left[
          0,\,
          \frac{
            Y_{\text{target}} \cdot N_{\text{uptake}} 
            - (N_{\text{soil}} + N_{\text{manure}} + N_{\text{legume}})
          }{\text{NUE}}
        \right]
        """
    )

    st.markdown("### 2. Current scenario values")
    st.json(
        {
            "crop": crop,
            "yield_source": yield_source,
            "yield_raster_used": str(yield_path_used),
            "yield_multiplier": float(yield_factor),
            "N_uptake_kgN_per_t": float(N_uptake),
            "NUE": float(NUE),
            "manure_N_kg_ha": int(manure_N),
            "legume_N_kg_ha": int(legume_N),
            "admin_level": admin_level,
        }
    )

    st.markdown("### 3. Data sources (to document)")
    st.write("- Yield surfaces: baseline / APSIM / DSSAT rasters (t/ha).")
    st.write("- Soil N supply: AfSIS/SoilGrids + mineralization model or placeholder.")
    st.write("- ET₀: ERA5-Land multi-year mean via GEE.")
    st.write("- Admin boundaries: AgroMaps ETH admin1/admin2, CSA, or other official sources.")

st.success("Scenario computed. Explore different yield sources, APSIM/DSSAT scenarios, and N assumptions.")
