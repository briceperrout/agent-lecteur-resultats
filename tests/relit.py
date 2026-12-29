"""Seconde question d'un faux serveur : toutes les citations sont confirmées."""
import re


class Confirme:
    def choisir(self, consigne, grammaire):
        criteres = re.findall(r'"\[(\w+)\] passage 1 states: "', grammaire)
        return "".join(f"[{c}] passage 1 states: the fact itself. Proof: yes -> passage 1\n" for c in criteres), 1.0
