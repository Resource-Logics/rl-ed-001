"""Synthetic unit commitment, independent physical replay. No operational controls."""
import json,time,platform,sys,hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
import scipy
from dispatch import D, PRICE
H=24
G,M,C,W,S,U,Y,Z,B,R,Q=[np.arange(i*H,(i+1)*H) for i in range(11)]; P=11*H; N=P+1

def model(d,gcap,mcap):
    # Assumed equipment: 150 kW min output, 250 kW/h online ramp, 300 kW startup/shutdown ramp.
    # 3h min up, 2h min down, initially off >=2h. Reserve is online generator headroom
    # limited to 125kW plus contracted grid headroom; no battery reserve assumed.
    c=np.zeros(N); c[G]=PRICE/1000;c[M]=.19;c[C]=.012;c[W]=.012;c[U]=12;c[Y]=80;c[P]=3
    lo=np.zeros(N); hi=np.full(N,np.inf); hi[G]=gcap;hi[M]=mcap;hi[C]=hi[W]=400;lo[S]=200;hi[S]=1200;hi[U]=hi[Y]=hi[Z]=hi[B]=1;hi[R]=125;hi[Q]=gcap;hi[P]=gcap
    ints=np.zeros(N);ints[np.r_[U,Y,Z,B]]=1
    rows=[];low=[];high=[];labels=[]
    def add(terms,l,h,label):
        a=np.zeros(N)
        for i,v in terms:a[i]+=v
        rows.append(a);low.append(l);high.append(h);labels.append(label)
    for t in range(H):
        add([(G[t],1),(M[t],1),(C[t],-1),(W[t],.9)],d[t],d[t],f'balance_{t}')
        add([(S[t],1),(C[t],-.9),(W[t],1)]+([(S[t-1],-1)] if t else []),0 if t else 600,0 if t else 600,f'soc_{t}')
        add([(M[t],1),(U[t],-mcap)],-np.inf,0,'max_gen')
        add([(M[t],-1),(U[t],150)],-np.inf,0,'min_gen')
        add([(U[t],1),(Y[t],-1),(Z[t],1)]+([(U[t-1],-1)] if t else []),0,0,'transition')
        add([(Y[t],1),(Z[t],1)],-np.inf,1,'exclusive_transition')
        add([(M[t],1),(Y[t],-300)]+([(M[t-1],-1),(U[t-1],-250)] if t else []),-np.inf,0,'ramp_up')
        add([(M[t],-1),(U[t],-250),(Z[t],-300)]+([(M[t-1],1)] if t else []),-np.inf,0,'ramp_down')
        add([(Y[j],1) for j in range(max(0,t-2),t+1)]+[(U[t],-1)],-np.inf,0,'min_up')
        add([(Z[j],1) for j in range(max(0,t-1),t+1)]+[(U[t],1)],-np.inf,1,'min_down')
        add([(C[t],1),(B[t],-400)],-np.inf,0,'charge_mode')
        add([(W[t],1),(B[t],400)],-np.inf,400,'discharge_mode')
        add([(G[t],1),(P,-1)],-np.inf,0,'peak')
        add([(M[t],1),(R[t],1),(U[t],-mcap)],-np.inf,0,'generator_reserve')
        add([(G[t],1),(Q[t],1)],-np.inf,gcap,'grid_reserve')
        add([(R[t],1),(Q[t],1)],150,np.inf,'reserve_requirement')
    add([(S[-1],1)],600,600,'terminal')
    # Avoid carrying new obligations past horizon (a simplifying policy, not a physical necessity).
    hi[Y[-2:]]=0;hi[Z[-1]]=0
    return c,np.array(rows),np.array(low),np.array(high),lo,hi,ints,labels

def validate(x,d,gcap,mcap):
    if x is None or not np.all(np.isfinite(x)):return {'accepted':False,'reason':'no finite schedule'}
    g,m,ch,w,s,u,y,z,b,r,q,p=x[G],x[M],x[C],x[W],x[S],x[U],x[Y],x[Z],x[B],x[R],x[Q],x[P]
    pos=lambda a:float(max(0,np.max(a)))
    absmax=lambda a:float(np.max(abs(a)))
    prevu=np.r_[0,u[:-1]];prevm=np.r_[0,m[:-1]];replay=600+np.cumsum(.9*ch-w)
    errs={'power_balance_kw':absmax(g+m+.9*w-ch-d),'soc_replay':absmax(s-replay),'terminal_soc':abs(float(replay[-1]-600)), 'soc_bounds':max(pos(200-replay),pos(replay-1200)), 'grid_bounds':max(pos(-g),pos(g-gcap)), 'generator_bounds':max(pos(-m),pos(m-mcap*u),pos(150*u-m)), 'integer':absmax(np.r_[u,y,z,b]-np.round(np.r_[u,y,z,b])), 'binary_bounds':max(pos(-np.r_[u,y,z,b]),pos(np.r_[u,y,z,b]-1)), 'transitions':max(absmax(u-prevu-y+z),pos(y+z-1)), 'ramp':max(pos(m-prevm-250*prevu-300*y),pos(prevm-m-250*u-300*z)), 'min_up':max(max(0,sum(y[max(0,t-2):t+1])-u[t]) for t in range(H)), 'min_down':max(max(0,sum(z[max(0,t-1):t+1])+u[t]-1) for t in range(H)), 'battery_mode':max(pos(-ch),pos(-w),pos(ch-400*b),pos(w-400*(1-b)),pos(np.minimum(ch,w))), 'peak':max(pos(g-p),max(0,-p,p-gcap)), 'reserve':max(pos(-r),pos(-q),pos(r-125),pos(m+r-mcap*u),pos(g+q-gcap),pos(150-r-q)), 'terminal_commitment':max(absmax(y[-2:]),abs(float(z[-1])))}
    cost=float(g@PRICE/1000+.19*sum(m)+.012*sum(ch+w)+12*sum(u)+80*sum(y)+3*p)
    return {'accepted':max(errs.values())<=1e-6,'errors':errs,'cost_usd':cost,'starts':float(sum(y)),'peak_kw':float(p),'minimum_reserve_kw':float(min(r+q))}

def run():
    results=[]
    for name,gcap,mcap in [('normal',1250,650),('derated',1150,550),('impossible',700,200)]:
        c,a,l,h,lo,hi,ints,labels=model(D,gcap,mcap)
        for exp in (0,6,12,13):
            for seed in (17,380,379):
                rng=np.random.default_rng(seed);scale=10.**rng.permutation(np.linspace(-exp,exp,len(a)))
                if exp==13:
                    scale=np.ones(len(a));scale[labels.index(f'balance_{[16,17,18][seed%3]}')]=1e-12
                for mode in ('raw','verified'):
                    aa=a*scale[:,None];ll=l*scale;hh=h*scale
                    if mode=='verified':
                        s=np.max(abs(aa),axis=1);aa/=s[:,None];ll/=s;hh/=s
                    t=time.perf_counter();res=milp(c,integrality=ints,bounds=Bounds(lo,hi),constraints=LinearConstraint(aa,ll,hh),options={'time_limit':8,'mip_rel_gap':1e-6});ms=(time.perf_counter()-t)*1000
                    t=time.perf_counter();v=validate(res.x,D,gcap,mcap);verify_ms=(time.perf_counter()-t)*1000
                    # An independently checked feasible schedule is not a global optimality certificate.
                    row={'scenario':name,'mode':mode,'scale':exp,'seed':seed,'status':int(res.status),'success':bool(res.success),'solver_ms':ms,'verification_ms':verify_ms,'mip_gap':getattr(res,'mip_gap',None),'validation':v,'release':bool(res.success and v['accepted']) if mode=='verified' else bool(res.success)}
                    if res.x is not None:row['schedule']=res.x.tolist()
                    results.append(row)
    receipt={'scope':'synthetic MILP; no live data or hardware; reserve assumes grid headroom is available and no islanding','units':'kW,kWh,USD','environment':{'python':sys.version,'scipy':scipy.__version__,'platform':platform.platform()},'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'demand':D.tolist(),'prices':PRICE.tolist(),'rows':results}
    Path(__file__).with_name('stage2_receipt.json').write_text(json.dumps(receipt,indent=2,default=float))
    for name in ['normal','derated','impossible']:
        for mode in ['raw','verified']:
            rr=[r for r in results if r['scenario']==name and r['mode']==mode]; print(name,mode,'n',len(rr),'success',sum(r['success'] for r in rr),'valid',sum(r['validation']['accepted'] for r in rr),'false_success',sum(r['success'] and not r['validation']['accepted'] for r in rr),'status',[r['status'] for r in rr],'costs', sorted(set(round(r['validation']['cost_usd'],2) for r in rr if r['validation']['accepted'])),'max_balance',max([r['validation'].get('errors',{}).get('power_balance_kw',0) for r in rr]),'median_ms',round(float(np.median([r['solver_ms'] for r in rr])),2),'median_verify_ms',round(float(np.median([r['verification_ms'] for r in rr])),3),flush=True)
if __name__=='__main__':run()
