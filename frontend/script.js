//Recuperation des elements HTML :)
//const motReconnu = document.getElementById("mot-reconnu");
//const probabilite = document.getElementById("probabilite");
//const historique = document.getElementById("liste-traductions");
//const boutonTest = document.getElementById("bouton-test");

//Pour tester l'interface, quelque resultat fictifs :

//const mots = [                                       //Ptit mots de test OwO
    //{mot : "Bonjour", probabilite : 92},
    //{mot : "Merci", probabilite : 89},
    //{mot : "Au revoir", probabilite : 94},
    //{mot : "Oui", probabilite : 96},
    //{mot : "Non", probabilite : 91}
//]

//Partie traduction et affichage des pourcentages
//function afficherTraduction(mot, pourcentage) {
    //motReconnu.textContent = mot;
    //probabilite.textContent = "Probabilite : " + pourcentage + " %";

    //Ici, on va rajouter un mot dans l'historique 
    //const nouvelleTraduction = document.createElement("li");
    //nouvelleTraduction.textContent = mot + " (" + pourcentage + " %)";
    //historique.prepend(nouvelleTraduction);
//}

//Pour tester le bouton de test 
//boutonTest.addEventListener("click", function() {
    //const indexAleatoire = Math.floor(
        //Math.random() * mots.length
    //);

    //const resultat = mots[indexAleatoire];

    //Pour afficher le resultat
    //afficherTraduction(
        //resultat.mot,
        //resultat.probabilite
    //);
//});

//Adresses de l'API et du WebSocket (hôte qui sert la page, voir utils.js)
const URLS = construireUrls(window.location);

//Connexion à L'API

function recupererEtatServeur() {
    return fetch(URLS.api + "/api/status")

    .then(function(reponse) {
        return reponse.json();
    })

    .then(function(donnees) {
        console.log("Etat du serveur :", donnees);

        document.getElementById("etat-camera").textContent = donnees.camera_connected ? "Connectée" : "Déconnectée";
        document.getElementById("etat-moteur").textContent = donnees.engine_active ? "Actif" : "Inactif";
        document.getElementById("latence").textContent = donnees.latency_ms + " ms";
        document.getElementById("fps").textContent = donnees.fps_after_selection;
        return donnees;
    })
    
    .catch(function(erreur) {
        console.log("Erreur de connexion:", erreur);
        return null;
    });
}
const promesseEtat = recupererEtatServeur();

//Connexion Websocket (avec reconnexion automatique)

let essaiReconnexion = 0;

function traiterTraduction(donnees) {
    const traduction = lireTraduction(donnees);

    document.getElementById("mot-reconnu").textContent = traduction.texte;
    document.getElementById("probabilite").textContent = traduction.probabilite === null
        ? "Probabilité : -- %"
        : "Probabilité : " + (traduction.probabilite * 100).toFixed(0) + " %";

    const listeAlternatives = document.getElementById("liste-alternatives");
    listeAlternatives.innerHTML = "";
    traduction.alternatives.forEach(function(proposition) {
        const element = document.createElement("li");
        element.textContent = proposition[0] + " (" + (proposition[1] * 100).toFixed(0) + " %)";
        listeAlternatives.appendChild(element);
    });

    const historique = document.getElementById("liste-traductions");
    if (historique.children.length === 1 && historique.children[0].textContent.includes("Aucune traduction")) {
        historique.innerHTML = "";
    }
    const nouvelElement = document.createElement("li");
    nouvelElement.textContent = traduction.texte + (traduction.probabilite === null
        ? ""
        : " (" + (traduction.probabilite * 100).toFixed(0) + " %)");
    historique.appendChild(nouvelElement);
    while (historique.children.length > 10) {
        historique.removeChild(historique.firstElementChild);
    }
}

function ouvrirWebSocket() {
    const socket = new WebSocket(URLS.ws);

    socket.onopen = function() {
        console.log("WebSocket connecté !");
        essaiReconnexion = 0;
    };

    socket.onmessage = function(event) {
        const message = JSON.parse(event.data);
        console.log("Message reçu :", message);
        const donnees = message.data;

        if (message.type === "translation") {
            traiterTraduction(donnees);
        }

        if (message.type === "correction") {
            document.getElementById("mot-reconnu").textContent = donnees.sentence;
            document.getElementById("probabilite").textContent = "Traduction corrigée";
        }

        if (message.type === "sentence_final") {
            document.getElementById("mot-reconnu").textContent = donnees.sentence;
            document.getElementById("probabilite").textContent = "Phrase finale";
            console.log("Phrase finale :", donnees.sentence);
        }
    };

    socket.onerror = function(erreur) {
        console.log("Erreur WebSocket :", erreur);
    };

    socket.onclose = function() {
        const delai = delaiReconnexion(essaiReconnexion);
        essaiReconnexion += 1;
        console.log("WebSocket déconnecté, nouvelle tentative dans " + delai + " ms.");
        setTimeout(ouvrirWebSocket, delai);
    };
}
ouvrirWebSocket();

//Connexion au flux video WebRTC

const video = document.getElementById("video");
const videoMessage = document.getElementById("video-message");
//Adresse de repli si /api/status ne donne pas whep_url (flux "cam" de la pile Docker)
const URL_WHEP_DEFAUT = "http://localhost:8889/cam/whep";
let connexionVideo = null;
async function connecterFluxVideo(urlWhep) {
    try {
        videoMessage.textContent = "Connexion à la caméra...";
        connexionVideo = new RTCPeerConnection();
        connexionVideo.addTransceiver("video", {
            direction: "recvonly"
        });
        connexionVideo.ontrack = function(event) {
            video.srcObject = event.streams[0];
            videoMessage.textContent = "Flux vidéo connecté !";
            video.play().catch(function(erreur) {
                console.error("Erreur de lecture vidéo :", erreur);
            });
        };

        const offre = await connexionVideo.createOffer();
        await connexionVideo.setLocalDescription(offre);

        await new Promise(function(resolve) {
            if (connexionVideo.iceGatheringState === "complete") {
                resolve();
            }
            else {
                connexionVideo.onicegatheringstatechange = function() {
                    if (connexionVideo.iceGatheringState === "complete") {
                        resolve();
                    }
                };
            }
        });

        const reponse = await fetch(urlWhep || URL_WHEP_DEFAUT, {
            method: "POST",
            headers: {
                "Content-Type": "application/sdp"
            },
            body: connexionVideo.localDescription.sdp
        });

        if (!reponse.ok) {
            throw new Error("Erreur MediaMTX : " + reponse.status);
        }
        
        const sdpReponse = await reponse.text();
        await connexionVideo.setRemoteDescription({
            type: "answer",
            sdp: sdpReponse
        });
        console.log("Connexion WebRTC établie !");
    }
    catch (erreur) {
        console.error("Erreur du flux vidéo :", erreur);
        videoMessage.textContent = "Impossible de recevoir le flux vidéo.";
    }
}

//Enfin, le lancement de la connexion ! =D
promesseEtat.then(function(donnees) {
    connecterFluxVideo(donnees && donnees.whep_url);
});