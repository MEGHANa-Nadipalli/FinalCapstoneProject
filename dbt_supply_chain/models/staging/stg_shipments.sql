with src as (
    select *
    from read_parquet('data/processed/shipments_clean.parquet')
)
select
    cast(shipment_id as varchar) as shipment_id,
    cast(po_id as varchar) as po_id,
    cast(supplier_id as varchar) as supplier_id,
    cast(warehouse_id as varchar) as warehouse_id,
    cast(carrier as varchar) as carrier,
    cast(transport_mode as varchar) as transport_mode,
    cast(ship_date as date) as ship_date,
    cast(actual_delivery_date as date) as actual_delivery_date,
    cast(shipped_qty as integer) as shipped_qty,
    cast(received_qty as integer) as received_qty,
    cast(damage_flag as boolean) as damage_flag,
    cast(delay_reason_clean as varchar) as delay_reason_clean
from src