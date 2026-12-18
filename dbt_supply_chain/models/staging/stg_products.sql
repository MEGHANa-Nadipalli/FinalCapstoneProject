with src as (
    select *
    from read_parquet('data/processed/products_clean.parquet')
)
select
    cast(product_id as varchar) as product_id,
    cast(sku as varchar) as sku,
    cast(category as varchar) as category,
    cast(unit_cost_usd as double) as unit_cost_usd,
    cast(weight_kg as double) as weight_kg,
    cast(shelf_life_days as integer) as shelf_life_days,
    cast(criticality as varchar) as criticality
from src