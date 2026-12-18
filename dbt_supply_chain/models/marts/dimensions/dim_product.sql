select
    product_id as product_key,
    product_id,
    sku,
    category,
    criticality,
    unit_cost_usd,
    weight_kg,
    shelf_life_days
from {{ ref('stg_products') }}