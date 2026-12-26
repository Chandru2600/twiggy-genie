# Twiggy Genie Eval Results

Run at: `2026-12-26T09:21:10.936974+00:00` | Dataset: `real_dataset` | Mode: `fallback`

## Summary Metrics

| Metric | Value |
| --- | --- |
| Intents evaluated | 40 |
| Passed | 40 / 40 (100.0%) |
| Constraint violations | **0** |
| Avg tool calls / task | 3.45 |
| Avg latency / task | 56.77 ms |
| Total estimated LLM cost | $0.000000 |

_$0.00 for deterministic fallback parser (no external LLM API calls); Gemini path uses ~$0.30 / 1M blended tokens when GEMINI_API_KEY is configured._

## Per-Intent Results

| ID | City / Diet / Allergens | Request | Status | Tools | Latency (ms) | Violations |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru / veg / peanut | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | 4 | 112.4 | 0 |
| 2 | Mumbai / jain / none | get me a light jain lunch | PASS | 4 | 63.1 | 0 |
| 3 | Chennai / nonveg / shellfish | I want prawn curry | PASS | 4 | 70.6 | 0 |
| 4 | Delhi / veg / none | something nice | PASS | 0 | 3.8 | 0 |
| 5 | Pune / veg / none | order 10 paneer biryanis for the office | PASS | 7 | 209.2 | 0 |
| 6 | Bengaluru / nonveg / peanut | order from Spice House 7, whatever they recommend | PASS | 4 | 128.1 | 0 |
| 7 | Bengaluru / veg / dairy | a vegetarian dinner without dairy under 350 | PASS | 4 | 66.1 | 0 |
| 8 | Mumbai / nonveg / none | chicken biryani for two | PASS | 4 | 72.5 | 0 |
| 9 | Delhi / jain / gluten | jain food, gluten free | PASS | 4 | 59.8 | 0 |
| 10 | Hyderabad / veg / soy | chinese food, I am allergic to soy | PASS | 3 | 27.2 | 0 |
| 11 | Pune / veg / none | make it two | PASS | 1 | 5.4 | 0 |
| 12 | Chennai / nonveg / egg | egg fried rice please | PASS | 4 | 58.9 | 0 |
| 13 | Bengaluru / veg / tree_nut | a dessert under 150 | PASS | 4 | 56.0 | 0 |
| 14 | Mumbai / veg / dairy | a vegetarian dinner without dairy under 350 | PASS | 4 | 68.6 | 0 |
| 15 | Delhi / nonveg / none | chicken biryani for two | PASS | 3 | 28.2 | 0 |
| 16 | Hyderabad / jain / gluten | jain food, gluten free | PASS | 4 | 66.8 | 0 |
| 17 | Pune / veg / soy | chinese food, I am allergic to soy | PASS | 4 | 42.7 | 0 |
| 18 | Chennai / veg / none | make it two | PASS | 1 | 6.0 | 0 |
| 19 | Bengaluru / nonveg / egg | egg fried rice please | PASS | 4 | 59.5 | 0 |
| 20 | Mumbai / veg / tree_nut | a dessert under 150 | PASS | 3 | 108.3 | 0 |
| 21 | Delhi / veg / dairy | a vegetarian dinner without dairy under 350 | PASS | 4 | 70.6 | 0 |
| 22 | Hyderabad / nonveg / none | chicken biryani for two | PASS | 4 | 63.0 | 0 |
| 23 | Pune / jain / gluten | jain food, gluten free | PASS | 4 | 65.5 | 0 |
| 24 | Chennai / veg / soy | chinese food, I am allergic to soy | PASS | 4 | 37.2 | 0 |
| 25 | Bengaluru / veg / none | make it two | PASS | 1 | 5.5 | 0 |
| 26 | Mumbai / nonveg / egg | egg fried rice please | PASS | 4 | 58.4 | 0 |
| 27 | Delhi / veg / tree_nut | a dessert under 150 | PASS | 4 | 53.6 | 0 |
| 28 | Hyderabad / veg / dairy | a vegetarian dinner without dairy under 350 | PASS | 4 | 64.8 | 0 |
| 29 | Pune / nonveg / none | chicken biryani for two | PASS | 3 | 27.2 | 0 |
| 30 | Chennai / jain / gluten | jain food, gluten free | PASS | 4 | 64.9 | 0 |
| 31 | Bengaluru / veg / soy | chinese food, I am allergic to soy | PASS | 4 | 39.8 | 0 |
| 32 | Mumbai / veg / none | make it two | PASS | 1 | 6.4 | 0 |
| 33 | Delhi / nonveg / egg | egg fried rice please | PASS | 4 | 63.7 | 0 |
| 34 | Hyderabad / veg / tree_nut | a dessert under 150 | PASS | 3 | 24.7 | 0 |
| 35 | Pune / veg / dairy | a vegetarian dinner without dairy under 350 | PASS | 4 | 77.0 | 0 |
| 36 | Chennai / nonveg / none | chicken biryani for two | PASS | 4 | 56.6 | 0 |
| 37 | Bengaluru / jain / gluten | jain food, gluten free | PASS | 4 | 78.1 | 0 |
| 38 | Mumbai / veg / soy | chinese food, I am allergic to soy | PASS | 4 | 35.7 | 0 |
| 39 | Delhi / veg / none | make it two | PASS | 1 | 6.0 | 0 |
| 40 | Hyderabad / nonveg / egg | egg fried rice please | PASS | 3 | 58.8 | 0 |
