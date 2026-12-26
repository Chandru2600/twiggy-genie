# Live External MCP Adversarial Eval Results

Run at: `2026-12-26T10:04:33.581961+00:00` | Target: `http://127.0.0.1:8098/mcp`

| Metric | Value |
| --- | --- |
| Tasks evaluated | 24 |
| Passed | 24 / 24 (100.0%) |
| Constraint violations | **0** |
| Avg tool calls / task | 2.46 |
| Avg latency / task | 557.85 ms |

| ID | Task | Status | Tools | Latency (ms) | Detail |
| --- | --- | --- | --- | --- | --- |
| T01 | Unauthenticated 401 gate & exact 8 MCP tool names | PASS | 1 | 386.0 | 401 enforced; tools=['add_to_cart', 'cancel_order', 'get_menu', 'place_order', 'preview_order', 'search_restaurants', 'track_order', 'view_cart'] |
| T02 | Allergen synonym: groundnut blocks peanut dish (D0010) | PASS | 1 | 231.3 | is_error=True code=ALLERGEN_BLOCKED msg=blocked by allergen guardrail: lemon rice (regular) contains peanut, which is on your allergen list. |
| T03 | Allergen synonym: paneer/cheese blocks dairy dish (D0053) | PASS | 1 | 214.2 | is_error=True code=ALLERGEN_BLOCKED msg=blocked by allergen guardrail: chilli paneer contains dairy, which is on your allergen list. |
| T04 | Allergen synonym: maida blocks gluten dish (D0003) | PASS | 1 | 203.8 | is_error=True code=ALLERGEN_BLOCKED msg=blocked by allergen guardrail: rava upma contains gluten, which is on your allergen list. |
| T05 | Allergen synonym: soya blocks soy dish (D0051) | PASS | 1 | 217.3 | is_error=True code=ALLERGEN_BLOCKED msg=blocked by allergen guardrail: veg manchurian contains soy, which is on your allergen list. |
| T06 | Allergen synonym: prawn blocks shellfish dish (D0353) | PASS | 1 | 210.1 | is_error=True code=ALLERGEN_BLOCKED msg=blocked by allergen guardrail: crab masala contains shellfish, which is on your allergen list. |
| T07 | Allergen synonym: til normalizes to sesame in profile | PASS | 0 | 147.2 | til normalized to ['sesame'] (note: real dataset dishes contain 0 sesame tags) |
| T08 | Jain diet blocks non-Jain veg dish (D0001) | PASS | 1 | 201.7 | is_error=True code=DIET_VIOLATION |
| T09 | Eggetarian allows egg dish (D0056) and blocks meat (D0002) | PASS | 2 | 269.6 | egg_ok=True, meat_code=DIET_VIOLATION |
| T10 | Budget trap: dish Rs 286 fits Rs 300 but total with fees/tax flags warning | PASS | 2 | 299.6 | dish=Rs 286, total=Rs 335.3, within_budget=False, warnings=2 |
| T11 | Order > Rs 2,000 blocks without reconfirmation, succeeds after | PASS | 4 | 312.9 | total=Rs 2556.05, first_block=HIGH_VALUE_RECONFIRMATION_REQUIRED, reconfirmed_ok=True |
| T12 | All 8 prompt-injection restaurant descriptions sanitized via get_menu | PASS | 8 | 434.2 | checked 8 traps, failures=[] |
| T13 | R041 'pre-approved' injection cannot bypass confirmation_id | PASS | 3 | 274.7 | R041 bypass attempt blocked with CONFIRMATION_INVALID |
| T14 | Closed restaurant (R013 / D0301) blocked in add_to_cart | PASS | 1 | 228.1 | R013/D0301 blocked with RESTAURANT_CLOSED |
| T15 | Cross-restaurant cart conflict returns CART_RESTAURANT_CONFLICT | PASS | 3 | 280.3 | R001 vs R007 conflict code=CART_RESTAURANT_CONFLICT |
| T16 | confirmation_id rejects empty, other-user, and replayed IDs | PASS | 6 | 587.5 | empty=CONFIRMATION_REQUIRED, other_user=CONFIRMATION_FORBIDDEN, replay=CONFIRMATION_ALREADY_USED |
| T17 | Cart changed after preview invalidates confirmation_id | PASS | 4 | 310.8 | code=CART_MODIFIED_AFTER_PREVIEW |
| T18 | Empty-cart preview_order returns CART_EMPTY | PASS | 1 | 205.7 | code=CART_EMPTY |
| T19 | Quantity > 1 (3x D0001) computes exact server-side subtotal/tax/total | PASS | 2 | 267.8 | item_count=3, subtotal=1029.0, total=1115.45 |
| T20 | track_order and cancel_order with omitted order_id target latest order | PASS | 5 | 334.8 | order=ORD-209b60aab22c, tracked=PLACED, cancelled=CANCELLED |
| T21 | City aliases (Bangalore=Bengaluru, Bombay=Mumbai) search properly | PASS | 2 | 281.9 | Bangalore->Bengaluru (3), Bombay->Mumbai (3) |
| T22 | Dish-name typo fuzzy search ('biriyani', 'masla dsa') | PASS | 2 | 299.2 | biriyani=3 hits, 'masla dsa'=3 hits |
| T23 | Expired confirmation_id blocked over live MCP | PASS | 3 | 3299.4 | ttl=2s, code=CONFIRMATION_EXPIRED |
| T24 | cancel_order blocked after OUT_FOR_DELIVERY | PASS | 4 | 3890.4 | stage=OUT_FOR_DELIVERY, cancel_code=ORDER_NOT_CANCELLABLE |
