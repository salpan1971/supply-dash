import json, re, sys
S = sys.argv[1]  # scratch dir with fetched json
n = lambda s: int(s.replace(',', '').replace('+', ''))
oh = json.load(open(f'{S}/ohlc.json'))[-250:]
tr = sorted(json.load(open(f'{S}/t1.json')), key=lambda x: x['bizdate'])
flow = {x['bizdate']: dict(f=n(x['foreignerPureBuyQuant']), i=n(x['organPureBuyQuant']), p=n(x['individualPureBuyQuant']), h=float(x['foreignerHoldRatio'].strip('%'))) for x in tr}
# 12-10: 대시보드(market.json) 잠정치 억원 -> 주 환산
mk = json.load(open('/home/user/supply-dash/data/market.json'))
r1 = [r for r in mk['periods']['1']['f_buy'] if r[0] == '000660'][0]
close = oh[-1][4]
flow['20261210'] = dict(f=round(r1[2] * 1e8 / close), i=round(r1[3] * 1e8 / close), p=None, h=49.34, est=True)
d = dict(
    ohlc=[dict(d=r[0], o=r[1], h=r[2], l=r[3], c=r[4], v=r[5]) for r in oh],
    flow=flow,
    q=json.load(open(f'{S}/fq.json'))['financeInfo'],
    a=json.load(open(f'{S}/fa.json'))['financeInfo'],
    reports=json.load(open(f'{S}/rep.json')),
    built=mk['built'],
)
tpl = open('/home/user/supply-dash/analysis/hynix_template.html').read()
html = tpl.replace('/*__DATA__*/null', json.dumps(d, ensure_ascii=False))
open('/home/user/supply-dash/analysis/hynix.html', 'w').write(html)
print(len(html))
