# Carrier SLA & Delay Policies

## 1. Grace Days by Transport Mode
1. **SEA grace window:** Ocean (`SEA`) shipments get a **2-day grace period** after `promised_delivery_date` before being counted as a late SLA breach.
2. **RAIL grace window:** Rail (`RAIL`) shipments get a **2-day grace period** after `promised_delivery_date` before being counted as a late SLA breach.
3. **AIR grace window:** Air (`AIR`) shipments get a **1-day grace period** after `promised_delivery_date` before being counted as a late SLA breach.
4. **ROAD grace window:** Road (`ROAD`) shipments get a **1-day grace period** after `promised_delivery_date` before being counted as a late SLA breach.
5. **Delivery timing only:** Grace days only cover late arrival dates—they do not excuse damaged goods or missing quantities.
6. **Starting date for grace days:** Grace days start counting from `promised_delivery_date`, or from an officially approved new delivery date if one was agreed upon.
7. **When a late breach happens:** If a shipment arrives after `promised_delivery_date + grace_days`, it counts as a late delivery on the carrier's scorecard.
8. **Weekends and holidays:** If the grace period ends on a day the receiving warehouse is closed, count arrival on the next working day.
9. **Expedited shipments:** Urgent or priority shipments do not get extra grace days unless a special lane agreement says otherwise.
10. **Carrier disputes:** If a carrier disagrees with a delivery timestamp or grace-day calculation, they must share proof within **5 business days** after delivery.

## 2. In-Full (OTIF) & Cargo Condition Rules
1. **SLA_TIER1 suppliers:** Top-tier (`SLA_TIER1`) suppliers must deliver at least **98.0%** of what they shipped (`received_qty / shipped_qty >= 0.98`) to meet quantity rules.
2. **Other suppliers:** Standard suppliers must deliver at least **95.0%** of what they shipped (`received_qty / shipped_qty >= 0.95`), unless the purchase order sets a stricter rule.
3. **Missing items (`received_qty < shipped_qty`):** Whenever fewer items arrive than shipped, warehouse staff must log a shortage reason code when receiving the order.
4. **Extra items (`received_qty > shipped_qty`):** Whenever more items arrive than shipped, check open purchase orders before recording the full stock receipt.
5. **Damaged shipments (`damage_flag = true`):** Any shipment that arrives damaged (`damage_flag = true`) fails condition checks and must be logged for inspection right away.
6. **On-time arrival does not excuse damage:** Even if a shipment arrives on time or inside its grace window, `damage_flag = true` still counts as a quality issue.
7. **Recording damage details:** When `damage_flag = true`, warehouse staff should note how bad the damage is, list affected SKUs or lots, and add receiving notes.
8. **Low rolling OTIF warning:** If a carrier's rolling 10-shipment OTIF drops below **85.0%** (`rolling_10_otif_pct < 85.0`), treat future shipments with that carrier as higher risk.
9. **What counts as OTIF:** A shipment is truly On-Time In-Full (`OTIF`) only if it arrives within its grace window AND meets the quantity and damage rules.
10. **Holding damaged or short items:** Keep damaged or mismatched items separate from regular sellable stock until inspection or claim handling is finished.

## 3. Delay Reasons, Penalties & Escalation Rules
1. **When to escalate a delay:** If a shipment is more than **3 days late beyond its grace window**, escalate it to operations.
2. **Port congestion escalation (`PORT_CONGESTION`):** If `PORT_CONGESTION` pushes a shipment more than **3 days past its grace window**, escalate to supply chain ops and review port/carrier options.
3. **Customs hold escalation (`CUSTOMS_HOLD`):** If `CUSTOMS_HOLD` pushes a shipment more than **3 days past its grace window**, escalate to operations and track customs clearance closely.
4. **Checking customs holds:** For a `CUSTOMS_HOLD`, check the commercial invoice, packing list, HS codes, and customs broker updates before giving a new arrival estimate.
5. **Handling port congestion:** For `PORT_CONGESTION`, check berth wait times, vessel/feeder schedules, and possible alternate ports or land routes.
6. **Weather and outside disruptions:** For weather or external disruptions, record `delay_reason_clean` along with carrier notices instead of leaving the reason blank.
7. **Clear delay notes:** Every delayed shipment should have plain notes explaining what went wrong, where things stand now, and the updated ETA.
8. **Repeated carrier delays:** If a carrier keeps having the same delay reason or lane issue, review them for a corrective action plan (`CAPA`).
9. **Contract penalties or shifts:** Repeated late deliveries or OTIF misses can lead to service credits, fee adjustments, or shifting volume to other carriers based on contract terms.
10. **Alerting teams on stock risk:** If a delay could cause a stockout or miss a key customer delivery, notify the right people right away.

## 4. Expedite Proposals & Human Approval Thresholds
1. **Propose before acting:** Any plan to expedite, reroute, or hold a purchase order should be raised as a proposal first rather than applied automatically.
2. **Starts unapproved:** Every new expedite proposal starts with `approved = false` until a human reviews it.
3. **Human oversight:** Expedite and hold actions require human review so automated steps don't spend money or change orders on their own.
4. **Over $2,500 approval rule:** Any expedite or hold action estimated to cost **more than $2,500** (`estimated_cost_usd > 2500`) requires explicit human approval before moving forward.
5. **Actions at or under $2,500:** Even if an expedite costs **$2,500 or less**, still log a clear reason and follow team review guidelines.
6. **Weighing cost vs. stockout impact:** Before approving an expedite, compare `estimated_cost_usd` against what a stockout or late order would cost the business.
7. **Switching transport modes:** If moving from `SEA` or `RAIL` to `AIR` or `ROAD` to save time, note the extra cost and how many delay days it actually saves.
8. **Linking PO and reason:** Every expedite proposal should reference a `po_id` and state a clear `reason` (such as `PORT_CONGESTION`, `CUSTOMS_HOLD`, or `rolling_10_otif_pct` below 85%).
9. **If a proposal is rejected:** If an expedite isn't approved, record why and check alternatives like partial delivery, stock reallocation, or sharing an updated ETA.
10. **Keeping a clear record:** Keep track of expedite proposals, approvals or rejections, timestamps, and reasons so decisions are easy to review.
