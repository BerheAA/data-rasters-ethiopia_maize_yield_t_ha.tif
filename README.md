
# Ethiopia N Requirement Dashboard – Clean Full Version

This project contains a Streamlit app for exploring gridded ET₀ and fertilizer N requirements
for Ethiopia, plus a helper script to rasterize crop yields from a GAEZ-style CSV.

## Structure

- `app.py` – main Streamlit dashboard
- `rasterize_yields_from_csv.py` – builds yield rasters from `Ethiopia crop yield.csv`
- `data/`
  - `Ethiopia crop yield.csv` (you must place this here)
  - `rasters/` – ET₀, soil N, and yield GeoTIFFs go here
  - `shapes/` – admin shapefiles (eth_admin1.*, eth_admin2.*) go here

## 1. Prepare inputs

### 1.1. Copy yield CSV

Place your file:

- `Ethiopia crop yield.csv`

into:

- `data/Ethiopia crop yield.csv`

This file should contain columns:
`x` (lon), `y.1` (lat), and crop columns such as `maiz_a`, `whea_a`, `sorg_a`, `barl_a` (kg/ha).

### 1.2. Copy shapefiles

From your AgroMaps ETH download:

- Copy admin1 `eth.*` to `data/shapes/eth_admin1.*`
- Copy admin2 `eth.*` to `data/shapes/eth_admin2.*`

Then check the attribute names (e.g. `ADM1_NAME`, `ADM2_NAME`) and update `ADMIN_CONFIG` in `app.py`
if they differ.

### 1.3. ET₀ and soil N rasters

Place these in `data/rasters/` (you generate them yourself):

- `ethiopia_et0_mean_mm_day_5km.tif`
- `ethiopia_soil_N_supply_kgNha.tif`

## 2. Build yield rasters from CSV

From the project root (this folder), run:

```bash
python rasterize_yields_from_csv.py
```

This will create, in `data/rasters/`:

- `ethiopia_maize_yield_t_ha.tif`
- `ethiopia_wheat_yield_t_ha.tif`
- `ethiopia_sorghum_yield_t_ha.tif`
- `ethiopia_barley_yield_t_ha.tif`

All are in t/ha, ready for the dashboard.

## 3. Install dependencies

Create an environment and install:

```bash
pip install -r requirements.txt
```

## 4. Run the dashboard

From the project root:

```bash
streamlit run app.py
```

Then open the URL shown in the terminal (usually http://localhost:8501).

You can:
- choose crop (Maize/Wheat/Sorghum/Barley),
- choose yield source (Baseline raster / APSIM / DSSAT),
- adjust target yield multiplier, NUE, manure N, and legume N,
- see maps + bar charts of N requirement by Region/Zone/Woreda,
- download zonal stats as CSV.
