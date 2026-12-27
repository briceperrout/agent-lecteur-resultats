import os, re, json, difflib
from collections import Counter
from lecteur import essais, extraction, sec
from lecteur.consigne import neutraliser
from lecteur.controle import _normaliser
from lecteur.lecture import Lecture
from pathlib import Path
d=Path("essais/lot-1"); T={}
for x in essais.lire_tirage(d/"tirage.csv"):
    T[x.communique.cik]=extraction.texte(sec.recuperer(x.communique.url, os.environ["SEC_CONTACT"]))
serre=lambda s: re.sub(r"[^a-z0-9]+","",s.lower())
def mots(s): return re.findall(r"[A-Za-z0-9.,%']+", s)
for m in ("gemma","qwen"):
    C=Counter(); ex={}
    for l in open(d/f"lectures-{m}.jsonl"):
        x=Lecture.depuis_ligne(l); t=_normaliser(neutraliser(T[x.communique.cik])[:x.donnes]); st=serre(t)
        for n in x.notes:
            if n.exacte: continue
            c=_normaliser(n.citation); sc=serre(c)
            if c=="NON DIT": k="non dit mal note"
            elif sc in st: k="A meme lettres et chiffres, seule la ponctuation ou la mise en forme differe" if c not in t else "B present tel quel, refuse par une regle (moins de 5 mots, nombre tronque)"
            else:
                parts=[p for p in re.split(r"\.\.\.|…|(?<=[.;:!?|]) ",n.citation) if len(serre(p))>8]
                if len(parts)>1 and all(serre(p) in st for p in parts): k="C passages exacts, mais colles ensemble"
                else:
                    b=difflib.SequenceMatcher(None,st,sc,autojunk=False).find_longest_match()
                    k="D un seul bout modifie (plus de 70 % recopie)" if b.size>.7*len(sc) else "E reformule ou recompose"
            C[k]+=1; ex.setdefault(k,[]).append((x.communique.ticker,n.critere,n.citation[:130].replace("\n"," / ")))
    print("RES",m,json.dumps(C,ensure_ascii=False))
    for k,v in ex.items():
        for e in v[:: max(1,len(v)//5)][:5]: print("EX",m,k[:1],e)
