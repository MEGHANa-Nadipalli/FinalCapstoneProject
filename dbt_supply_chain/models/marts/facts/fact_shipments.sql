with sh as (
    select * from {{ ref('stg_shipments') }}
),
po as (
    select
        po_id,
        promised_delivery_date,
        ordered_qty
    from {{ ref('stg_purchase_orders') }}
),
sup as (
    select
        supplier_id,
        sla_tier
    from {{ ref('stg_suppliers') }}
),
enriched as (
    select
        sh.shipment_id,
        sh.po_id,
        sh.supplier_id as supplier_key,
        sh.warehouse_id as warehouse_key,
        cast(strftime(sh.ship_date, '%Y%m%d') as integer) as ship_date_key,
        case
            when sh.actual_delivery_date is not null
            then cast(strftime(sh.actual_delivery_date, '%Y%m%d') as integer)
        end as actual_delivery_date_key,
        sh.carrier,
        sh.transport_mode,
        sup.sla_tier,
        sh.ship_date,
        po.promised_delivery_date,
        sh.actual_delivery_date,
        case
            when sh.transport_mode in ('SEA', 'RAIL') then 2
            else 1
        end as sla_grace_days,
        datediff('day', sh.ship_date, sh.actual_delivery_date) as actual_transit_days,
        datediff('day', po.promised_delivery_date, sh.actual_delivery_date) as schedule_variance_days,
        sh.shipped_qty,
        sh.received_qty,
        coalesce(sh.shipped_qty - sh.received_qty, 0) as missing_qty,
        sh.damage_flag,
        sh.delay_reason_clean,
        case
            when sh.actual_delivery_date is null then false
            when datediff('day', po.promised_delivery_date, sh.actual_delivery_date)
                 <= (case when sh.transport_mode in ('SEA', 'RAIL') then 2 else 1 end)
            then true
            else false
        end as is_on_time,
        case
            when sh.received_qty is null or sh.shipped_qty <= 0 then false
            when sup.sla_tier = 'SLA_TIER1'
                 and (cast(sh.received_qty as double) / sh.shipped_qty) >= 0.98
            then true
            when sup.sla_tier <> 'SLA_TIER1'
                 and sh.received_qty = sh.shipped_qty
            then true
            else false
        end as is_in_full
    from sh
    left join po
        on sh.po_id = po.po_id
    left join sup
        on sh.supplier_id = sup.supplier_id
),
final_calc as (
    select
        shipment_id,
        po_id,
        supplier_key,
        warehouse_key,
        ship_date_key,
        actual_delivery_date_key,
        carrier,
        transport_mode,
        sla_tier,
        ship_date,
        promised_delivery_date,
        actual_delivery_date,
        sla_grace_days,
        actual_transit_days,
        schedule_variance_days,
        shipped_qty,
        received_qty,
        missing_qty,
        damage_flag,
        delay_reason_clean,
        is_on_time,
        is_in_full,
        case
            when is_on_time and is_in_full and not damage_flag then true
            else false
        end as is_otif
    from enriched
)
select
    *,
    round(
        100.0 * avg(case when is_otif then 1.0 else 0.0 end) over (
            partition by supplier_key
            order by ship_date, shipment_id
            rows between 9 preceding and current row
        ),
        2
    ) as rolling_10_otif_pct
from final_calc