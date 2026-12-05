"""Synthetic 24h industrial dispatch. No live controls or market data."""
import json, time, platform, sys
from pathlib import Path
from fractions import Fraction as F
import numpy as np
import scipy
from scipy.optimize import linprog
H=24; N=5*H+1
G,M,C,W,S=[np.arange(i*H,(i+1)*H) for i in range(5)]; P=N-1
D=np.array([650,620,610,600,620,700,850,1050,1200,1350,1400,1450,1420,1380,1450,1550,1700,1800,1750,1550,1300,1050,850,720])
PRICE=np.array([35,32,30,30,35,45,60,80,85,65,50,45,40,40,55,85,150,250,350,180,100,70,50,40])
# dollars per kWh; demand fee $3/kW simulated daily allocation; generator 0.19$/kWh; battery throughput 0.012$/kWh

def model(demand=D,gridcap=1250,gencap=650):
    c=np.zeros(N);c[G]=PRICE/1000;c[M]=.19;c[C]=.012;c[W]=.012;c[P]=3
    eq=np.zeros((2*H+1,N));b=np.zeros(2*H+1)
    for t in range(H):
        eq[t,[G[t],M[t],C[t],W[t]]]=[1,1,-1,.9];b[t]=demand[t]
        eq[H+t,[S[t],C[t],W[t]]]=[1,-.9,1]
        if t: eq[H+t,S[t-1]]=-1
        else:b[H+t]=600
    eq[-1,S[-1]]=1;b[-1]=600
    ub=np.zeros((H,N));ub[np.arange(H),G]=1;ub[:,P]=-1
    bounds=[(0,gridcap)]*H+[(0,gencap)]*H+[(0,400)]*H+[(0,400)]*H+[(200,1200)]*H+[(0,gridcap)]
    return c,eq,b,ub,np.zeros(H),bounds

def validate(x,demand,gridcap,gencap):
    if x is None or not np.all(np.isfinite(x)):return {'accepted':False,'reason':'no finite schedule'}
    g,m,ch,w,s,p=x[G],x[M],x[C],x[W],x[S],x[P]
    replay=600+np.cumsum(.9*ch-w)
    errors={'power_balance_kw':float(np.max(abs(g+m+.9*w-ch-demand))), 'storage_replay_kwh':float(np.max(abs(s-replay))), 'terminal_kwh':float(abs(replay[-1]-600)), 'grid_limit_kw':float(max(0,np.max(g-gridcap),-np.min(g))), 'generator_limit_kw':float(max(0,np.max(m-gencap),-np.min(m))), 'battery_rate_kw':float(max(0,np.max(ch-400),np.max(w-400),-np.min(ch),-np.min(w))), 'storage_bounds_kwh':float(max(0,np.max(replay-1200),np.max(200-replay))), 'peak_limit_kw':float(max(0,np.max(g-p),-p,p-gridcap)), 'simultaneous_charge_withdrawal_kw':float(max(0,np.max(np.minimum(ch,w))))}
    cost=float(g@PRICE/1000+.19*sum(m)+.012*sum(ch+w)+3*p)
    return {'accepted':max(errors.values())<=1e-6,'errors':errors,'cost_usd':cost,'grid_kwh':float(sum(g)),'generator_kwh':float(sum(m)),'peak_kw':float(p),'battery_charge_kwh':float(sum(ch)),'battery_withdrawal_kwh':float(sum(w))}

def solve(demand,gridcap,gencap,mode,exp,seed,method):
    c,a,b,u,v,bounds=model(demand,gridcap,gencap)
    rng=np.random.default_rng(seed)
    # Equivalent row scaling, not a physical change. Explicitly include very small rows.
    es=10.**rng.permutation(np.linspace(-exp,exp,len(b)));us=10.**rng.permutation(np.linspace(-exp,exp,len(v)))
    if exp==13:
        es=np.ones(len(b));us=np.ones(len(v));es[[16,17,18][seed%3]]=1e-12
    aa=a*es[:,None];bb=b*es;uu=u*us[:,None];vv=v*us
    if mode=='verified':
        e=np.max(abs(aa),axis=1);q=np.max(abs(uu),axis=1);aa=aa/e[:,None];bb=bb/e;uu=uu/q[:,None];vv=vv/q
    t=time.perf_counter();r=linprog(c,A_eq=aa,b_eq=bb,A_ub=uu,b_ub=vv,bounds=bounds,method=method);ms=(time.perf_counter()-t)*1000
    val=validate(r.x if r.success else None,demand,gridcap,gencap)
    result={'mode':mode,'method':method,'scale_exponent':exp,'seed':seed,'solver_status':int(r.status),'solver_success':bool(r.success),'ms':ms,'validation':val}
    if mode=='verified' and r.success and val['accepted']:
        # Exact primal feasibility, dual signs, stationarity and strong duality on original LP.
        # Row normalization leaves all model rows with max coefficient 1; map duals back explicitly.
        f=lambda z:F(float(z)).limit_denominator(10**7)
        x=list(map(f,r.x)); ce=list(map(f,c)); ae=[list(map(f,row)) for row in a]; be=list(map(f,b)); au=[list(map(f,row)) for row in u]; bu=list(map(f,v))
        ye=list(map(f,r.eqlin.marginals*es/e)); yu=list(map(f,r.ineqlin.marginals*us/q)); lo=list(map(f,r.lower.marginals));hi=list(map(f,r.upper.marginals));bd=[tuple(map(f,k)) for k in bounds]
        dot=lambda l,r:sum(i*j for i,j in zip(l,r))
        primal=all(dot(row,x)==z for row,z in zip(ae,be)) and all(dot(row,x)<=z for row,z in zip(au,bu)) and all(l<=z<=h for z,(l,h) in zip(x,bd))
        dual=all(z<=0 for z in yu+hi) and all(z>=0 for z in lo) and all(sum(ae[i][j]*ye[i] for i in range(len(ye)))+sum(au[i][j]*yu[i] for i in range(len(yu)))+lo[j]+hi[j]==ce[j] for j in range(N))
        dobj=dot(be,ye)+dot(bu,yu)+sum(l*ll+h*hh for (l,h),ll,hh in zip(bd,lo,hi));pobj=dot(ce,x)
        result['exact_certificate']={'primal':primal,'dual':dual,'zero_gap':pobj==dobj,'pass':primal and dual and pobj==dobj,'objective_fraction':str(pobj)}
        result['release_allowed']=result['exact_certificate']['pass']
        result['dispatch']=[{'hour':i,'demand_kw':int(demand[i]),'grid_kw':float(r.x[G[i]]),'generator_kw':float(r.x[M[i]]),'charge_kw':float(r.x[C[i]]),'withdrawal_kw':float(r.x[W[i]]),'soc_kwh':float(r.x[S[i]])} for i in range(H)]
    if mode=='verified' and not result.get('release_allowed',False): result['release_allowed']=False
    return result

def main():
    rows=[]
    for name,d,gcap,mcap in [('normal',D,1250,650),('equipment_derating',D,1050,500),('infeasible',D,700,200)]:
        for exp in (0,6,12,13):
            for seed in (17,380,379):
                for method in ('highs-ds','highs-ipm'):
                    for mode in ('conventional','verified'):
                        r=solve(d,gcap,mcap,mode,exp,seed,method);r['scenario']=name;rows.append(r)
    out={'dataset':'JIT-FRONTIER-EXT-001','scope':'synthetic dispatch; no full Family 380 solver','environment':{'python':sys.version,'scipy':scipy.__version__,'numpy':np.__version__,'platform':platform.platform()},'demand_kw':D.tolist(),'price_usd_mwh':PRICE.tolist(),'rows':rows}
    Path(__file__).with_name('dispatch_receipt.json').write_text(json.dumps(out,indent=2))
    for case in ('normal','equipment_derating','infeasible'):
      for exp in (0,6,12,13):
        for mode in ('conventional','verified'):
          rr=[r for r in rows if r['scenario']==case and r['scale_exponent']==exp and r['mode']==mode];ok=[r for r in rr if r['validation']['accepted']];bad=[r for r in rr if r['solver_success'] and not r['validation']['accepted']];cert=sum(r.get('exact_certificate',{}).get('pass',False) for r in rr);print(case,exp,mode,'accepted',len(ok),'false_success',len(bad),'status',[r['solver_status'] for r in rr],'cert',cert,'cost', [round(r['validation']['cost_usd'],3) for r in ok], 'maxerr',max((max(r['validation'].get('errors',{}).values(),default=0) for r in bad),default=0))
if __name__=='__main__':main()
