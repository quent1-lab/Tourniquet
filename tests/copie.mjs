// La copie gardée sur l'appareil n'est rendue qu'à la personne à qui elle appartient.
import assert from 'node:assert/strict';

const garde = new Map();
globalThis.localStorage = {
  getItem: c => garde.get(c) ?? null, setItem: (c, v) => garde.set(c, v), removeItem: c => garde.delete(c),
};
const { garderCopie, lireCopie, proprietaire } = await import(`${process.argv[2]}/copie.js`);
const etat = email => ({ compte: email && { email } });

garderCopie(etat('alice@exemple.fr'), ['notes']);
assert.deepEqual(lireCopie().donnees, ['notes']);
assert.deepEqual(lireCopie('alice@exemple.fr').donnees, ['notes']);
assert.equal(lireCopie('bob@exemple.fr'), null);

// Personne n'est connecté : rien ne s'écrit.
garde.clear();
garderCopie(etat(null), ['notes']);
garderCopie(null, ['notes']);
assert.equal(garde.size, 0);

// Une copie sans compte, laissée par une version d'avant, ne bloque pas l'ouverture.
garde.set('copie', JSON.stringify({ format: 2, le: 0, etat: { compte: null }, donnees: ['notes'] }));
assert.equal(lireCopie(), null);

// Une autre version du site garde un autre format : la copie est illisible ici, mais on sait encore à qui elle est.
garde.set('copie', JSON.stringify({ format: 99, etat: etat('alice@exemple.fr') }));
assert.equal(lireCopie('alice@exemple.fr'), null);
assert.equal(proprietaire(), 'alice@exemple.fr');
garde.set('copie', 'abîmée');
assert.equal(proprietaire(), null);
garde.clear();
assert.equal(proprietaire(), null);
