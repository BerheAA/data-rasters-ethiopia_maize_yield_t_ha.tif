
"""
rasterize_yields_from_csv.py

Reads:
    data/Ethiopia crop yield.csv   (GAEZ-style grid: x, y.1, crop columns)

Writes:
    GeoTIFF rasters in data/rasters/ for multiple crops (t/ha).

Assumptions:
- CSV has columns:
    x      = longitude (deg)
    y.1    = latitude (deg)
    whea_a = wheat yield (kg/ha)
    maiz_a = maize yield (kg/ha)
    sorg_a = sorghum yield (kg/ha)
    barl_a = barley yield (kg/ha)
- Unit is kg/ha, so we divide by 1000 to get t/ha.
"""

import numpy as np
import pandas as pd
from pathlib import Path
import rasterio
from rasterio.transform import Affine

# ---------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent

# Input CSV (place your file here with this exact name)
CSV_PATH = PROJECT_ROOT / "data" / "Ethiopia crop yield.csv"

# Output folder for rasters
RASTER_DIR = PROJECT_ROOT / "data" / "rasters"

# Which crops to rasterize: CSV column name (kg/ha) -> output file (t/ha)
CROP_SPECS = {
    "maize": {
        "col": "maiz_a",
        "outfile": "ethiopia_maize_yield_t_ha.tif",
    },
    "wheat": {
        "col": "whea_a",
        "outfile": "ethiopia_wheat_yield_t_ha.tif",
    },
    "sorghum": {
        "col": "sorg_a",
        "outfile": "ethiopia_sorghum_yield_t_ha.tif",
    },
    "barley": {
        "col": "barl_a",
        "outfile": "ethiopia_barley_yield_t_ha.tif",
    },
    # Add more if needed, e.g. "teff": {"col": "teff_a", "outfile": "ethiopia_teff_yield_t_ha.tif"},
}


# ---------------------------------------------------------------------
# CORE FUNCTIONS
# ---------------------------------------------------------------------

def make_raster_from_points(df: pd.DataFrame, value_col: str, out_path: Path) -> Path:
    """Rasterize a single column from x,y.1 grid to a GeoTIFF."
    """
    xs = np.sort(df["x"].unique())
    ys = np.sort(df["y.1"].unique())

    dx = float(np.median(np.diff(xs)))
    dy = float(np.median(np.diff(ys)))

    width = len(xs)
    height = len(ys)

    print(f"  Grid resolution: dx={dx:.6f}, dy={dy:.6f}")
    print(f"  Grid size: width={width}, height={height}")

    # From centers to edges
    min_x = xs.min() - dx / 2.0
    max_y = ys.max() + dy / 2.0

    transform = Affine(dx, 0, min_x,
                       0, -dy, max_y)

    data = np.full((height, width), np.nan, dtype="float32")

    x_to_col = {x: i for i, x in enumerate(xs)}
    y_to_row = {y: i for i, y in enumerate(ys)}

    print(f"  Filling raster from '{value_col}'...")
    for _, r in df.iterrows():
        xv = r["x"]
        yv = r["y.1"]
        j = x_to_col.get(xv)
        i = y_to_row.get(yv)
        if j is None or i is None:
            continue
        data[i, j] = r[value_col]

    # Flip so north is up
    data = np.flipud(data)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"  Writing GeoTIFF to {out_path} ...")
    with rasterio.open(
        out_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=np.nan,
    ) as dst:
        dst.write(data, 1)

    return out_path


# ---------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------

def main():
    print(f"Reading CSV: {CSV_PATH}")
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

    df = pd.read_csv(CSV_PATH)

    # Filter to Ethiopia if iso3 present
    iso_cols = [c for c in df.columns if c.lower() in ("iso3", "iso")]
    if iso_cols:
        iso_col = iso_cols[0]
        df = df[df[iso_col] == "ETH"].copy()
        print(f"  Filtered to ETH, rows: {len(df)}")

    if "x" not in df.columns or "y.1" not in df.columns:
        raise ValueError("Expected 'x' and 'y.1' columns in CSV for lon/lat.")

    for crop_name, spec in CROP_SPECS.items():
        col = spec["col"]
        outfile = spec["outfile"]

        if col not in df.columns:
            print(f"Skipping {crop_name}: column '{col}' not in CSV.")
            continue

        print(f"\n=== Rasterizing {crop_name} from '{col}' (kg/ha -> t/ha) ===")
        df_copy = df.copy()
        df_copy[col] = df_copy[col] * 0.001  # kg/ha -> t/ha

        out_path = RASTER_DIR / outfile
        make_raster_from_points(df_copy, col, out_path)
        print(f"Done {crop_name}: {out_path}")

    print("\nAll requested crops processed.")


if __name__ == "__main__":
    main()
