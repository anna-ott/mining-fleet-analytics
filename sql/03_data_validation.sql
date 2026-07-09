/* Data validation checks */

-- 1) row count check
select count(*) as raw_rows from raw_mining_operations;
select count(*) as clean_rows from clean_mining_operations;
select count(*) as fact_rows from fact_haul_cycles;


-- 2) null check on key fields
select *
from fact_haul_cycles
where cycle_time_min is null
   or payload is null;


-- 3) KPI check
select top 20
    payload,
    cycle_time_min,
    productivity_tph
from fact_haul_cycles
order by productivity_tph desc;


-- 4) time feature check
select distinct
    load_hour,
    time_of_day
from fact_haul_cycles
order by load_hour;


-- 5) cycle type distribution
select
    cycle_type,
    count(*) as count_rows
from fact_haul_cycles
group by cycle_type;


-- 6) dimension integrity check
select f.load_asset
from fact_haul_cycles f

left join dim_load_asset d 
    on f.load_asset = d.load_asset

where d.load_asset is null;