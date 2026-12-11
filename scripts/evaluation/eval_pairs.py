"""Forward-test the classifier on synthetic pairs without revealing expected labels."""
import json
import sys
from scripts.storage.library import Library, ROOT
from tempfile import TemporaryDirectory
def evaluate(folder):
    results=[]
    for pair in json.loads((ROOT/'evals/pairs.json').read_text()):
        lib=Library(folder)
        rows=[dict(id=k,text=pair[k],author=k,url='#'+k,coverage='公開合成示例',date='',example=True) for k in ('a','b')]
        items=lib.infer('classify',{'sources':rows,'existing':[],'preferences':[]})
        a,b=items
        observed=('separate-primary-topics' if a['topic']!=b['topic'] else
                  'same-section-two-sources' if a['anchor']==b['anchor'] else 'same-topic-distinct-sections')
        results.append(dict(case=pair['case'],expected=pair['expected'],actual=observed,pass_test=observed==pair['expected']))
        lib.db.close()
    return results
if __name__=='__main__':
    with TemporaryDirectory() as tmp: results=evaluate(sys.argv[1] if len(sys.argv)>1 else tmp)
    print(json.dumps(results,indent=2))
    sys.exit(int(any(not r['pass_test'] for r in results)))
