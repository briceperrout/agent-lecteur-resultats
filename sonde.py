import sys, time, subprocess
from datetime import date
from pathlib import Path
from lecteur import modele, reglages, sec, extraction, essais
from lecteur.consigne import consigne, neutraliser, ORDRES
import os
m=sys.argv[1]
f=modele.obtenir(m,Path("cache")); p=modele.programme(Path("cache"))
x=essais.lire_tirage(Path("essais/lot-1/tirage.csv"))[1].communique
t=extraction.texte(sec.recuperer(x.url,os.environ["SEC_CONTACT"]))
for special in (False,True):
    s=modele.Serveur(f,reglages(),p)
    if special: s._commande.append("--special")
    with s:
        for args in ({"enable_thinking":True},{"enable_thinking":False},{"reasoning_effort":"low"}):
            q=s._poster("/apply-template",{"messages":[{"role":"user","content":"Is 7 larger than 5? Answer yes or no."}],"chat_template_kwargs":args})["prompt"]
            r=s._poster("/completion",{"prompt":q,"n_predict":200,"temperature":0,"cache_prompt":False,"n_probs":1})
            print("RES",m,special,args,"FIN PROMPT",repr(q[-110:]),"DEBUT",repr(q[:160]) if not special else "")
            print("RES   ->",repr(r["content"]),r["stop_type"],r.get("stopping_word"),[c["token"] for c in r["completion_probabilities"]][:6],[c["token"] for c in r["completion_probabilities"]][-4:])
        if not special:
            d,_=extraction.couper(neutraliser(t),8000,s.compter)
            q=s._poster("/apply-template",{"messages":[{"role":"user","content":consigne(d,ORDRES[0])}],"chat_template_kwargs":{"enable_thinking":True,"reasoning_effort":"low"}})["prompt"]
            a=time.time(); r=s._poster("/completion",{"prompt":q,"n_predict":1500,"temperature":0,"cache_prompt":False})
            print("RES long",m,round(time.time()-a),"s",{k:round(v,1) for k,v in r["timings"].items() if "per_second" in k or k.endswith("_n")},r["stop_type"]); print("RES debut",repr(r["content"][:1500])); print("RES fin",repr(r["content"][-900:]))
            print("RES mem",subprocess.run("free -m | sed -n 2p",shell=True,capture_output=True,text=True).stdout)
