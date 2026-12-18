# Tier 2 SLA Policy — Ground & Regional Suppliers

## Scope & Applicability
Applies to Tier 2 regional suppliers shipping via **ROAD** or **RAIL** within regional corridors.

## Lead Time & Delivery Windows
- **Road Freight (`ROAD`):** Maximum grace window of **1 calendar day** past `promised_delivery_date`.
- **Rail Freight (`RAIL`):** Maximum grace window of **2 calendar days** past `promised_delivery_date`.
- **In-Full Threshold:** `received_qty` must equal `100%` of `shipped_qty` for standard regional replenishment unless a partial shipment was pre-approved in writing.

## Penalties & Risk Scoring
- Repeated late deliveries (`> 15%` late rate over a rolling window) or damaged freight (`damage_flag == True`) elevate supplier risk tiering during quarterly reviews.