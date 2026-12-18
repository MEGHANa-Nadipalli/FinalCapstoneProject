with src as (
    select *
    from read_parquet('data/processed/warehouses_clean.parquet')
)
select
    cast(warehouse_id as varchar) as warehouse_id,
    cast(warehouse_name as varchar) as warehouse_name,
    cast(city as varchar) as city,
    cast(country as varchar) as country,
    cast(timezone as varchar) as timezone,
    cast(max_capacity_units as integer) as max_capacity_units
from src