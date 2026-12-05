"""Hybrid replay: measured system-level generation profiles, hypothetical site capacities/price."""
import json,time,hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
import dispatch_stage2 as s
p=Path(__file__).parent
source=json.loads((p/'ercot_hourly_20261204.json').read_text())
net=np.array(source['net_mw']); gross=np.round(1800*net/net.max(),3)
pv=np.round(np.array(source['solar_mw'])*150/source['monthly_capacity_mw']['solar'],3)
wind=np.round(np.array(source['wind_mw'])*300/source['monthly_capacity_mw']['wind'],3)
d=gross-pv-wind
rows=[]
for scenario,gcap,mcap in [('normal',1250,650),('derated',1150,550),('impossible',700,200)]:
 c,a,l,h,lo,hi,ints,labels=s.model(d,gcap,mcap)
 for exp in (0,6,12,13):
  for seed in (17,380,379):
   scale=10.**np.random.default_rng(seed).permutation(np.linspace(-exp,exp,len(a)))
   if exp==13:
    scale=np.ones(len(a));scale[labels.index(f'balance_{[14,15,16][seed%3]}')]=1e-12
   for mode in ('raw','verified'):
    aa=a*scale[:,None];ll=l*scale;hh=h*scale
    if mode=='verified':
     q=np.max(abs(aa),axis=1);aa/=q[:,None];ll/=q;hh/=q
    t=time.perf_counter();r=milp(c,integrality=ints,bounds=Bounds(lo,hi),constraints=LinearConstraint(aa,ll,hh),options={'time_limit':8,'mip_rel_gap':1e-6});ms=(time.perf_counter()-t)*1000
    t=time.perf_counter();v=s.validate(r.x,d,gcap,mcap);vm=(time.perf_counter()-t)*1000
    rows.append(dict(scenario=scenario,scale=exp,seed=seed,mode=mode,status=int(r.status),success=bool(r.success),mip_gap=getattr(r,'mip_gap',None),solver_ms=ms,verify_ms=vm,validation=v,schedule=r.x.tolist() if r.x is not None else None))
receipt={'source':source,'scope':'hybrid simulated site; generation shape is not actual load; hypothetical site wind/solar 300/150 kW scaled by ERCOT capacity; synthetic prices; no curtailment or network power flow','gross_demand_kw':gross.tolist(),'solar_kw':pv.tolist(),'wind_kw':wind.tolist(),'net_dispatch_demand_kw':d.tolist(),'rows':rows,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(p/'ercot_replay_receipt.json').write_text(json.dumps(receipt,indent=2,default=float))
for sc in ('normal','derated','impossible'):
 for mode in ('raw','verified'):
  rr=[r for r in rows if r['scenario']==sc and r['mode']==mode];valid=[r for r in rr if r['validation']['accepted']];print(sc,mode,'valid',len(valid),'false_success',sum(r['success'] and not r['validation']['accepted'] for r in rr),'statuses',[r['status'] for r in rr],'costs',sorted(set(round(r['validation']['cost_usd'],2) for r in valid)),'max_balance',max(r['validation'].get('errors',{}).get('power_balance_kw',0) for r in rr),'median_ms',float(np.median([r['solver_ms'] for r in rr])))
print('profile',min(gross),max(gross),sum(pv),sum(wind),'gas hourly max increase',max(np.diff(source['gas_mw'])))
