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
MOUVEMENT = r"(?:new|added|adding|record|strong\w*|robust|solid|healthy|higher|lower|ris\w+|rose|grew|grow\w*|up|down|increas\w+|declin\w+|decreas\w+|accelerat\w+|soft\w*|weak\w*|delay\w*|welcom\w+|continu\w+|remain\w*|broad-based|hold\w* back)"
SUJETS = {
    "previsions": rf"\b(?:{GUIDANCE})",
    # Un mot comme « clients » ne suffit pas : il lui faut un mouvement, tout près.
    "demande": r"\b(?:orders?|backlog|book(?:ings?|ed)|contracted|pipeline(?! of (?:\w+ )?innovation)|signed|occupancy|leas(?:ed|ing|es)|shipments?|remaining performance obligations?"
               r"|ARR|RPO|new rooms|(?:contracts?|projects?) awards?|awarded|agreements? (?:[^|.;]{0,40} )?with|(?:long-term|multi-?year|\d+-year)[^|.;]{0,80}(?:agreements?|contracts?)|commitments? from"
               r"|adoption by|soft(?:er|ness)? market|market conditions|uptake"
               rf"|{MOUVEMENT}(?: [\w.-]+){{0,3}} (?:customers?|consumers?|clients?|volumes?|subscribers?|users?|commitments?|agreements?|contracts?|adoption|demand|membership|enrollment|rated issuance|issuance volumes?)"
               rf"|(?:customers?|consumers?|clients?|volumes?|subscribers?|users?|commitments?|contracts?|adoption|demand|membership|enrollment|rated issuance|issuance volumes?)(?: [\w.,’'%-]+){{0,6}} {MOUVEMENT})\b",
    "benefice": r"\b(?:net (?:income|loss|earnings|\(loss\))|(?:income|earnings|profit) attributable|(?:earnings|income|loss|\(loss\)) per|EPS|FFO"
                r"|(?:cash (?:flows?|provided|generated|used)[^|.;]{0,40}operat)|operating cash|(?:adjusted|operating|comparable|core) earnings|one-time|tariff refunds?)",
    # Un élément exceptionnel se cite avec son seul montant.
    "marges": r"\b(?:margins?|return on sales|ROS|as a percentage of (?:net )?(?:sales|revenues?)|gross profit|operating (?:income|profit|loss|earnings|EBIT\d?)"
              r"|(?:income|earnings|profit|loss)(?: \((?:loss|income)\))? from operations)\b",
    "mauvaises_nouvelles": r"\b(?:impair\w+|restructur\w+|severance|litigation|lawsuits?|legal|settle\w*|investigat\w+|recalls?|closures?|clos(?:e|ing) (?:of|our|the|its)"
                           r"|shut\w*|fire|strike|terminat\w+|charges?|penalt\w+|disput\w+|write[- ]?(?:downs?|offs?)|incident|outages?|hurricane|separation"
                           r"|workforce|layoffs?|corrections?|MDCs?|optimization|transform\w*|cost[- ]reduction|weakness|delays?"
                           r"|(?:acquisition|merger|integration|transaction)(?:[- ]related)? (?:expenses?|costs?)|merger (?:and|&) integration"
                           r"|extinguishment of debt|debt extinguishment|(?:negatively|unfavorabl[ey]) impact\w*|unfavorable (?:\w+ )?adjustments?)\b",
}
# Une phrase exclue ne masque pas ses voisines ; un avertissement sur les risques exclut toute la ligne.
EXCLUS_LIGNE = {
    "previsions": r"forward-looking|\battain expected\b|, \(\d+\)\s*$",
    "demande": r"forward-looking|^About (?!\d)|\bis (?:the|a) (?:global |world |leading )|practical expedient|accounts receivable|cost of|impairment|\bthe following:\s*$",
    "benefice": r"adjustments to reconcile|today reported|\bapprox\b|forward-looking",
    "marges": r"\bapprox\b|forward-looking",
    "mauvaises_nouvelles": r"forward-looking|risks? (?:and|factors)",
}
EXCLUS_PHRASE = {
    "previsions": r"\b(?:webcast|conference call)\b|\b(?:expenses?|costs?) guidance",
    "demande": r"\bcomp(?:arable)?(?: store)? sales|\b(?:webcast|conference call)\b|\bnon-GAAP\b|\bdemand deposits|\bexploration agreement",
    "benefice": r"\bguidance\b|attributable to (?:the )?non-?controlling",
    "marges": r"EBITDA(?!\d?\s+margin)|\((?:previously|prior)|\b(?:guidance|outlook|expect(?:s|ed)?)\b|\|\s*to\s*\|"
              r"|\boperating earnings\b.*\bper share|\bbusiness segment operating|^(?!.*\b(?:operating|gross) (?:income )?margin).*\bsegment margin",
    "mauvaises_nouvelles": r"\bnon-GAAP\b|\bdividends?\b|\baccumulated (?:depletion|depreciation|amortization)|\bfor the (?:six|nine|twelve)[- ]months?\b|\bimpact\w*[^.;|]*\b(?:currenc|foreign exchange)|\(recover(?:y|ies)\)[^|]*\|\s*\$?\s*\(",
}
CHIFFRES = {"previsions": 1, "demande": 0, "benefice": 2, "marges": 1, "mauvaises_nouvelles": 0}
CUMUL = re.compile(r"\b(?:first )?(?:nine|six) months|year[- ]to[- ]date|\b(?:39|26) weeks", re.I)
TRIMESTRE = re.compile(r"\bthree\b|quarter|\b13 weeks", re.I)
_SUJETS = {c: re.compile(r, re.I) for c, r in SUJETS.items()}
_EXCLUS = {c: re.compile(r, re.I) for c, r in EXCLUS_LIGNE.items()}
_PHRASE = {c: re.compile(r, re.I) for c, r in EXCLUS_PHRASE.items()}
_FIN_DE_PHRASE = re.compile(r"[.!?][”\"’)]*\s+(?=[A-Z“\"($])")
_CELLULE = re.compile(r"\|\s*(?=[($€£~\d])[^|]*\d")  # case de tableau qui commence par un nombre
# Sans montant, une mauvaise nouvelle doit être un fait, pas une définition.
_FAIT = re.compile(r"\b(?:recogni[sz]\w+|record(?:ed|s|ing)|incur\w+|announc\w+|entered|reached|agree[ds]?|settled?|expects?|issued|include[sd]?|reflect\w*|caused|closed|driven)\b", re.I)
_EXCEPTIONNEL = re.compile(r"\bone-time|tariff refunds?", re.I)
_DATE = re.compile(rf"\b{MOIS} \d{{1,2}}(?:, 20\d\d)?\b", re.I)
_RIEN = re.compile(r"^[^|]*\|\s*(?:[—–-]|\$?\s*[—–-]|\$?\s*0(?:\.0+)?)\s*\|")  # rangée dont le premier chiffre, celui du trimestre, est vide
_MARGE_SANS_CHIFFRE = re.compile(r"\b(?:higher|lower|improved|weaker|stronger) (?:\w+ ){0,3}margins?\b", re.I)  # se cite sans chiffre
_CLAIR = {  # ce dont un communiqué ne parle pas par hasard
    "demande": re.compile(r"\b(?:backlog|bookings|orders|demand|uptake|occupancy|leased|signed (?:\w+ ){0,2}leases|remaining performance obligations?|ARR|membership|rated issuance)\b", re.I),
    "mauvaises_nouvelles": re.compile(r"^[^|]*\b(?:restructuring|impairment|severance|settlement charge|(?:acquisition|merger|integration|transaction)(?:[- ]related)? (?:expenses?|costs?)|merger (?:and|&) integration)\b[^|]*\|\s*\(?\$?\s*\(?\d"
                                      r"|\b(?:negatively|unfavorabl[ey]) (?:impact\w*|(?:\w+ )?adjustments?)(?: [^\s|]+){0,9} \$\d"
                                      r"|\$\d[^|.]*(?:\.\d[^|.]*)?\b(?:acquisition|merger|transaction)(?:[- ]related)? (?:expenses|costs)\b", re.I),
    "marges": _MARGE_SANS_CHIFFRE,
    "previsions": re.compile(r"\b(?:rais|increas|lower|cut|reaffirm|reiterat|maintain|narrow|updat)\w*\b[^.|]{0,60}\b(?:guidance|outlook|forecast)\b", re.I),
}


def _exclues(critere: str, ligne: str) -> list[tuple[int, int]]:
    """Étendue des phrases exclues. Une rangée de tableau est une seule phrase."""
    bornes = [0, *([] if "|" in ligne else [m.end() for m in _FIN_DE_PHRASE.finditer(ligne)]), len(ligne)]
    return [(a, b) for a, b in zip(bornes, bornes[1:]) if _PHRASE[critere].search(ligne[a:b])]


_GUIDANCE, _CHANGEMENT = re.compile(r"\b(?:guidance|outlook)\b", re.I), re.compile(CHANGEMENT, re.I)


def _fins(ligne: str, suite: list[str], critere: str, sous_un_titre: bool) -> list[tuple[int, int]]:
    """Pour chaque début possible, la première position où le passage contient le sujet et les chiffres du critère."""
    if _EXCLUS[critere].search(ligne) or critere in ("benefice", "marges") and CUMUL.search(ligne) and not TRIMESTRE.search(ligne):
        return []
    if critere == "benefice" and any("reconcile" in x.lower() for x in suite[:12]) or critere == "mauvaises_nouvelles" and _RIEN.search(ligne):
        return []
    if critere == "benefice" and "|" in ligne and len(_CELLULE.findall(ligne)) < 2:
        return []
    exclues = _exclues(critere, ligne)
    mots = [(m.start(), m.end()) for m in re.finditer(r"\S+", ligne)]
    sujets = [m.end() for m in _SUJETS[critere].finditer(ligne)], [m.start() for m in _SUJETS[critere].finditer(ligne)]
    chiffres = [(m.start(), m.end()) for m in CHIFFRE.finditer(_DATE.sub(lambda m: " " * len(m[0]), ligne))]
    changements = [(m.start(), m.end()) for m in _CHANGEMENT.finditer(ligne)] if critere == "previsions" and _GUIDANCE.search(ligne) else []
    besoin = 1 if critere == "benefice" and _EXCEPTIONNEL.search(ligne) else CHIFFRES[critere]
    if critere == "marges" and _MARGE_SANS_CHIFFRE.search(ligne):
        besoin = 0
    if critere == "mauvaises_nouvelles" and not chiffres and not _FAIT.search(ligne):
        return []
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
        if any(a < fin and debut < b for a, b in exclues):
            continue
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


def est_clair(critere: str, passage: str) -> bool:
    return bool((clair := _CLAIR.get(critere)) and clair.search(passage))


def reperes(ordre: tuple[str, ...], texte: str) -> str:
    """Les premières lignes trouvées pour chaque critère, à montrer au modèle."""
    blocs = []
    for critere in ordre:
        vues = list(dict.fromkeys(" ".join(ligne.split()) for _, ligne, _ in _par_ligne(critere, texte)))[:PAR_CRITERE]
        blocs += [f"[{critere}]", *(f"- {x if len(x) <= LONGUEUR else x[:LONGUEUR].rsplit(' ', 1)[0] + ' (…)'}" for x in vues or ["none found"])]
    return "\n".join(blocs)


CANDIDATS, LONGUEUR_CITATION = 12, 40  # passages proposés à la relecture ; mots, au plus, par passage
_FIN = re.compile(r"[.!?][”\"’')\]]*$")
_ABREVIATION = re.compile(r"(?:^|\W)(?:[A-Za-z]|U\.S|U\.K|E\.U|Inc|Corp|Co|Ltd|No|Nos|vs|Dr|Mr|Ms|Mrs|Jr|St|approx|est|[JFMASOND][a-z]{2,3})\.$")


def _jusqu_a_la_phrase(mots: list[str], minimum: int) -> list[str]:
    """Coupe à la fin de la phrase, après `minimum` mots et cinq vrais mots, ou au nombre de mots permis."""
    vrais = 0
    for i, mot in enumerate(mots[:LONGUEUR_CITATION], 1):
        vrais += bool(re.search(r"\w", mot))
        if i >= minimum and vrais >= MOTS_MINIMUM and _FIN.search(mot) and not _ABREVIATION.search(mot):
            return mots[:i]
    return mots[:max(LONGUEUR_CITATION, minimum)]


def raccourcir(citation: str) -> str:
    return " ".join(_jusqu_a_la_phrase(citation.split(), MOTS_MINIMUM))


def candidats(critere: str, texte: str, deja: list[str] = ()) -> list[str]:
    """Passages à proposer à la relecture : une phrase ou une rangée chacun, dans l'ordre du texte, après ceux de `deja`."""
    mots, clair, trouves = texte.split(), _CLAIR.get(critere), []
    for rang, ligne, debuts in _par_ligne(critere, texte):
        fin_de_ligne, libre = rang + len(ligne.split()), 0
        for a, b in debuts:
            if a < libre:
                continue  # cette phrase est déjà prise
            passage = _jusqu_a_la_phrase(mots[rang + a:max(fin_de_ligne, rang + b)], b - a)
            libre = a + len(passage)
            trouves.append((not (clair and clair.search(" ".join(passage))), len(trouves), " ".join(passage)))
    gardes = list(deja)
    for _, _, p in sorted(trouves):
        if len(gardes) < CANDIDATS and not any(p in g or g in p for g in gardes):
            gardes.append(p)
    ordre = {p: i for _, i, p in reversed(trouves)}
    return gardes[:len(deja)] + sorted(gardes[len(deja):], key=ordre.get)
