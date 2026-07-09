/* Feature engineering for Power BI */

-- 1) Create fact table
if object_id('fact_haul_cycles', 'U') is not null 
drop table fact_haul_cycles;

with base as (

    select
        shift,
        shift_date,
        load_asset,
        haul_asset,
        material,
        load_location,
        dump_location,

        -- route column
        isnull(load_location, 'Unknown') + ' to ' + isnull(dump_location, 'Unknown') as route,

        payload,

        -- classification
        cycle_type,

        case 
            when cycle_type = 'Productive' then 1
            else 0
        end as is_productive,

        -- time features 
        load_start_time, 
        
        datepart(hour, load_start_time) as load_hour,

        case 
            when datepart(hour, load_start_time) between 5 and 11 then 'Morning'
            when datepart(hour, load_start_time) between 12 and 16 then 'Afternoon'
            when datepart(hour, load_start_time) between 17 and 20 then 'Evening'
            else 'Night'
        end as time_of_day,

        case 
            when datepart(hour, load_start_time) between 5 and 11 then 1
            when datepart(hour, load_start_time) between 12 and 16 then 2
            when datepart(hour, load_start_time) between 17 and 20 then 3
            else 4
        end as time_order,

        -- durations (seconds)
        cycle_duration_seconds,
        cycle_difference_seconds,
        load_duration_seconds,
        haul_duration_seconds,
        dump_duration_seconds,
        travel_duration_seconds,

        queue_at_load_s,
        queue_at_dump_s,
        empty_stopped_s,
        loaded_stopped_s,

        -- time (minutes)
        cycle_duration_seconds / 60.0 as cycle_time_min,
        load_duration_seconds / 60.0 as load_time_min,
        haul_duration_seconds / 60.0 as haul_time_min,
        dump_duration_seconds / 60.0 as dump_time_min,
        travel_duration_seconds / 60.0 as travel_time_min,

        -- delays (minutes)
        queue_at_load_s / 60.0 as queue_load_min,
        queue_at_dump_s / 60.0 as queue_dump_min,
        empty_stopped_s / 60.0 as empty_stopped_min,
        loaded_stopped_s / 60.0 as loaded_stopped_min,

        (
            queue_at_load_s 
          + queue_at_dump_s 
          + empty_stopped_s 
          + loaded_stopped_s
        ) / 60.0 as total_delay_min

    from clean_mining_operations
),

stats as (

    select distinct

        -- cycle stats
        PERCENTILE_CONT(0.25) 
            WITHIN GROUP (ORDER BY cycle_duration_seconds) 
            OVER () as cycle_q1,

        PERCENTILE_CONT(0.75) 
            WITHIN GROUP (ORDER BY cycle_duration_seconds) 
            OVER () as cycle_q3,

        -- travel stats
        PERCENTILE_CONT(0.25) 
            WITHIN GROUP (ORDER BY travel_duration_seconds) 
            OVER () as travel_q1,

        PERCENTILE_CONT(0.75) 
            WITHIN GROUP (ORDER BY travel_duration_seconds) 
            OVER () as travel_q3

    from base
)

select 
    b.*,

    -- combined outlier flag 
    case

        -- cycle (standard IQR)
        when b.cycle_duration_seconds < (s.cycle_q1 - 1.5 * (s.cycle_q3 - s.cycle_q1))
          or b.cycle_duration_seconds > (s.cycle_q3 + 1.5 * (s.cycle_q3 - s.cycle_q1))

        -- travel (high only, relaxed IQR)
        or b.travel_duration_seconds > (s.travel_q3 + 2 * (s.travel_q3 - s.travel_q1))

        then 1 
        else 0

    end as is_outlier,

    -- productivity metric
    case 
        when cycle_duration_seconds > 0
        then payload / (cycle_duration_seconds / 3600.0)
        else null
    end as productivity_tph

into fact_haul_cycles

from base b
cross join stats s;


-- 2) Create date dimension
if object_id('dim_date', 'U') is not null 
drop table dim_date;

select distinct 
    shift_date,
    year(shift_date) as year,
    month(shift_date) as month,
    datename(month, shift_date) as month_name

into dim_date

from clean_mining_operations;


-- 3) Create load asset dimension
if object_id('dim_load_asset', 'U') is not null 
drop table dim_load_asset;

select distinct
    load_asset, 
    load_model

into dim_load_asset 

from clean_mining_operations;


-- 4) Create haul asset dimension  
if object_id('dim_haul_asset', 'U') is not null 
drop table dim_haul_asset;

select distinct
    haul_asset, 
    haul_model,

    -- sorting column
    try_cast(replace(haul_asset, 'T', '') as int) as haul_asset_sort

into dim_haul_asset 

from clean_mining_operations;


-- 5) Final check 
select * from fact_haul_cycles;
select * from dim_date;
select * from dim_load_asset;
select * from dim_haul_asset;

select count (*) 
from fact_haul_cycles
where is_outlier = 1;