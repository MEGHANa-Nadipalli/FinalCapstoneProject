with src as (
    select *
    from read_parquet('data/processed/inventory_movements_clean.parquet')
)
select
    cast(movement_id as varchar) as movement_id,
    cast(warehouse_id as varchar) as warehouse_id,
    cast(product_id as varchar) as product_id,
    nullif(cast(shipment_id as varchar), '') as shipment_id,
    cast(movement_date as date) as movement_date,
    cast(movement_type as varchar) as movement_type,
    cast(qty_delta as integer) as qty_delta
from src