# Tier 1 SLA Policy — Sea & Air Freight Suppliers

## Scope & Applicability
Applies to Tier 1 strategic suppliers shipping via **SEA** or **AIR** transport modes into regional distribution hubs (`NA`, `EU`, `APAC`).

## Lead Time & Delivery Windows
- **Air Freight (`AIR`):** Maximum grace window of **1 calendar day** past `promised_delivery_date` before a shipment is classified as late for SLA penalty purposes.
- **Sea Freight (`SEA`):** Maximum grace window of **2 calendar days** past `promised_delivery_date` due to port berth and customs clearance variability.
- **On-Time-In-Full (OTIF) Requirement:** Delivered on or before `promised_delivery_date` (within transport grace rules) with `received_qty >= 0.98 * shipped_qty` and `damage_flag == False`.

## Delay Reason Codes & Escalation
- Approved delay codes: `PORT_CONGESTION`, `CUSTOMS_HOLD`, `WEATHER`, `CARRIER_DELAY`, `SUPPLIER_SHORTAGE`, `NONE`.
- **Criticality High / Critical SKUs:** Any delay exceeding 2 days on `HIGH` or `CRITICAL` products requires a documented root-cause corrective action within 24 hours.