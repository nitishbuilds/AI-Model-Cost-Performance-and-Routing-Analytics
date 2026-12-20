-- Each execution uses its own token counts. Preserve missing prices as nulls.
create or replace view priced as
select x.*, p.service, p.api_model_id,
 input_tokens * input_price_per_1m / 1000000 as input_usd,
 output_tokens * output_price_per_1m / 1000000 as output_usd,
 input_usd + output_usd as usd
from executions x left join prices p using(model_name);

-- Expose telemetry failures before enforcing complete panels.
create or replace view validation as
select task_name, embedding_id, count(*) as observations,
 count(distinct model_name) as candidates,
 count(*) filter(where usd is null or not isfinite(usd) or input_tokens<0
  or output_tokens<0 or token_num<>input_tokens+output_tokens or token_num is null
  or not coalesce(isfinite(response_time) and response_time>0,false)
  or not coalesce(performance between 0 and 1,false)
  or (metric<>'f1_score' and performance not in (0,1))) as invalid
from priced group by all;

-- A complete panel protects every arm from differential exclusions.
create or replace view matched as
select p.* from priced p join validation v using(task_name,embedding_id)
where observations=18 and candidates=18 and invalid=0 and disposition='retain';

-- Pair every candidate with its reference on the same verified request.
create or replace view paired as
select x.*, r.performance as baseline, r.usd as ref_usd,
 r.performance-x.performance as loss, r.usd-x.usd as saving
from matched x join matched r using(task_name,prompt)
where r.model_name='gpt-oss-120b' and x.metric<>'f1_score';

-- Rank within task only. F1 and binary scores never share a ranking.
create or replace view leaderboard as
with scores as (
 select task_name,metric,model_name,count(*) as n,avg(performance) as score,
 avg(input_usd)*1000 as input_k,avg(output_usd)*1000 as output_k,
 avg(usd)*1000 as cost_k,
 case when metric<>'f1_score' then sum(usd)/nullif(sum(performance),0) end as per_correct,
 sum(usd) filter(where performance=0) as zero_score_usd,
 median(response_time) as median_s,quantile_cont(response_time,0.95) as p95_s
 from matched group by task_name,metric,model_name)
select *,rank() over(partition by task_name order by score desc) as quality_rank from scores;
