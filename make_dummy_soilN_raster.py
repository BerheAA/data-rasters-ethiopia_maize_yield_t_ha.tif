import numpy as np
import rasterio
from pathlib import Path

# Project root = folder where this script and app.py live
PROJECT_ROOT = Path(__file__).resolve().parent

RASTER_DIR = PROJECT_ROOT / "data" / "rasters"

# Use maize raster as template for shape, grid, CRS
MAIZE_RASTER = RASTER_DIR / "ethiopia_maize_yield_t_ha.tif"
SOILN_RASTER = RASTER_DIR / "ethiopia_soil_N_supply_kgNha.tif"

# Option 2: zero soil N everywhere
CONSTANT_SOIL_N = 0.0   # kg N/ha

def main():
    if not MAIZE_RASTER.exists():
        raise FileNotFoundError(f"Template raster not found: {MAIZE_RASTER}")

    print(f"Reading template raster: {MAIZE_RASTER}")
    with rasterio.open(MAIZE_RASTER) as src:
        meta = src.meta.copy()
        height, width = src.height, src.width

    print(f"Creating soil N raster = {CONSTANT_SOIL_N} kg N/ha everywhere")
    data = np.full((height, width), CONSTANT_SOIL_N, dtype="float32")

    meta.update(
        dtype="float32",
        count=1,
        nodata=None,
    )

    SOILN_RASTER.parent.mkdir(parents=True, exist_ok=True)
    print(f"Writing new soil N raster to: {SOILN_RASTER}")

    with rasterio.open(SOILN_RASTER, "w", **meta) as dst:
        dst.write(data, 1)

    print("Done!")

if __name__ == "__main__":
    main()
