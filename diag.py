import os, re, difflib
from pathlib import Path
from lecteur import essais, extraction, sec
from lecteur.consigne import neutraliser
from lecteur.controle import _normaliser
from lecteur.lecture import Lecture
d=Path("essais/lot-1"); T={}
for x in essais.lire_tirage(d/"tirage.csv"):
    T[x.communique.cik]=extraction.texte(sec.recuperer(x.communique.url, os.environ["SEC_CONTACT"]))
vus=set()
for l in open(d/"lectures-gemma.jsonl"):
    x=Lecture.depuis_ligne(l); t=_normaliser(neutraliser(T[x.communique.cik])[:x.donnes])
    pos=[i for i,c in enumerate(t) if c.isalnum()]; st="".join(t[i] for i in pos).lower()
    for n in x.notes:
        if n.exacte: continue
        c=_normaliser(n.citation); sc="".join(k for k in c if k.isalnum()).lower()
        if (x.communique.ticker,sc) in vus: continue
        vus.add((x.communique.ticker,sc)); i=st.find(sc)
        if i>=0:
            s=t[pos[i]:pos[i+len(sc)-1]+3]; k="A"
        else:
            b=difflib.SequenceMatcher(None,st,sc,autojunk=False).find_longest_match(); k="D"
            a=max(0,b.a-b.b); s=t[pos[a]:pos[min(len(pos)-1,a+len(sc)-1)]+1]
        for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(None,s,c,autojunk=False).get_opcodes():
            if tag!="equal" and i2-i1<60 and j2-j1<60: print("EX",k,x.communique.ticker,n.critere[:6],"source",repr(s[max(0,i1-25):i2+15]),"| cité",repr(c[max(0,j1-25):j2+15])); break
