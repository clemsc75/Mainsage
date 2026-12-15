#!/usr/bin/env python3
"""Lecture et réglage de la cadence d'une caméra ONVIF (Wansview Q5).

La caméra n'expose ONVIF (port 8899) que quelques dizaines de secondes après
son démarrage. L'outil peut donc attendre l'ouverture du port, puis fait tout
en une seule passe : horloge de la caméra, jeton signé, profils, options.

Les identifiants viennent de CAMERA_RTSP_URL (fichier .env), jamais d'un
argument. La caméra est un appareil non fiable : ses réponses sont bornées,
sans DTD, et nettoyées avant affichage.

Codes de sortie : 0 réussi, 1 identifiants refusés, 2 autre erreur.
"""

import argparse
import base64
import copy
import hashlib
import http.client
import ipaddress
import logging
import math
import os
import re
import secrets
import socket
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape

PORT_DEFAUT = 8899
CHEMIN_SERVICE = "/onvif/device_service"
TAILLE_MAXIMALE = 1_000_000
DELAI_REQUETE = 4.0
LONGUEUR_AFFICHEE = 200
TABLE_VOISINS = Path("/proc/net/arp")

NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
    "wsse": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd",
    "wsu": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd",
}
for _prefixe, _uri in NS.items():
    ET.register_namespace(_prefixe, _uri)

TYPE_MOT_DE_PASSE = (
    "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0"
    "#PasswordDigest"
)
TYPE_NONCE = (
    "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0"
    "#Base64Binary"
)
ADRESSE_MATERIELLE = re.compile(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")


class ErreurOnvif(Exception):
    """La caméra a répondu autrement que prévu."""


class ErreurAuthentification(ErreurOnvif):
    """La caméra refuse les identifiants."""


class ErreurReseau(ErreurOnvif):
    """La caméra est injoignable."""


class ErreurUsage(Exception):
    """Argument ou configuration invalide."""


# ------------------------------------------------------------------ utilitaires


def nettoyer(texte: str) -> str:
    """Retire les caractères non imprimables et borne la longueur."""
    return "".join(c for c in texte if c.isprintable())[:LONGUEUR_AFFICHEE]


def analyser_xml(donnees: bytes) -> ET.Element:
    try:
        texte = donnees.decode("utf-8")
    except UnicodeDecodeError as erreur:
        raise ErreurOnvif("réponse dans un encodage inattendu") from erreur
    # Pas de DTD : aucune expansion d'entité sur des données non fiables.
    if "<!doctype" in texte.lower() or "<!entity" in texte.lower() or "\x00" in texte:
        raise ErreurOnvif("réponse ignorée : contenu interdit")
    try:
        return ET.fromstring(texte)
    except (ET.ParseError, ValueError, LookupError) as erreur:
        raise ErreurOnvif("réponse illisible") from erreur


def entete_securite(utilisateur: str, mot_de_passe: str, cree: str, nonce: bytes) -> str:
    """En-tête SOAP WS-Security : mot de passe signé (SHA-1 de nonce, date, secret)."""
    empreinte = base64.b64encode(
        hashlib.sha1(nonce + cree.encode() + mot_de_passe.encode()).digest()
    ).decode()
    return (
        f'<s:Header><wsse:Security s:mustUnderstand="1" xmlns:wsse="{NS["wsse"]}" '
        f'xmlns:wsu="{NS["wsu"]}"><wsse:UsernameToken>'
        f"<wsse:Username>{escape(utilisateur)}</wsse:Username>"
        f'<wsse:Password Type="{TYPE_MOT_DE_PASSE}">{empreinte}</wsse:Password>'
        f'<wsse:Nonce EncodingType="{TYPE_NONCE}">{base64.b64encode(nonce).decode()}</wsse:Nonce>'
        f"<wsu:Created>{cree}</wsu:Created></wsse:UsernameToken></wsse:Security></s:Header>"
    )


def hotes_par_mac(mac: str, fichier: Path | None = None) -> list[str]:
    """Adresses IPv4 associées à une adresse matérielle, les plus récentes d'abord."""
    try:
        lignes = (fichier or TABLE_VOISINS).read_text().splitlines()[1:]
    except OSError:
        return []
    trouvees = []
    for ligne in lignes:
        champs = ligne.split()
        if len(champs) >= 4 and champs[3].lower() == mac.lower() and champs[2] != "0x0":
            trouvees.append(champs[0])
    return trouvees[::-1]


def trouver_hote_par_mac(mac: str, fichier: Path | None = None) -> str | None:
    hotes = hotes_par_mac(mac, fichier)
    return hotes[0] if hotes else None


# ----------------------------------------------------------------------- client


@dataclass
class Profil:
    jeton: str
    nom: str
    encodeur: ET.Element | None


@dataclass
class Options:
    cadence: tuple[int, int] | None
    gop: tuple[int, int] | None
    debit: tuple[int, int] | None
    resolutions: list[tuple[int, int]]


def texte_de(element: ET.Element | None, chemin: str, defaut: str = "?") -> str:
    trouve = None if element is None else element.find(chemin, NS)
    return nettoyer(trouve.text.strip()) if trouve is not None and trouve.text else defaut


def plage(racine: ET.Element, nom: str) -> tuple[int, int] | None:
    element = racine.find(f".//tt:{nom}", NS)
    try:
        return int(element.findtext("tt:Min", namespaces=NS)), int(element.findtext("tt:Max", namespaces=NS))
    except (AttributeError, TypeError, ValueError):
        return None


class ClientOnvif:
    def __init__(self, hote: str, port: int, utilisateur: str, mot_de_passe: str):
        self.hote = hote
        self.port = port
        self.utilisateur = utilisateur
        self.mot_de_passe = mot_de_passe
        self.ecart = timedelta(0)  # horloge de la caméra moins la nôtre

    def appeler(self, chemin: str, espace: str, operation: str, corps: str = "",
                authentifie: bool = True) -> ET.Element:
        entete = ""
        if authentifie:
            entete = entete_securite(self.utilisateur, self.mot_de_passe,
                                     self.instant_camera(), secrets.token_bytes(16))
        contenu = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<s:Envelope xmlns:s="{NS["s"]}">{entete}<s:Body>'
            f'<{operation} xmlns="{NS[espace]}">{corps}</{operation}></s:Body></s:Envelope>'
        )
        action = f'{NS[espace]}/{operation}'
        connexion = http.client.HTTPConnection(self.hote, self.port, timeout=DELAI_REQUETE)
        try:
            connexion.request("POST", chemin, body=contenu.encode(), headers={
                "Content-Type": f'application/soap+xml; charset=utf-8; action="{action}"'})
            reponse = connexion.getresponse()
            donnees = reponse.read(TAILLE_MAXIMALE + 1)
        except (OSError, http.client.HTTPException) as erreur:
            raise ErreurReseau(f"caméra injoignable sur {self.hote}:{self.port}") from erreur
        finally:
            connexion.close()
        if len(donnees) > TAILLE_MAXIMALE:
            raise ErreurOnvif("réponse trop volumineuse")
        try:
            racine = analyser_xml(donnees)
        except ErreurOnvif as erreur:
            raise ErreurOnvif(f"{erreur} (HTTP {reponse.status})") from erreur
        self.verifier_faute(racine)
        if reponse.status >= 400:
            raise ErreurOnvif(f"refus de la caméra (HTTP {reponse.status})")
        return racine

    @staticmethod
    def verifier_faute(racine: ET.Element) -> None:
        faute = racine.find(".//s:Fault", NS)
        if faute is None:
            return
        sous_code = "".join(faute.itertext())
        if "NotAuthorized" in sous_code:
            raise ErreurAuthentification("identifiants refusés par la caméra")
        raison = nettoyer(faute.findtext(".//s:Reason/s:Text", default="raison inconnue", namespaces=NS))
        raise ErreurOnvif(f"refus de la caméra : {raison}")

    def instant_camera(self) -> str:
        return (datetime.now(timezone.utc) + self.ecart).strftime("%Y-%m-%dT%H:%M:%SZ")

    def synchroniser_horloge(self) -> datetime | None:
        """Lit l'heure de la caméra : elle est en 1970 juste après son démarrage."""
        racine = self.appeler(CHEMIN_SERVICE, "tds", "GetSystemDateAndTime", authentifie=False)
        heure = racine.find(".//tt:UTCDateTime", NS)
        try:
            camera = datetime(
                int(heure.findtext("tt:Date/tt:Year", namespaces=NS)),
                int(heure.findtext("tt:Date/tt:Month", namespaces=NS)),
                int(heure.findtext("tt:Date/tt:Day", namespaces=NS)),
                int(heure.findtext("tt:Time/tt:Hour", namespaces=NS)),
                int(heure.findtext("tt:Time/tt:Minute", namespaces=NS)),
                int(heure.findtext("tt:Time/tt:Second", namespaces=NS)),
                tzinfo=timezone.utc,
            )
        except (AttributeError, TypeError, ValueError):
            return None
        self.ecart = camera - datetime.now(timezone.utc)
        return camera

    def chemin_media(self) -> str:
        """Chemin du service média. L'adresse annoncée peut être périmée : seul le chemin est gardé."""
        racine = self.appeler(CHEMIN_SERVICE, "tds", "GetCapabilities",
                              "<Category>Media</Category>")
        adresse = racine.findtext(".//tt:Media/tt:XAddr", namespaces=NS)
        chemin = urlsplit(adresse).path if adresse else ""
        return chemin if chemin.startswith("/") else CHEMIN_SERVICE

    def profils(self, chemin: str) -> list[Profil]:
        racine = self.appeler(chemin, "trt", "GetProfiles")
        resultat = []
        for profil in racine.findall(".//trt:Profiles", NS):
            resultat.append(Profil(
                jeton=profil.get("token", ""),
                nom=texte_de(profil, "tt:Name"),
                encodeur=profil.find("tt:VideoEncoderConfiguration", NS),
            ))
        if not resultat:
            raise ErreurOnvif("la caméra ne déclare aucun profil")
        return resultat

    def options(self, chemin: str, profil: Profil) -> Options:
        corps = (f"<ConfigurationToken>{escape(profil.encodeur.get('token', ''))}</ConfigurationToken>"
                 f"<ProfileToken>{escape(profil.jeton)}</ProfileToken>")
        racine = self.appeler(chemin, "trt", "GetVideoEncoderConfigurationOptions", corps)
        resolutions = []
        for element in racine.findall(".//tt:ResolutionsAvailable", NS):
            try:
                resolutions.append((int(element.findtext("tt:Width", namespaces=NS)),
                                    int(element.findtext("tt:Height", namespaces=NS))))
            except (TypeError, ValueError):
                continue
        return Options(plage(racine, "FrameRateRange"), plage(racine, "GovLengthRange"),
                       plage(racine, "BitrateRange"), resolutions)

    def appliquer_cadence(self, chemin: str, profil: Profil, cadence: int) -> None:
        """Remplace seulement la cadence : tout le reste de la configuration est conservé."""
        configuration = copy.deepcopy(profil.encodeur)
        limite = configuration.find(".//tt:FrameRateLimit", NS)
        if limite is None:
            raise ErreurOnvif("la configuration d'encodage ne contient pas de cadence")
        limite.text = str(cadence)
        configuration.tag = f"{{{NS['trt']}}}Configuration"
        corps = (ET.tostring(configuration, encoding="unicode")
                 + "<ForcePersistence>true</ForcePersistence>")
        self.appeler(chemin, "trt", "SetVideoEncoderConfiguration", corps)


# ------------------------------------------------------------------ présentation


def decrire_encodeur(encodeur: ET.Element | None) -> str:
    if encodeur is None:
        return "aucun encodeur vidéo"
    return (
        f"Encodeur « {texte_de(encodeur, 'tt:Name')} » : {texte_de(encodeur, 'tt:Encoding')} "
        f"{texte_de(encodeur, 'tt:Resolution/tt:Width')}x{texte_de(encodeur, 'tt:Resolution/tt:Height')}, "
        f"{cadence_de(encodeur)} i/s, {texte_de(encodeur, './/tt:BitrateLimit')} kbit/s, "
        f"GOP {texte_de(encodeur, './/tt:GovLength')}"
    )


def cadence_de(encodeur: ET.Element) -> str:
    return texte_de(encodeur, ".//tt:FrameRateLimit")


def decrire_options(options: Options) -> list[str]:
    def libelle(valeur, unite):
        return "inconnu" if valeur is None else f"{valeur[0]} à {valeur[1]} {unite}"
    lignes = [f"  Permis : cadence {libelle(options.cadence, 'i/s')}, "
              f"GOP {libelle(options.gop, '').strip()}, débit {libelle(options.debit, 'kbit/s')}"]
    if options.resolutions:
        lignes.append("  Résolutions : " + ", ".join(f"{w}x{h}" for w, h in options.resolutions))
    return lignes


# --------------------------------------------------------------------- arguments


def entier_borne(minimum: int, maximum: int):
    def convertir(texte: str) -> int:
        if not texte.isascii() or not texte.isdigit() or not minimum <= int(texte) <= maximum:
            raise argparse.ArgumentTypeError(f"entier attendu entre {minimum} et {maximum}")
        return int(texte)
    return convertir


def duree_valide(texte: str) -> float:
    try:
        duree = float(texte)
    except ValueError as erreur:
        raise argparse.ArgumentTypeError("durée en secondes attendue") from erreur
    if not math.isfinite(duree) or not 0 <= duree <= 600:
        raise argparse.ArgumentTypeError("durée attendue entre 0 et 600 secondes")
    return duree


def adresse_ipv4(texte: str) -> str:
    try:
        return str(ipaddress.IPv4Address(texte))
    except ValueError as erreur:
        raise argparse.ArgumentTypeError("adresse IPv4 attendue") from erreur


def adresse_materielle(texte: str) -> str:
    if not ADRESSE_MATERIELLE.match(texte):
        raise argparse.ArgumentTypeError("adresse matérielle attendue, comme aa:bb:cc:dd:ee:ff")
    return texte.lower()


def construire_analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    origine = analyseur.add_mutually_exclusive_group()
    origine.add_argument("--hote", type=adresse_ipv4,
                         help="adresse de la caméra (défaut : celle de CAMERA_RTSP_URL)")
    origine.add_argument("--mac", type=adresse_materielle,
                         help="adresse matérielle : l'adresse est retrouvée dans la table des voisins")
    analyseur.add_argument("--port", type=entier_borne(1, 65535), default=PORT_DEFAUT,
                           help=f"port ONVIF (défaut : {PORT_DEFAUT})")
    analyseur.add_argument("--attendre", type=duree_valide, default=0.0, metavar="SECONDES",
                           help="attend l'ouverture du port (redémarrez la caméra pendant ce temps)")
    analyseur.add_argument("--profil", help="jeton du profil à régler (défaut : le premier)")
    analyseur.add_argument("--appliquer-cadence", type=entier_borne(1, 120), metavar="N",
                           help="règle la cadence en images par seconde (modifie la caméra)")
    return analyseur


def identifiants(environnement) -> tuple[str, str, str | None]:
    """Utilisateur, mot de passe et adresse tirés de CAMERA_RTSP_URL, sans jamais l'afficher."""
    consigne = "Renseignez CAMERA_RTSP_URL dans .env, avec le compte local de la caméra (voir .env.example)."
    try:
        morceaux = urlsplit(environnement.get("CAMERA_RTSP_URL", ""))
        utilisateur, mot_de_passe = unquote(morceaux.username or ""), unquote(morceaux.password or "")
        hote = morceaux.hostname
    except ValueError as erreur:
        raise ErreurUsage(f"CAMERA_RTSP_URL illisible. {consigne}") from erreur
    if morceaux.scheme != "rtsp" or not utilisateur or not mot_de_passe:
        raise ErreurUsage(f"CAMERA_RTSP_URL absente ou sans identifiants. {consigne}")
    return utilisateur, mot_de_passe, hote


def attendre_port(options, hote_initial: str | None) -> str:
    """Retourne l'adresse dès que le port répond."""
    debut = time.monotonic()
    if options.attendre:
        print(f"Attente du port {options.port} pendant {options.attendre:g} s au plus...", flush=True)
    while True:
        candidats = hotes_par_mac(options.mac) if options.mac else [hote_initial]
        for hote in filter(None, candidats):
            try:
                with socket.create_connection((hote, options.port), timeout=0.3):
                    pass
            except OSError:
                continue
            print(f"Port {options.port} ouvert sur {hote} à {datetime.now():%H:%M:%S.%f}"[:-3], flush=True)
            return hote
        if time.monotonic() - debut >= options.attendre:
            cible = options.mac or hote_initial
            raise ErreurReseau(f"le port {options.port} de {cible} ne s'est pas ouvert"
                               + (f" en {options.attendre:g} s" if options.attendre else ""))
        time.sleep(0.1)


# --------------------------------------------------------------------- programme


def executer(options, environnement) -> None:
    utilisateur, mot_de_passe, hote_url = identifiants(environnement)
    hote_initial = options.hote or hote_url
    if not options.mac:
        try:
            hote_initial = adresse_ipv4(hote_initial or "")
        except argparse.ArgumentTypeError as erreur:
            raise ErreurUsage("l'adresse de la caméra doit être une adresse IPv4") from erreur
    hote = attendre_port(options, hote_initial) if (options.attendre or options.mac) else hote_initial

    client = ClientOnvif(hote, options.port, utilisateur, mot_de_passe)
    camera = client.synchroniser_horloge()
    if camera:
        reglee = "" if camera.year >= 2000 else " (horloge non réglée)"
        print(f"Caméra {hote}:{options.port}, heure {camera:%Y-%m-%d %H:%M:%S} UTC{reglee}")
    chemin = client.chemin_media()
    profils = client.profils(chemin)
    options_par_jeton = {}
    for profil in profils:
        print(f"Profil « {profil.nom} » (jeton {nettoyer(profil.jeton)})")
        print("  " + decrire_encodeur(profil.encodeur))
        if profil.encodeur is not None:
            options_par_jeton[profil.jeton] = client.options(chemin, profil)
            for ligne in decrire_options(options_par_jeton[profil.jeton]):
                print(ligne)

    if options.appliquer_cadence is not None:
        regler(client, chemin, profils, options_par_jeton, options)


def regler(client, chemin, profils, options_par_jeton, options) -> None:
    candidats = [p for p in profils if p.encodeur is not None
                 and (options.profil is None or p.jeton == options.profil)]
    if not candidats:
        raise ErreurUsage("aucun profil avec encodeur vidéo ne correspond")
    profil, souhaitee = candidats[0], options.appliquer_cadence
    permise = options_par_jeton[profil.jeton].cadence
    if permise is None or not permise[0] <= souhaitee <= permise[1]:
        intervalle = "inconnue" if permise is None else f"{permise[0]} à {permise[1]}"
        raise ErreurUsage(f"cadence {souhaitee} i/s hors de la plage permise ({intervalle} i/s)")
    actuelle = cadence_de(profil.encodeur)
    if actuelle == str(souhaitee):
        print(f"Cadence déjà à {souhaitee} i/s : rien à modifier.")
        return
    client.appliquer_cadence(chemin, profil, souhaitee)
    try:
        relue = cadence_de(next(p for p in client.profils(chemin) if p.jeton == profil.jeton).encodeur)
    except (ErreurOnvif, StopIteration):
        relue = "illisible"
    print(f"Cadence du profil « {profil.nom} » : {actuelle} → {souhaitee} i/s (relue : {relue}).")
    print(f"Pour revenir en arrière : --appliquer-cadence {actuelle}")


def configurer_journal(environnement) -> bool:
    """Active les logs partagés (module `mainsage_logs`) seulement si MAINSAGE_LOG_DIR ou MAINSAGE_LOG_URL est défini."""
    if not (environnement.get("MAINSAGE_LOG_DIR") or environnement.get("MAINSAGE_LOG_URL")):
        return False
    racine_depot = str(Path(__file__).resolve().parents[3])
    if racine_depot not in sys.path:
        sys.path.append(racine_depot)
    try:
        from mainsage_logs import configurer
    except ImportError:
        return False
    configurer("outils", env=environnement, console=False)
    return True


def main(arguments=None, environnement=None) -> int:
    environnement = os.environ if environnement is None else environnement
    options = construire_analyseur().parse_args(arguments)
    configurer_journal(environnement)
    journal = logging.getLogger("onvif-camera")
    try:
        executer(options, environnement)
    except ErreurAuthentification as erreur:
        journal.error("identifiants refusés : %s", erreur)
        print(f"Erreur : {erreur}. Vérifiez le compte local de l'application.", file=sys.stderr)
        return 1
    except (ErreurOnvif, ErreurUsage) as erreur:
        journal.error("%s", erreur)
        print(f"Erreur : {erreur}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
