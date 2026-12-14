"""Tests de l'outil ONVIF, face à une fausse caméra sur la boucle locale."""

import base64
import contextlib
import hashlib
import http.server
import importlib.util
import io
import logging
import random
import socket
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

OUTIL = Path(__file__).resolve().parents[2] / "outils" / "onvif-camera.py"

NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
    "wsse": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd",
    "wsu": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd",
}
ENVELOPPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<s:Envelope xmlns:s="%(s)s" xmlns:tds="%(tds)s" xmlns:trt="%(trt)s" xmlns:tt="%(tt)s">'
    "<s:Body>%%s</s:Body></s:Envelope>" % NS
)
UTILISATEUR = "essai"


def charger():
    spec = importlib.util.spec_from_file_location("onvif_camera", OUTIL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def port_libre() -> int:
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        return prise.getsockname()[1]


def configuration(cadence: int, nom: str = "Flux principal") -> str:
    return (
        '<tt:VideoEncoderConfiguration token="enc0">'
        f"<tt:Name>{nom}</tt:Name><tt:UseCount>1</tt:UseCount><tt:Encoding>H264</tt:Encoding>"
        "<tt:Resolution><tt:Width>1920</tt:Width><tt:Height>1080</tt:Height></tt:Resolution>"
        "<tt:Quality>4</tt:Quality>"
        f"<tt:RateControl><tt:FrameRateLimit>{cadence}</tt:FrameRateLimit>"
        "<tt:EncodingInterval>1</tt:EncodingInterval><tt:BitrateLimit>2048</tt:BitrateLimit>"
        "</tt:RateControl><tt:H264><tt:GovLength>30</tt:GovLength>"
        "<tt:H264Profile>High</tt:H264Profile></tt:H264>"
        "<tt:Multicast><tt:Address><tt:Type>IPv4</tt:Type><tt:IPv4Address>0.0.0.0"
        "</tt:IPv4Address></tt:Address><tt:Port>0</tt:Port><tt:TTL>5</tt:TTL>"
        "<tt:AutoStart>false</tt:AutoStart></tt:Multicast>"
        "<tt:SessionTimeout>PT10S</tt:SessionTimeout></tt:VideoEncoderConfiguration>"
    )


class FausseCamera:
    """Serveur ONVIF minimal : horloge, jeton signé, profils, options, réglage."""

    def __init__(self, mot_de_passe, port=0, horloge=None, cadence=15, cadence_max=25,
                 doctype=False, nom_profil="Flux principal"):
        self.mot_de_passe = mot_de_passe
        self.horloge = horloge or datetime(1970, 1, 1, 0, 0, 29, tzinfo=timezone.utc)
        self.cadence = cadence
        self.cadence_max = cadence_max
        self.doctype = doctype
        self.nom_profil = nom_profil
        self.appels = []
        self.reglage = None
        self.persistance = None
        camera = self

        class Gestionnaire(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                longueur = int(self.headers.get("Content-Length", 0))
                camera.traiter(self, self.rfile.read(longueur))

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", port), Gestionnaire)
        self.port = self.serveur.server_address[1]
        self.fil = threading.Thread(target=self.serveur.serve_forever, daemon=True)

    def __enter__(self):
        self.fil.start()
        return self

    def __exit__(self, *_):
        self.serveur.shutdown()
        self.serveur.server_close()
        self.fil.join(timeout=3)

    # ------------------------------------------------------------- protocole

    def repondre(self, gestionnaire, corps, statut=200):
        donnees = corps.encode()
        gestionnaire.send_response(statut)
        gestionnaire.send_header("Content-Type", "application/soap+xml; charset=utf-8")
        gestionnaire.send_header("Content-Length", str(len(donnees)))
        gestionnaire.end_headers()
        gestionnaire.wfile.write(donnees)

    def faute(self, gestionnaire, code, raison):
        corps = (
            "<s:Fault><s:Code><s:Value>s:Sender</s:Value><s:Subcode>"
            f"<s:Value>{code}</s:Value></s:Subcode></s:Code>"
            f'<s:Reason><s:Text xml:lang="en">{raison}</s:Text></s:Reason></s:Fault>'
        )
        self.repondre(gestionnaire, ENVELOPPE % corps, 400)

    def jeton_valide(self, racine) -> bool:
        jeton = racine.find(".//wsse:UsernameToken", NS)
        if jeton is None:
            return False
        try:
            utilisateur = jeton.find("wsse:Username", NS).text
            empreinte = jeton.find("wsse:Password", NS).text
            nonce = base64.b64decode(jeton.find("wsse:Nonce", NS).text)
            cree = jeton.find("wsu:Created", NS).text
            instant = datetime.strptime(cree, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (AttributeError, ValueError):
            return False
        attendu = base64.b64encode(
            hashlib.sha1(nonce + cree.encode() + self.mot_de_passe.encode()).digest()
        ).decode()
        proche = abs((instant - self.horloge).total_seconds()) < 300
        return utilisateur == UTILISATEUR and empreinte == attendu and proche

    def traiter(self, gestionnaire, corps):
        if self.doctype:
            piege = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "secret">]><x>&a;</x>'
            return self.repondre(gestionnaire, piege)
        racine = ET.fromstring(corps)
        operation = next(iter(racine.find("s:Body", NS))).tag.rsplit("}", 1)[-1]
        authentifie = self.jeton_valide(racine)
        self.appels.append((operation, gestionnaire.path, authentifie, gestionnaire.headers["Host"]))

        if operation == "GetSystemDateAndTime":
            h = self.horloge
            return self.repondre(gestionnaire, ENVELOPPE % (
                "<tds:GetSystemDateAndTimeResponse><tds:SystemDateAndTime>"
                "<tt:DateTimeType>NTP</tt:DateTimeType><tt:UTCDateTime>"
                f"<tt:Time><tt:Hour>{h.hour}</tt:Hour><tt:Minute>{h.minute}</tt:Minute>"
                f"<tt:Second>{h.second}</tt:Second></tt:Time>"
                f"<tt:Date><tt:Year>{h.year}</tt:Year><tt:Month>{h.month}</tt:Month>"
                f"<tt:Day>{h.day}</tt:Day></tt:Date></tt:UTCDateTime>"
                "</tds:SystemDateAndTime></tds:GetSystemDateAndTimeResponse>"))
        if not authentifie:
            return self.faute(gestionnaire, "ter:NotAuthorized", "Sender not Authorized")

        if operation == "GetCapabilities":
            # Adresse périmée, comme celle vue sur la vraie caméra.
            return self.repondre(gestionnaire, ENVELOPPE % (
                "<tds:GetCapabilitiesResponse><tds:Capabilities><tt:Media><tt:XAddr>"
                "http://172.20.21.8:8899/onvif/media_service</tt:XAddr></tt:Media>"
                "</tds:Capabilities></tds:GetCapabilitiesResponse>"))
        if gestionnaire.path != "/onvif/media_service":
            return self.faute(gestionnaire, "ter:ActionNotSupported", "Optional Action Not Implemented")
        if operation == "GetProfiles":
            return self.repondre(gestionnaire, ENVELOPPE % (
                "<trt:GetProfilesResponse>"
                '<trt:Profiles token="profil0" fixed="true"><tt:Name>Profil HD</tt:Name>'
                + configuration(self.cadence, self.nom_profil)
                + "</trt:Profiles></trt:GetProfilesResponse>"))
        if operation == "GetVideoEncoderConfigurationOptions":
            return self.repondre(gestionnaire, ENVELOPPE % (
                "<trt:GetVideoEncoderConfigurationOptionsResponse><trt:Options>"
                "<tt:QualityRange><tt:Min>1</tt:Min><tt:Max>6</tt:Max></tt:QualityRange><tt:H264>"
                "<tt:ResolutionsAvailable><tt:Width>1920</tt:Width><tt:Height>1080</tt:Height>"
                "</tt:ResolutionsAvailable><tt:ResolutionsAvailable><tt:Width>1280</tt:Width>"
                "<tt:Height>720</tt:Height></tt:ResolutionsAvailable>"
                "<tt:GovLengthRange><tt:Min>1</tt:Min><tt:Max>150</tt:Max></tt:GovLengthRange>"
                f"<tt:FrameRateRange><tt:Min>1</tt:Min><tt:Max>{self.cadence_max}</tt:Max>"
                "</tt:FrameRateRange><tt:EncodingIntervalRange><tt:Min>1</tt:Min><tt:Max>1"
                "</tt:Max></tt:EncodingIntervalRange></tt:H264>"
                "<tt:Extension><tt:H264><tt:BitrateRange><tt:Min>32</tt:Min><tt:Max>8192</tt:Max>"
                "</tt:BitrateRange></tt:H264></tt:Extension>"
                "</trt:Options></trt:GetVideoEncoderConfigurationOptionsResponse>"))
        if operation == "SetVideoEncoderConfiguration":
            self.reglage = racine.find(".//trt:Configuration", NS)
            self.persistance = racine.findtext(".//trt:ForcePersistence", namespaces=NS)
            nouvelle = self.reglage.findtext(".//tt:FrameRateLimit", namespaces=NS)
            self.cadence = int(nouvelle)
            return self.repondre(gestionnaire, ENVELOPPE % "<trt:SetVideoEncoderConfigurationResponse/>")
        return self.faute(gestionnaire, "ter:ActionNotSupported", "Optional Action Not Implemented")


class TestJournalPartage(unittest.TestCase):
    def test_sans_variable_les_logs_partages_restent_inactifs(self):
        self.assertFalse(charger().configurer_journal({}))

    def test_avec_dossier_une_erreur_est_journalisee(self):
        racine_depot = Path(__file__).resolve().parents[4]
        if not (racine_depot / "mainsage_logs").is_dir():
            self.skipTest("module partagé mainsage_logs pas encore fusionné")
        with tempfile.TemporaryDirectory() as dossier:
            module = charger()
            avant = logging.getLogger().handlers[:]
            try:
                self.assertTrue(module.configurer_journal({"MAINSAGE_LOG_DIR": dossier}))
                logging.getLogger("onvif-camera").error("échec rtsp://u:p@cam/x")
            finally:
                for h in logging.getLogger().handlers[:]:
                    if h not in avant:
                        logging.getLogger().removeHandler(h)
                        h.close()
            texte = (Path(dossier) / "outils.jsonl").read_text(encoding="utf-8")
            self.assertIn('"source": "outils"', texte)
            self.assertNotIn("u:p", texte)


class TestOnvifCamera(unittest.TestCase):
    def setUp(self):
        self.outil = charger()
        self.mdp = "Essai-%d-%d" % (random.randint(10**5, 10**6), random.randint(10**5, 10**6))

    def environnement(self, mot_de_passe=None):
        url = "rtsp://" + UTILISATEUR + ":" + (mot_de_passe or self.mdp) + "@127.0.0.1:554/live/ch0"
        return {"CAMERA_RTSP_URL": url}

    def lancer(self, camera, *options, environnement=None):
        arguments = ["--hote", "127.0.0.1", "--port", str(camera.port), *options]
        return self.executer(arguments, environnement or self.environnement())

    def executer(self, arguments, environnement):
        sortie, erreurs = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreurs):
            try:
                code = self.outil.main(arguments, environnement)
            except SystemExit as fin:
                code = fin.code
        return code, sortie.getvalue(), erreurs.getvalue()

    def operations(self, camera):
        return [appel[0] for appel in camera.appels]

    def assertSansSecret(self, *textes):
        for texte in textes:
            self.assertNotIn(self.mdp, texte)

    # -------------------------------------------------------------- lecture

    def test_lecture_des_profils_et_des_options(self):
        with FausseCamera(self.mdp) as camera:
            code, sortie, erreurs = self.lancer(camera)
        self.assertEqual(0, code, erreurs)
        for attendu in ("Profil HD", "H264", "1920x1080", "15 i/s", "2048 kbit/s",
                        "1 à 25 i/s", "1280x720", "32 à 8192 kbit/s"):
            self.assertIn(attendu, sortie)
        self.assertSansSecret(sortie, erreurs)

    def test_lecture_seule_par_defaut(self):
        with FausseCamera(self.mdp) as camera:
            self.lancer(camera)
        self.assertNotIn("SetVideoEncoderConfiguration", self.operations(camera))
        self.assertIsNone(camera.reglage)

    def test_horloge_de_la_camera_utilisee_pour_le_jeton(self):
        # La caméra est en 1970 à son démarrage : un jeton daté de maintenant serait refusé.
        with FausseCamera(self.mdp, horloge=datetime(1970, 1, 1, 0, 0, 29, tzinfo=timezone.utc)) as camera:
            code, _, erreurs = self.lancer(camera)
        self.assertEqual(0, code, erreurs)
        self.assertTrue(all(appel[2] for appel in camera.appels if appel[0] != "GetSystemDateAndTime"))

    def test_adresse_perimee_remplacee_par_celle_de_la_camera(self):
        with FausseCamera(self.mdp) as camera:
            code, _, erreurs = self.lancer(camera)
        self.assertEqual(0, code, erreurs)
        profils = [appel for appel in camera.appels if appel[0] == "GetProfiles"]
        self.assertEqual("/onvif/media_service", profils[0][1])
        self.assertEqual("127.0.0.1:%d" % camera.port, profils[0][3])

    def test_mauvais_mot_de_passe(self):
        with FausseCamera(self.mdp) as camera:
            code, sortie, erreurs = self.lancer(camera, environnement=self.environnement("autre-" + self.mdp))
        self.assertEqual(1, code)
        self.assertIn("identifiants refusés", erreurs)
        self.assertSansSecret(sortie, erreurs)
        self.assertEqual(1, self.operations(camera).count("GetCapabilities"), "pas d'insistance")

    def test_nom_de_profil_nettoye(self):
        with FausseCamera(self.mdp, nom_profil="Flux\u202e\u200bx") as camera:
            code, sortie, erreurs = self.lancer(camera)
        self.assertEqual(0, code, erreurs)
        self.assertIn("Fluxx", sortie)
        self.assertNotIn("\u202e", sortie)
        self.assertNotIn("\u200b", sortie)

    def test_doctype_refuse(self):
        with FausseCamera(self.mdp, doctype=True) as camera:
            code, sortie, erreurs = self.lancer(camera)
        self.assertEqual(2, code)
        self.assertIn("contenu interdit", erreurs)
        self.assertNotIn("secret", sortie + erreurs)

    # ------------------------------------------------------------- réglage

    def test_application_de_la_cadence(self):
        with FausseCamera(self.mdp) as camera:
            code, sortie, erreurs = self.lancer(camera, "--appliquer-cadence", "20")
        self.assertEqual(0, code, erreurs)
        self.assertIn("15 → 20 i/s", sortie)
        reglage = camera.reglage
        self.assertEqual("20", reglage.findtext(".//tt:FrameRateLimit", namespaces=NS))
        # Tout le reste de la configuration est conservé.
        self.assertEqual("enc0", reglage.get("token"))
        self.assertEqual("1920", reglage.findtext(".//tt:Width", namespaces=NS))
        self.assertEqual("2048", reglage.findtext(".//tt:BitrateLimit", namespaces=NS))
        self.assertEqual("30", reglage.findtext(".//tt:GovLength", namespaces=NS))
        self.assertEqual("High", reglage.findtext(".//tt:H264Profile", namespaces=NS))
        self.assertEqual("5", reglage.findtext(".//tt:TTL", namespaces=NS))
        self.assertEqual("true", camera.persistance)
        self.assertSansSecret(sortie, erreurs)

    def test_cadence_relue_apres_le_reglage(self):
        with FausseCamera(self.mdp) as camera:
            self.lancer(camera, "--appliquer-cadence", "20")
        operations = self.operations(camera)
        dernier_reglage = max(i for i, o in enumerate(operations) if o == "SetVideoEncoderConfiguration")
        self.assertIn("GetProfiles", operations[dernier_reglage + 1:])

    def test_cadence_hors_plage_refusee_avant_toute_modification(self):
        with FausseCamera(self.mdp, cadence_max=25) as camera:
            code, _, erreurs = self.lancer(camera, "--appliquer-cadence", "30")
        self.assertEqual(2, code)
        self.assertIn("1 à 25", erreurs)
        self.assertNotIn("SetVideoEncoderConfiguration", self.operations(camera))

    def test_cadence_identique_sans_modification(self):
        with FausseCamera(self.mdp) as camera:
            code, sortie, _ = self.lancer(camera, "--appliquer-cadence", "15")
        self.assertEqual(0, code)
        self.assertIn("déjà", sortie)
        self.assertNotIn("SetVideoEncoderConfiguration", self.operations(camera))

    # -------------------------------------------------------------- attente

    def test_attente_de_l_ouverture_du_port(self):
        port = port_libre()
        cameras = []

        def ouvrir():
            camera = FausseCamera(self.mdp, port=port)
            camera.fil.start()
            cameras.append(camera)

        minuteur = threading.Timer(0.6, ouvrir)
        minuteur.start()
        try:
            debut = time.monotonic()
            code, sortie, erreurs = self.executer(
                ["--hote", "127.0.0.1", "--port", str(port), "--attendre", "5"], self.environnement())
            duree = time.monotonic() - debut
        finally:
            minuteur.join()
            for camera in cameras:
                camera.serveur.shutdown()
                camera.serveur.server_close()
        self.assertEqual(0, code, erreurs)
        self.assertGreaterEqual(duree, 0.5)
        self.assertLess(duree, 4)
        self.assertIn("Port", sortie)

    def test_port_jamais_ouvert(self):
        port = port_libre()
        code, _, erreurs = self.executer(
            ["--hote", "127.0.0.1", "--port", str(port), "--attendre", "1"], self.environnement())
        self.assertEqual(2, code)
        self.assertIn("ne s'est pas ouvert", erreurs)

    def test_sans_attente_un_port_ferme_echoue_vite(self):
        port = port_libre()
        debut = time.monotonic()
        code, _, _ = self.executer(["--hote", "127.0.0.1", "--port", str(port)], self.environnement())
        self.assertEqual(2, code)
        self.assertLess(time.monotonic() - debut, 3)

    # ------------------------------------------------------------ arguments

    def test_arguments_invalides(self):
        for arguments in (
            ["--hote", "pas-une-adresse"],
            ["--hote", "127.0.0.1", "--port", "0"],
            ["--hote", "127.0.0.1", "--port", "70000"],
            ["--hote", "127.0.0.1", "--attendre", "-1"],
            ["--hote", "127.0.0.1", "--attendre", "nan"],
            ["--hote", "127.0.0.1", "--appliquer-cadence", "0"],
            ["--hote", "127.0.0.1", "--appliquer-cadence", "vite"],
            ["--hote", "127.0.0.1", "--mac", "pas-une-mac"],
            ["--hote", "127.0.0.1", "--mac", "aa:bb:cc:dd:ee:ff"],
        ):
            with self.subTest(arguments=arguments):
                code, _, _ = self.executer(arguments, self.environnement())
                self.assertEqual(2, code)

    def test_identifiants_absents_de_l_environnement(self):
        for environnement in ({}, {"CAMERA_RTSP_URL": "rtsp://127.0.0.1:554/live/ch0"},
                              {"CAMERA_RTSP_URL": "n'importe quoi"}):
            with self.subTest(environnement=environnement):
                code, _, erreurs = self.executer(["--hote", "127.0.0.1"], environnement)
                self.assertEqual(2, code)
                self.assertIn("CAMERA_RTSP_URL", erreurs)

    def test_hote_pris_dans_l_adresse_de_la_camera(self):
        environnement = self.environnement()
        with FausseCamera(self.mdp) as camera:
            code, _, erreurs = self.executer(["--port", str(camera.port)], environnement)
        self.assertEqual(0, code, erreurs)

    def test_mot_de_passe_encode_dans_l_adresse(self):
        mot_de_passe = "a b/c@d:é"
        environnement = {"CAMERA_RTSP_URL": "rtsp://" + UTILISATEUR + ":a%20b%2Fc%40d%3A%C3%A9@127.0.0.1:554/live/ch0"}
        with FausseCamera(mot_de_passe) as camera:
            code, _, erreurs = self.executer(["--port", str(camera.port)], environnement)
        self.assertEqual(0, code, erreurs)

    # ----------------------------------------------------------------- bas niveau

    def test_empreinte_du_jeton(self):
        nonce = bytes(range(16))
        entete = self.outil.entete_securite(UTILISATEUR, self.mdp, "2026-12-03T08:00:00Z", nonce)
        racine = ET.fromstring('<s:Envelope xmlns:s="%s">%s</s:Envelope>' % (NS["s"], entete))
        empreinte = racine.find(".//wsse:Password", NS).text
        attendu = base64.b64encode(hashlib.sha1(nonce + b"2026-12-03T08:00:00Z" + self.mdp.encode()).digest()).decode()
        self.assertEqual(attendu, empreinte)
        self.assertEqual(base64.b64encode(nonce).decode(), racine.find(".//wsse:Nonce", NS).text)
        self.assertNotIn(self.mdp, entete)

    def test_nom_d_utilisateur_echappe_dans_le_jeton(self):
        entete = self.outil.entete_securite("a<b&c", self.mdp, "2026-12-03T08:00:00Z", b"0" * 16)
        racine = ET.fromstring('<s:Envelope xmlns:s="%s">%s</s:Envelope>' % (NS["s"], entete))
        self.assertEqual("a<b&c", racine.find(".//wsse:Username", NS).text)

    def test_camera_retrouvee_par_son_adresse_materielle_de_bout_en_bout(self):
        arp = ("IP address       HW type     Flags       HW address            Mask     Device\n"
               "10.42.0.59       0x1         0x2         f0:c8:14:87:33:65     *        wlp2s0\n"
               "127.0.0.1        0x1         0x2         f0:c8:14:87:33:65     *        wlp2s0\n")
        with tempfile.TemporaryDirectory() as dossier, FausseCamera(self.mdp) as camera:
            fichier = Path(dossier) / "arp"
            fichier.write_text(arp)
            self.outil.TABLE_VOISINS = fichier
            code, sortie, erreurs = self.executer(
                ["--mac", "F0:C8:14:87:33:65", "--port", str(camera.port)], self.environnement())
        self.assertEqual(0, code, erreurs)
        self.assertIn("127.0.0.1", sortie)

    def test_adresse_materielle_introuvable(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "arp"
            fichier.write_text("IP address HW type Flags HW address Mask Device\n")
            self.outil.TABLE_VOISINS = fichier
            code, _, erreurs = self.executer(["--mac", "f0:c8:14:87:33:65"], self.environnement())
        self.assertEqual(2, code)
        self.assertIn("ne s'est pas ouvert", erreurs)

    def test_candidats_les_plus_recents_d_abord(self):
        arp = ("IP address       HW type     Flags       HW address            Mask     Device\n"
               "10.42.0.59       0x1         0x2         f0:c8:14:87:33:65     *        wlp2s0\n"
               "10.42.0.60       0x1         0x2         f0:c8:14:87:33:65     *        wlp2s0\n")
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "arp"
            fichier.write_text(arp)
            self.assertEqual(["10.42.0.60", "10.42.0.59"],
                             self.outil.hotes_par_mac("f0:c8:14:87:33:65", fichier))

    def test_profil_inconnu(self):
        with FausseCamera(self.mdp) as camera:
            code, _, erreurs = self.lancer(camera, "--appliquer-cadence", "20", "--profil", "autre")
        self.assertEqual(2, code)
        self.assertIn("aucun profil", erreurs)
        self.assertNotIn("SetVideoEncoderConfiguration", self.operations(camera))

    def test_recherche_de_la_camera_par_son_adresse_materielle(self):
        arp = (
            "IP address       HW type     Flags       HW address            Mask     Device\n"
            "10.42.0.59       0x1         0x0         00:00:00:00:00:00     *        wlp2s0\n"
            "10.42.0.60       0x1         0x2         f0:c8:14:87:33:65     *        wlp2s0\n"
            "192.168.50.1     0x1         0x2         aa:bb:cc:dd:ee:ff     *        enp1s0\n"
        )
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "arp"
            fichier.write_text(arp)
            self.assertEqual("10.42.0.60", self.outil.trouver_hote_par_mac("F0:C8:14:87:33:65", fichier))
            self.assertIsNone(self.outil.trouver_hote_par_mac("00:11:22:33:44:55", fichier))
            self.assertIsNone(self.outil.trouver_hote_par_mac("00:00:00:00:00:00", fichier))
            self.assertIsNone(self.outil.trouver_hote_par_mac("f0:c8:14:87:33:65", Path(dossier) / "absent"))


if __name__ == "__main__":
    unittest.main()
