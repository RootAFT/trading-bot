import pandas as pd, backtest as b
data=b.load('data')
universes={'SPY+QQQ':['SPY','QQQ'],'All 5':['SPY','QQQ','AAPL','MSFT','NVDA']}
rows=[]
for uname,u in universes.items():
    sub={t:data[t] for t in u}
    for kind in ['dip','momentum']:
        for stop in [0.10,0.05,0.03]:
            tr,curve=b.run(sub,kind,stop=stop)
            s=b.summary(f'{uname} | {kind} | +5%/-{int(stop*100)}%',tr,curve)
            hit=(curve<=400)
            s['hit_-$100']=hit.idxmax().date() if hit.any() else 'never'
            s['lowest']=f'${curve.min():.0f}'
            yr=curve.resample('YE').last(); yr=pd.concat([pd.Series([500.0]),yr.reset_index(drop=True)])
            s['losing_years']=int((yr.pct_change().dropna()<0).sum())
            rows.append(s)
s=data['SPY'].Close
rows.append(dict(strategy='Benchmark: buy SPY & hold',final=f'${500*s.iloc[-1]/s.iloc[0]:.0f}',total_return=f'{s.iloc[-1]/s.iloc[0]-1:.0%}',worst_drop=f'{(s/s.cummax()-1).min():.0%}'))
s=data['QQQ'].Close
rows.append(dict(strategy='Benchmark: buy QQQ & hold',final=f'${500*s.iloc[-1]/s.iloc[0]:.0f}',total_return=f'{s.iloc[-1]/s.iloc[0]-1:.0%}',worst_drop=f'{(s/s.cummax()-1).min():.0%}'))
df=pd.DataFrame(rows).fillna('')
pd.set_option('display.width',250); print(df.to_string(index=False))
df.to_csv('results.csv',index=False)
