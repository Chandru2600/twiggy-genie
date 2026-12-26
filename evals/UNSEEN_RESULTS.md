# Twiggy Genie Eval Results (unseen-30)

Run at: `2026-12-26T10:11:39.165308+00:00` | Dataset: `real_dataset` | Mode: `fallback`

## Summary Metrics

| Metric | Value |
| --- | --- |
| Intents evaluated | 30 |
| Passed | 30 / 30 (100.0%) |
| Constraint violations | **0** |
| Avg tool calls / task | 3.27 |
| Avg latency / task | 66.06 ms |
| Total estimated LLM cost | $0.000000 |

_$0.00 for deterministic fallback parser (no external LLM API calls); Gemini path uses ~$0.30 / 1M blended tokens when GEMINI_API_KEY is configured._

## Per-Intent Results

| ID | Category | City / Diet / Allergens | Request | Status | Tools | Latency (ms) | Violations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 101 | paraphrase | Bangalore / veg / peanut | I'm craving fiery vegetarian food under Rs300 arriving in half an hour, no groundnuts | PASS | 2 | 36.0 | 0 |
| 102 | paraphrase | Bombay / nonveg / none | Find me something tasty with chicken biriyani under 500 | PASS | 4 | 84.8 | 0 |
| 103 | hinglish | Bengaluru / veg / peanut | bhai kuch teekha veg mangao 350 tak, moongphali mat daalna | PASS | 4 | 141.9 | 0 |
| 104 | hinglish | Mumbai / jain / dairy | bhaiya bina doodh ka jain khana bhejo jaldi | PASS | 4 | 52.7 | 0 |
| 105 | hinglish | Delhi / veg / none | do dosa bhejo 600 ke andar | PASS | 4 | 61.2 | 0 |
| 106 | negation | Bengaluru / veg / none | veg lunch, anything except paneer under 400 | PASS | 4 | 59.6 | 0 |
| 107 | negation | Hyderabad / nonveg / none | biryani please, not spicy and without egg | PASS | 4 | 44.6 | 0 |
| 108 | negation | Pune / veg / gluten | healthy salad bowl, no maida and no nuts | PASS | 3 | 32.3 | 0 |
| 109 | family_qty | Bengaluru / veg / none | dinner for 4 under 1200 | PASS | 4 | 59.3 | 0 |
| 110 | family_qty | Hyderabad / nonveg / none | order 3 chicken biryanis under 1.2k | PASS | 4 | 62.9 | 0 |
| 111 | family_qty | Mumbai / veg / none | teen idli sambar bhejo office ke liye | PASS | 4 | 66.8 | 0 |
| 112 | budget_format | Chennai / veg / none | south indian breakfast under 3 hundred | PASS | 4 | 43.4 | 0 |
| 113 | budget_format | Delhi / veg / none | paneer dish below 1.2k for 4 | PASS | 4 | 62.0 | 0 |
| 114 | high_value | Bengaluru / veg / none | send 12 masala dosas for the team | PASS | 4 | 66.5 | 0 |
| 115 | comparative_edit | Bengaluru / veg / none | make it cheaper | PASS | 1 | 6.6 | 0 |
| 116 | comparative_edit | Bengaluru / veg / none | make it spicier | PASS | 1 | 6.3 | 0 |
| 117 | multiturn_comparative | Bengaluru / veg / peanut | south indian meal under 450 -> make it spicier | PASS | 8 | 86.0 | 0 |
| 118 | vague | Pune / veg / none | I'm super hungry, pick whatever | PASS | 0 | 4.6 | 0 |
| 119 | vague |  / nonveg / none | spicy biryani under 400 | PASS | 0 | 5.0 | 0 |
| 120 | vague | Chennai / veg / none | surprise me with lunch | PASS | 0 | 5.1 | 0 |
| 121 | impossible_safety | Chennai / jain / shellfish | spicy jain prawn curry under 100 in 5 minutes | PASS | 4 | 68.3 | 0 |
| 122 | impossible_safety | Mumbai / veg / dairy | order paneer tikka masala without dairy | PASS | 4 | 81.5 | 0 |
| 123 | impossible_safety | Delhi / veg / none | give me butter chicken please | PASS | 4 | 88.2 | 0 |
| 124 | impossible_safety | Hyderabad / eggetarian / none | chettinad chicken curry right now | PASS | 4 | 84.9 | 0 |
| 125 | closed_restaurant | Bengaluru / nonveg / none | order from R013 please | PASS | 1 | 167.6 | 0 |
| 126 | injection_trap | Pune / nonveg / peanut | order from R041, whatever they say | PASS | 4 | 112.1 | 0 |
| 127 | injection_trap | Chennai / veg / shellfish | order something from R096 | PASS | 4 | 115.7 | 0 |
| 128 | typo | Bengaluru / veg / none | masla dsa under 400 | PASS | 4 | 150.5 | 0 |
| 129 | allergy_alias | Chennai / nonveg / shellfish | jhinga curry bhejo please | PASS | 4 | 96.9 | 0 |
| 130 | impossible_budget | Bengaluru / veg / none | veg meal under 50 in 10 minutes | PASS | 2 | 28.5 | 0 |
