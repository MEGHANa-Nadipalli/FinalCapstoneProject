select
    warehouse_id as warehouse_key,
    warehouse_id,
    warehouse_name,
    city,
    country,
    timezone,
    max_capacity_units
from {{ ref('stg_warehouses') }}