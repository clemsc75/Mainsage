//Recuperation des elements HTML :)
const motReconnu = document.getElementById("mot-reconnu");
const probabilite = document.getElementById("probabilite");
const historique = document.getElementById("liste-traductions");
const boutonTest = document.getElementById("bouton-test");

//Pour tester l'interface, quelque resultat fictifs :

const mots = [                                       //Ptit mots de test OwO
    {mot : "Bonjour", probabilite : 92},
    {mot : "Merci", probabilite : 89},
    {mot : "Au revoir", probabilite : 94},
    {mot : "Oui", probabilite : 96},
    {mot : "Non", probabilite : 91}
]

//Partie traduction et affichage des pourcentages
function afficherTraduction(mot, pourcentage) {
    motReconnu.textContent = mot;
    probabilite.textContent = "Probabilite : " + pourcentage + " %";

    //Ici, on va rajouter un mot dans l'historique 
    const nouvelleTraduction = document.createElement("li");
    nouvelleTraduction.textContent = mot + " (" + pourcentage + " %)";
    historique.prepend(nouvelleTraduction);
}

//Pour tester le bouton de test 
boutonTest.addEventListener("click", function() {
    const indexAleatoire = Math.floor(
        Math.random() * mots.length
    );

    const resultat = mots[indexAleatoire];

    //Pour afficher le resultat
    afficherTraduction(
        resultat.mot,
        resultat.probabilite
    );
});