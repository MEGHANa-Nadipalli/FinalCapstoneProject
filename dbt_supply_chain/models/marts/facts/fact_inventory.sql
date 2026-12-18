with mv as (
    select * from {{ ref('stg_inventory_movements') }}
)
select
    movement_id,
    warehouse_id as warehouse_key,
    product_id as product_key,
    shipment_id,
    cast(strftime(movement_date, '%Y%m%d') as integer) as movement_date_key,
    movement_date,
    movement_type,
    qty_delta,
    sum(qty_delta) over (
        partition by warehouse_key, product_key
        order by movement_date, movement_id
        rows between unbounded preceding and current row
    ) as running_net_qty
from mv