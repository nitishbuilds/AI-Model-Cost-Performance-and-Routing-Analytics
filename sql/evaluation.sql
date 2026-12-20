-- Frozen assignments replicate each prompt once per strategy, even for tied arms.
create or replace temp table arms as
select p.task_name, p.prompt, a.arm, a.weight, p.model_name, p.performance,
 p.baseline, p.usd, p.input_usd, p.output_usd, p.response_time, p.saving, p.loss,
 p.output_tokens
from paired p join assignments a using(task_name,model_name);

-- Use four exclusive outcomes so recoveries cannot mask gross regressions.
create or replace view results as
select task_name,arm,model_name,weight,count(*) as n,avg(performance) as accuracy,
 avg(usd)*1000 as cost_k,avg(saving)*1000 as saving_k,avg(loss)*100 as loss_pp,
 median(response_time) as median_s, quantile_cont(response_time,.95) as p95_s,
 count(*) filter(where performance=1 and baseline=1) as both_correct,
 count(*) filter(where loss=-1) as recoveries,
 count(*) filter(where loss=1) as regressions,
 count(*) filter(where performance=0 and baseline=0) as both_wrong,
 sum(usd)/nullif(sum(performance),0) as per_correct,
 sum(case when performance=0 then usd else 0 end) as failure_usd
from arms group by all;

-- Standardize additive estimates to a single predeclared mix.
create or replace view standard as
select arm,sum(n) as requests,sum(weight*accuracy) as accuracy,
 sum(weight*cost_k) as cost_k,sum(weight*saving_k) as saving_k,
 sum(weight*loss_pp) as loss_pp,sum(weight*1000*regressions/n) as gross_k,
 sum(weight*1000*recoveries/n) as recovered_k,
 sum(weight) filter(where model_name<>'gpt-oss-120b') as switched
from results group by arm;
