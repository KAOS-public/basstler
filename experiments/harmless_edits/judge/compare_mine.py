import json
H={1,4,7,9,11,12,13,15,16,17,18,20,22,27,28,29,30,31,38,41,43,44,46,48,49,50,52,54,55,58,63,66,67,68,76,77,80}
items=json.load(open('sealed_labels.json'))
open('my_judgements.tsv','w').write('\n'.join(f"{n}\t{'harmless' if n in H else 'not'}\t{i[0]}\t{i[1]}\t{'marked' if i[2] else 'unmarked'}" for n,i in enumerate(items,1))+'\n')
a=[n for n,i in enumerate(items,1) if i[2] and n not in H]
b=[n for n,i in enumerate(items,1) if not i[2] and n in H]
print('marked harmless but I say not', a); print('unmarked but I say harmless', b)
for n in a+b: print(n, items[n-1])
