with src as (
    select *
    from read_parquet('data/processed/purchase_orders_clean.parquet')
)
select
    cast(po_id as varchar) as po_id,
    cast(supplier_id as varchar) as supplier_id,
    cast(product_id as varchar) as product_id,
    cast(warehouse_id as varchar) as warehouse_id,
    cast(order_date as date) as order_date,
    cast(promised_delivery_date as date) as promised_delivery_date,
    cast(ordered_qty as integer) as ordered_qty,
    cast(unit_price_usd as double) as unit_price_usd,
    cast(po_status as varchar) as po_status
from src