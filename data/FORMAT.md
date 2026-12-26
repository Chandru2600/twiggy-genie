# Twiggy Genie Dataset Directory

Currently loaded with the **real India AI Open Round 2 dataset (v1)** (`restaurants.json`, `restaurants.csv`, `dishes.json`, `dishes.csv`, `intents.json`). The original dataset README is preserved as `DATASET_README.md`.

## Replacing or Updating the Dataset

Drop updated `restaurants.json` (or `.csv`) and `dishes.json` (or `.csv`) into this directory and run:

```bash
backend/.venv/bin/python scripts/reseed.py
```

The loader in `backend/app/seed.py` accepts JSON (preferred) or CSV and auto-detects common column aliases:

- **Restaurants**: `id`/`restaurant_id`, `name`/`restaurant_name`, `city`, `cuisine`/`cuisines`, `description`/`desc`, `lat`/`latitude`, `lng`/`lon`/`longitude`, `rating`, `open_hours`/`opening_hours`, `is_open`/`open`, `price_band`/`price_tier`.
- **Dishes**: `id`/`dish_id`, `restaurant_id`/`rest_id`, `name`/`dish_name`, `veg_type`/`diet_type` (or `is_veg` + `contains_egg`), `jain_friendly`/`is_jain_friendly`/`jain`, `spice_level`/`spice`, `allergens` (JSON list or `;`/`,`-separated string), `price`/`unit_price`, `prep_minutes`/`prep_time_minutes`/`prep_time`, `rating`, `is_available`/`available`.

If this directory has no dataset files, the app automatically generates a clearly marked **synthetic fallback** (120 restaurants, 3,000 dishes) so local startup never fails.
