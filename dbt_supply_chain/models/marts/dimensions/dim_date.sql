with date_spine as (
    select
        cast(d as date) as date_day
    from range(date '2025-01-01', date '2026-01-01', interval 1 day) as t(d)
)
select
    cast(strftime(date_day, '%Y%m%d') as integer) as date_key,
    date_day,
    cast(extract(year from date_day) as integer) as year_num,
    cast(extract(quarter from date_day) as integer) as quarter_num,
    cast(extract(month from date_day) as integer) as month_num,
    strftime(date_day, '%B') as month_name,
    cast(extract(isodow from date_day) as integer) as day_of_week_num,
    strftime(date_day, '%A') as day_name,
    case when extract(isodow from date_day) in (6, 7) then true else false end as is_weekend
from date_spine