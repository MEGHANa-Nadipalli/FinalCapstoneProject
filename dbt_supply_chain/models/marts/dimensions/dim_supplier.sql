select
    supplier_id as supplier_key,
    supplier_id,
    supplier_name,
    region,
    tier,
    sla_tier,
    contracted_lead_days,
    on_time_target_pct,
    active_flag
from {{ ref('stg_suppliers') }}