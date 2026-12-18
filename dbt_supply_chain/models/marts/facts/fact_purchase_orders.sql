with po as (
    select * from {{ ref('stg_purchase_orders') }}
)
select
    po.po_id,
    po.supplier_id as supplier_key,
    po.product_id as product_key,
    po.warehouse_id as warehouse_key,
    cast(strftime(po.order_date, '%Y%m%d') as integer) as order_date_key,
    cast(strftime(po.promised_delivery_date, '%Y%m%d') as integer) as promised_delivery_date_key,
    po.order_date,
    po.promised_delivery_date,
    datediff('day', po.order_date, po.promised_delivery_date) as promised_lead_days,
    po.ordered_qty,
    po.unit_price_usd,
    round(po.ordered_qty * po.unit_price_usd, 2) as po_value_usd,
    po.po_status
from po