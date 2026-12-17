// Tests du front : lancer avec `node --test frontend/tests`
const test = require("node:test");
const assert = require("node:assert");
const { construireUrls, lireTraduction, delaiReconnexion } = require("../utils.js");

test("construireUrls utilise l'hôte de la page, port 8000", () => {
    const u = construireUrls({ hostname: "192.168.1.5", protocol: "http:" });
    assert.strictEqual(u.api, "http://192.168.1.5:8000");
    assert.strictEqual(u.ws, "ws://192.168.1.5:8000/ws");
});

test("construireUrls retombe sur localhost pour un fichier local", () => {
    const u = construireUrls({ hostname: "", protocol: "file:" });
    assert.strictEqual(u.api, "http://localhost:8000");
    assert.strictEqual(u.ws, "ws://localhost:8000/ws");
});

test("construireUrls passe en wss sous https", () => {
    const u = construireUrls({ hostname: "exemple.fr", protocol: "https:" });
    assert.strictEqual(u.ws, "wss://exemple.fr:8000/ws");
    assert.strictEqual(u.api, "https://exemple.fr:8000");
});

test("lireTraduction : signe reconnu", () => {
    const r = lireTraduction({
        recognized: true,
        top: { label: "bonjour", p: 0.71 },
        alternatives: [{ label: "merci", p: 0.18 }, ["au revoir", 0.06]]
    });
    assert.strictEqual(r.texte, "bonjour");
    assert.strictEqual(r.probabilite, 0.71);
    assert.deepStrictEqual(r.alternatives, [["merci", 0.18], ["au revoir", 0.06]]);
});

test("lireTraduction : top absent ne plante pas", () => {
    const r = lireTraduction({ recognized: false, alternatives: [] });
    assert.strictEqual(r.texte, "Signe non reconnu");
    assert.strictEqual(r.probabilite, null);
});

test("lireTraduction : top null et alternatives absentes", () => {
    const r = lireTraduction({ recognized: false, top: null });
    assert.strictEqual(r.texte, "Signe non reconnu");
    assert.deepStrictEqual(r.alternatives, []);
});

test("lireTraduction : top sans label hors cas non reconnu", () => {
    const r = lireTraduction({ recognized: true, top: {} });
    assert.strictEqual(r.texte, "Signe non reconnu");
});

test("lireTraduction : ignore les alternatives invalides", () => {
    const r = lireTraduction({ top: { label: "oui", p: 0.9 }, alternatives: [{ label: 3 }, null, { label: "non", p: 0.05 }] });
    assert.deepStrictEqual(r.alternatives, [["non", 0.05]]);
});

test("delaiReconnexion : exponentiel, plafonné à 10 s", () => {
    assert.strictEqual(delaiReconnexion(0), 1000);
    assert.strictEqual(delaiReconnexion(1), 2000);
    assert.strictEqual(delaiReconnexion(2), 4000);
    assert.strictEqual(delaiReconnexion(10), 10000);
});
