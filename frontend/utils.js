// Fonctions pures du front (testables sans navigateur : voir tests/utils.test.js)

const PORT_API = 8000;

// Adresses de l'API et du WebSocket, d'après l'hôte qui sert la page.
function construireUrls(emplacement) {
    const hote = emplacement.hostname || "localhost";
    const securise = emplacement.protocol === "https:";
    const base = hote + ":" + PORT_API;
    return {
        api: (securise ? "https://" : "http://") + base,
        ws: (securise ? "wss://" : "ws://") + base + "/ws"
    };
}

// Extrait d'un message "translation" le texte, la probabilité et les alternatives,
// sans supposer que "top" existe (cas "signe non reconnu").
function lireTraduction(donnees) {
    const top = donnees && donnees.top;
    const alternatives = [];
    ((donnees && donnees.alternatives) || []).forEach(function(proposition) {
        let mot;
        let probabilite;
        if (Array.isArray(proposition)) {
            mot = proposition[0];
            probabilite = proposition[1];
        } else if (proposition) {
            mot = proposition.label;
            probabilite = proposition.p;
        }
        if (typeof mot === "string" && typeof probabilite === "number") {
            alternatives.push([mot, probabilite]);
        }
    });
    const valide = top && typeof top.label === "string" && donnees.recognized !== false;
    return {
        texte: valide ? top.label : "Signe non reconnu",
        probabilite: top && typeof top.p === "number" ? top.p : null,
        alternatives: alternatives
    };
}

// Délai avant la prochaine tentative de reconnexion (ms) : 1 s, 2 s, 4 s... plafonné à 10 s.
function delaiReconnexion(essai) {
    return Math.min(1000 * Math.pow(2, essai), 10000);
}

if (typeof module !== "undefined") {
    module.exports = { construireUrls, lireTraduction, delaiReconnexion };
}
