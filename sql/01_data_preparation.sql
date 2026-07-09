/* Mining Operations data preparation */

use mining_operations_db;
go

-- 1) Data inspection
select * from raw_mining_operations;

-- Missing load model
select * from raw_mining_operations
where load_model is null; 

-- Missing cycle duration
select * from raw_mining_operations
where cycle_duration_seconds is null; 

-- Zero payload = non-productive cycles
select * from raw_mining_operations
where payload = 0;

-- Data quality %
select
    count (*) as total_rows,

    -- payload = 0
    count(case when payload = 0 then 1 end) * 100.0 / count(*) 
        AS payload_zero_pct,

    -- cycle duration = 0 or null
    count(case 
            when cycle_duration_seconds = 0 
              or cycle_duration_seconds is null 
         then 1 
         end) * 100.0 / count(*) 
        as cycle_invalid_pct

from raw_mining_operations;

-- Zero payload analysis 
-- Zero-payload cycles with duration
select count (*) as zero_payload_with_time
from raw_mining_operations
where payload = 0
    and cycle_duration_seconds > 0;

-- Delays for zero-payload cycles
select 
    avg(queue_at_load_s) as avg_queue_load,
    avg(queue_at_dump_s) as avg_queue_dump
from raw_mining_operations
where payload = 0;

-- Distribution by haul asset
select 
    haul_asset, 
    count (*) as zero_payload_count
from raw_mining_operations
where payload = 0
group by haul_asset
order by zero_payload_count desc;


-- 2) Validate load models
select load_asset, load_model, count(*) as count_rows
from raw_mining_operations 
group by load_asset, load_model;


-- 3) Validate cycle duration
-- Recorded vs calculated cycle times
select top 100
    cycle_duration_seconds,

    -- active time
    (load_duration_seconds 
     + haul_duration_seconds 
     + dump_duration_seconds 
     + travel_duration_seconds) as active_time,

    -- delays
    (queue_at_load_s 
     + queue_at_dump_s 
     + empty_stopped_s 
     + loaded_stopped_s) as delay_time,

    -- total calculated
    (
        load_duration_seconds 
      + haul_duration_seconds 
      + dump_duration_seconds 
      + travel_duration_seconds
      + queue_at_load_s 
      + queue_at_dump_s 
      + empty_stopped_s 
      + loaded_stopped_s
    ) as full_cycle_calc,

    -- difference
    cycle_duration_seconds 
    - (
        load_duration_seconds 
      + haul_duration_seconds 
      + dump_duration_seconds 
      + travel_duration_seconds
      + empty_stopped_s
      + loaded_stopped_s
      + queue_at_load_s
      + queue_at_dump_s
      ) AS difference

from raw_mining_operations
where cycle_duration_seconds > 0;


-- 4) Create clean dataset

-- Re-runnable script 
if object_id('clean_mining_operations', 'U') is not null
drop table clean_mining_operations;

select
    shift,
    shift_date,
    load_asset,
    haul_asset,

    -- fix load_model 
    case 
        when load_model IS NOT NULL THEN load_model
        when load_asset IN ('EX1','EX2','EX4') THEN 'PC1250'
        when load_asset = 'EX3' THEN 'PC2000'
        else load_model
    end as load_model,

    haul_model,
    payload,
    
    -- classify cycles
    case 
        when payload = 0 then 'Non-productive'
        else 'Productive'
    end as cycle_type,

    load_start_time,

    -- fix cycle duration
    case 
        -- keep valid values, calculate if needed 
        when cycle_duration_seconds > 0 then cycle_duration_seconds

        when (cycle_duration_seconds = 0 or cycle_duration_seconds is null)
         and load_duration_seconds is not null
         and haul_duration_seconds is not null
         and dump_duration_seconds is not null
         and travel_duration_seconds is not null

        then (
            load_duration_seconds
          + haul_duration_seconds
          + dump_duration_seconds
          + travel_duration_seconds
          + queue_at_load_s
          + queue_at_dump_s
          + empty_stopped_s
          + loaded_stopped_s
        )

        else null
    end as cycle_duration_seconds,

    -- validation difference
    cycle_duration_seconds 
    - (
        isnull(load_duration_seconds, 0)
      + isnull(haul_duration_seconds, 0)
      + isnull(dump_duration_seconds, 0)
      + isnull(travel_duration_seconds, 0)
      + isnull(empty_stopped_s, 0)
      + isnull(loaded_stopped_s, 0)
      + isnull(queue_at_load_s, 0)
      + isnull(queue_at_dump_s, 0)
    ) as cycle_difference_seconds,

    load_duration_seconds,
    haul_duration_seconds,
    dump_duration_seconds,
    travel_duration_seconds,

    queue_at_load_s,
    queue_at_dump_s,
    empty_stopped_s,
    loaded_stopped_s,

    load_location,
    dump_location,
    material

into clean_mining_operations

from raw_mining_operations

where payload is not null;


-- Fix null cycle difference values
update clean_mining_operations
set cycle_difference_seconds = 0
where cycle_difference_seconds is null
    and cycle_duration_seconds is not null;


-- 5) Check
select * from clean_mining_operations;