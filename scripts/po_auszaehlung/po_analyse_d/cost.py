import json,pickle
P=pickle.load(open('parsed.pkl','rb'));ALLS=P['ALLS']
for S in ALLS:
    if S['job']!='RSYM-DHL': continue
    last=None;n=0
    for line in open(S['path'],encoding='utf-8',errors='replace'):
        if '"type":"cost-state"' in line[:40]:
            last=json.loads(line);n+=1
    m=S['calls'];sc=[a for X in S['subs'] for a in X['calls']]
    f=lambda c:(sum(a['in'] for a in c),sum(a['cc'] for a in c),sum(a['cr'] for a in c),sum(a['out'] for a in c))
    print(S['sid'],'cost-state n=',n, last and round(last['totalCostUSD'],2), 'subs',len(S['subs']))
    print('   main in/cc/cr/out',f(m),' sub',f(sc))
    if last: print('   modelUsage',json.dumps(last['modelUsage'])[:900])
