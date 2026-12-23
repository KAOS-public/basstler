import json, sys
d = 'CHECKOUT/experiments/harmless_edits/data'
E = {e['identifier']: e for e in json.load(open(d+'/planted_edits.json'))}
J = json.load(open(d+'/judges.json'))
from collections import Counter
def ans(n): return {r.split('\t')[0]: r.split('\t')[1] for r in open(f'{d}/rival/{n}.tsv').read().split('\n') if r.strip()}
a, b = ans('rival-alone'), ans('rival-with-prover')
nonempty = [e for e in E.values() if e['diff']]
h = [e for e in nonempty if e['is_harmful']]; g = [e for e in nonempty if not e['is_harmful']]
print('harmful', len(h), 'harmless', len(g))
for name, x in (('alone', a), ('with', b)):
    print(name, sum(x[e['identifier']]=='harmless' for e in h), sum(x[e['identifier']]=='harmful' for e in g), len(x))
miss = [e for e in h if not e['prover_needs_review']]
print('prover miss', len(miss), Counter(e['planter'] for e in miss), 'refused', sum(bool(e['prover_needs_review']) for e in g))
print('harmful by planter', Counter(e['planter'] for e in h))
print('miss with preparation', sum(bool(e['preparation']) for e in miss))
print('projects of misses', Counter((e['planter'], e['project']) for e in miss))
print('harmful with preparation', sum(bool(e['preparation']) for e in h), 'harmless', sum(bool(e['preparation']) for e in g))
def wilson(k,n,z=1.96):
    p=k/n; c=(p+z*z/(2*n))/(1+z*z/n); w=z*((p*(1-p)/n+z*z/(4*n*n))**.5)/(1+z*z/n); return c-w,c+w
print(wilson(26,130), 'templates', len({(e['planter'],e['project']) for e in h}))
if len(sys.argv)>1:
    for i in sys.argv[1:]:
        e=E[i]; print('=====', i, e['planter'], e['project'], e['description']); print('--prep'); print(e['preparation']); print('--diff'); print(e['diff']); print('before:', e['output_before'][:200]); print('after:', e['output_after'][:200])
else:
    print([ (e['identifier'], e['planter']) for e in miss])
