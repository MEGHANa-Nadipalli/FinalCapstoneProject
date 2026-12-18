with src as (
    select *
    from read_parquet('data/processed/suppliers_clean.parquet')
)
select
    cast(supplier_id as varchar) as supplier_id,
    cast(supplier_name as varchar) as supplier_name,
    cast(region as varchar) as region,
    cast(tier as varchar) as tier,
    cast(sla_tier as varchar) as sla_tier,
    cast(contracted_lead_days as integer) as contracted_lead_days,
    cast(on_time_target_pct as double) as on_time_target_pct,
    cast(active_flag as boolean) as active_flag
from src