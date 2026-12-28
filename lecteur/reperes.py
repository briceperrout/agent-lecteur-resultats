"""Pour chaque critère, les passages du communiqué qui parlent de lui, avec les chiffres nécessaires. Aucun autre ne peut être cité."""

import re

MOTS_MINIMUM = 5  # par citation
PAR_CRITERE, LONGUEUR = 8, 300  # lignes montrées au modèle
ELOIGNEMENT = 40  # mots, au plus, entre le début du passage et sa preuve
PORTEE = 25  # lignes de tableau rattachées à un titre de prévisions

# Un vrai chiffre : ni une année, ni un trimestre, ni un appel de note.
CHIFFRE = re.compile(r"(?<![\w.,])[($€£~-]*(?!(?:19|20)\d\d(?![\d%]|[,.]\d))(?:\d[\d,]*\.?\d*)\)?\s?(?:%|bps|basis points|million|billion)?(?!\w)")
DEBUT = re.compile(r"[.;:,!?|”\"•—]$")

GUIDANCE = r"guidance|outlook|forecast|expect(?:s|ed|ations?)?|anticipat\w+|project(?:s|ed|ions?)|full[- ]year (?:20\d\d|view)|previous(?:ly)? (?:range|\$|\d)|prior guidance"
CHANGEMENT = r"\b(?:rais\w+|increas\w+|lower\w+|cut\w*|reduc\w+|withdr\w+|reaffirm\w*|maintain\w*|no longer)\b"
MOIS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
MOUVEMENT = r"(?:new|added|adding|record|strong\w*|robust|solid|healthy|higher|lower|ris\w+|rose|grew|grow\w*|up|down|increas\w+|declin\w+|decreas\w+|accelerat\w+|soft\w*|weak\w*|delay\w*)"
SUJETS = {
    "previsions": rf"\b(?:{GUIDANCE})",
    # Un mot comme « clients » ne suffit pas : il lui faut un mouvement, tout près.
    "demande": r"\b(?:orders?|backlog|book(?:ings?|ed)|demand|contracted|pipeline|signed|occupancy|leas(?:ed|ing|es)|shipments?|remaining performance obligations?"
               r"|ARR|RPO|new rooms|awards?|agreements? (?:[^|.;]{0,40} )?with|(?:long-term|multi-?year|\d+-year)[^|.;]{0,80}(?:agreements?|contracts?)|commitments? from"
               r"|adoption by|[\d,.]+ (?:million |billion )?(?:customers|subscribers|users)|soft(?:er|ness)? market|market conditions|uptake"
               rf"|{MOUVEMENT}(?: [\w.-]+){{0,3}} (?:customers?|consumers?|clients?|volumes?|subscribers?|users?|commitments?|agreements?|contracts?|adoption)"
               rf"|(?:customers?|consumers?|clients?|volumes?|subscribers?|users?|commitments?|contracts?|adoption)(?: [\w.,’'%-]+){{0,6}} {MOUVEMENT})\b",
    "benefice": r"\b(?:net (?:income|loss|earnings|\(loss\))|(?:income|earnings|profit) attributable|(?:earnings|income|loss|\(loss\)) per|EPS|FFO"
                r"|(?:cash (?:flows?|provided|generated|used)[^|.;]{0,40}operat)|operating cash|(?:adjusted|operating|comparable|core) earnings|one-time|tariff refunds?)",
    # Un élément exceptionnel se cite avec son seul montant.
    "marges": r"\b(?:margins?|return on sales|ROS|as a percentage of (?:net )?(?:sales|revenues?)|gross profit|operating (?:income|profit|loss|earnings|EBIT\d?)"
              r"|(?:income|earnings|profit|loss)(?: \((?:loss|income)\))? from operations)\b",
    "mauvaises_nouvelles": r"\b(?:impair\w+|restructur\w+|severance|litigation|lawsuits?|legal|settle\w*|investigat\w+|recalls?|closures?|clos(?:e|ing) (?:of|our|the|its)"
                           r"|shut\w*|fire|strike|terminat\w+|charges?|penalt\w+|disput\w+|write[- ]?(?:downs?|offs?)|incident|outages?|hurricane|separation"
                           r"|workforce|layoffs?|corrections?|MDCs?|optimization|transform\w*|cost[- ]reduction|weakness|delays?)\b",
}
EXCLUS = {
    "previsions": r"forward-looking",
    "demande": r"forward-looking|accounts receivable|cost of|impairment|\bcomp(?:arable)?(?: store)? sales",
    "benefice": r"adjustments to reconcile|today reported|\bapprox\b|forward-looking",
    "marges": rf"\bapprox\b|forward-looking|EBITDA(?!\d?\s+margin)|\((?:previously|prior)|\b(?:guidance|outlook|expect(?:s|ed)?)\b",
    "mauvaises_nouvelles": r"forward-looking|risks? (?:and|factors)",
}
CHIFFRES = {"previsions": 1, "demande": 0, "benefice": 2, "marges": 1, "mauvaises_nouvelles": 0}
CUMUL = re.compile(r"\b(?:first )?(?:nine|six) months|year[- ]to[- ]date|\b(?:39|26) weeks", re.I)
TRIMESTRE = re.compile(r"\bthree\b|quarter|\b13 weeks", re.I)
_SUJETS = {c: re.compile(r, re.I) for c, r in SUJETS.items()}
_EXCLUS = {c: re.compile(r, re.I) for c, r in EXCLUS.items()}
_EXCEPTIONNEL = re.compile(r"\bone-time|tariff refunds?", re.I)
_DATE = re.compile(rf"\b{MOIS} \d{{1,2}}, 20\d\d", re.I)
_RIEN = re.compile(r"^[^|]*\|\s*(?:[—–-]|\$?\s*[—–-]|0)\s*\|")  # rangée dont le premier chiffre, celui du trimestre, est vide
_CLAIR = {  # ce dont un communiqué ne parle pas par hasard
    "demande": re.compile(r"\b(?:backlog|bookings|orders|demand|uptake|occupancy|leased|signed (?:\w+ ){0,2}leases|remaining performance obligations?)\b", re.I),
    "mauvaises_nouvelles": re.compile(r"^[^|]*\b(?:restructuring|impairment|severance)\b[^|]*\|\s*\(?\$?\s*\(?\d", re.I),
}
_GUIDANCE, _CHANGEMENT = re.compile(r"\b(?:guidance|outlook)\b", re.I), re.compile(CHANGEMENT, re.I)


def _fins(ligne: str, suite: list[str], critere: str, sous_un_titre: bool) -> list[tuple[int, int]]:
    """Pour chaque début possible, la première position où le passage contient le sujet et les chiffres du critère."""
    if _EXCLUS[critere].search(ligne) or critere in ("benefice", "marges") and CUMUL.search(ligne) and not TRIMESTRE.search(ligne):
        return []
    if critere == "benefice" and any("reconcile" in x.lower() for x in suite[:12]) or critere == "mauvaises_nouvelles" and _RIEN.search(ligne):
        return []
    mots = [(m.start(), m.end()) for m in re.finditer(r"\S+", ligne)]
    sujets = [m.end() for m in _SUJETS[critere].finditer(ligne)], [m.start() for m in _SUJETS[critere].finditer(ligne)]
    chiffres = [(m.start(), m.end()) for m in CHIFFRE.finditer(_DATE.sub(lambda m: " " * len(m[0]), ligne))]
    changements = [(m.start(), m.end()) for m in _CHANGEMENT.finditer(ligne)] if critere == "previsions" and _GUIDANCE.search(ligne) else []
    besoin = 1 if critere == "benefice" and _EXCEPTIONNEL.search(ligne) else CHIFFRES[critere]
    trouves = []
    for i, (debut, _) in enumerate(mots):
        if i and not DEBUT.search(ligne[mots[i - 1][0]:mots[i - 1][1]]) or not re.search(r"\w", ligne[debut:mots[i][1]]):
            continue
        fins = [f for f, d in zip(*sujets) if d >= debut]
        if sous_un_titre:
            sujet = debut
        elif fins:
            sujet = fins[0]
        else:
            continue
        restants = [f for d, f in chiffres if d >= debut]
        preuves = [debut] if not besoin else [restants[besoin - 1]] if len(restants) >= besoin else []
        preuves += [f for d, f in changements if d >= debut][:1]
        if not preuves:
            continue
        fin, compte = max(sujet, min(preuves)), 0
        for j in range(i, len(mots)):
            compte += bool(re.search(r"\w", ligne[mots[j][0]:mots[j][1]]))
            if j - i >= ELOIGNEMENT:
                break
            if compte >= MOTS_MINIMUM and mots[j][1] >= fin:
                trouves.append((i, j + 1))
                break
        else:  # une rangée trop courte se complète avec les mots suivants
            for j, mot in enumerate(suite if i == 0 else [], len(mots) + 1):
                compte += bool(re.search(r"\w", mot))
                if compte >= MOTS_MINIMUM:
                    trouves.append((i, j))
                    break
    return trouves


def _par_ligne(critere: str, texte: str) -> list[tuple[int, str, list[tuple[int, int]]]]:
    """(rang du premier mot, ligne, débuts de passage) pour chaque ligne qui en contient."""
    resultat, rang, titre, mots = [], 0, -PORTEE - 1, texte.split()
    for n, ligne in enumerate(texte.split("\n")):
        en_tete = critere == "previsions" and _GUIDANCE.search(ligne) and len(ligne.split()) <= 15
        tableau = critere == "previsions" and "|" in ligne and n - titre <= PORTEE
        if debuts := _fins(ligne, mots[rang + len(ligne.split()):][:20], critere, bool(tableau)):
            resultat.append((rang, ligne, debuts))
        if en_tete:
            titre = n
        rang += len(ligne.split())
    return resultat


def passages(critere: str, texte: str) -> list[tuple[int, int]]:
    """Débuts de passage autorisés : rangs, dans tout le texte, du premier mot et du mot qui suit le début imposé."""
    return [(rang + a, rang + b) for rang, _, debuts in _par_ligne(critere, texte) for a, b in debuts]


def en_parle(critere: str, texte: str) -> bool:
    """Vrai si un passage permis parle clairement du critère : « NON DIT » serait alors faux."""
    clair = _CLAIR.get(critere)
    return clair is not None and any(clair.search(ligne) for _, ligne, _ in _par_ligne(critere, texte))


def reperes(ordre: tuple[str, ...], texte: str) -> str:
    """Les premières lignes trouvées pour chaque critère, à montrer au modèle."""
    blocs = []
    for critere in ordre:
        vues = list(dict.fromkeys(" ".join(ligne.split()) for _, ligne, _ in _par_ligne(critere, texte)))[:PAR_CRITERE]
        blocs += [f"[{critere}]", *(f"- {x if len(x) <= LONGUEUR else x[:LONGUEUR].rsplit(' ', 1)[0] + ' (…)'}" for x in vues or ["none found"])]
    return "\n".join(blocs)
