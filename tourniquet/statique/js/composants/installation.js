// Installer le site comme une application. Certains navigateurs donnent un bouton ; ailleurs, on dit où appuyer.
import { el } from '../dom.js';

let invite = null; // la proposition du navigateur, qui ne sert qu'une fois
addEventListener('beforeinstallprompt', e => {
  e.preventDefault();
  invite = e;
  dispatchEvent(new Event('installable'));
});

const installee = () => matchMedia('(display-mode:standalone)').matches || navigator.standalone === true;

/** Rien une fois dans l'application installée. */
export function carteInstallation() {
  if (installee()) return null;
  const bouton = el('button', { type: 'button', class: 'second', hidden: !invite, async onclick() {
    const demande = invite;
    invite = null;
    bouton.hidden = true;
    await demande.prompt();
  } }, 'Installer');
  addEventListener('installable', () => { bouton.hidden = false; }, { once: true });
  return el('section', { class: 'carte installation' }, el('h2', {}, 'Sur ton téléphone'),
    el('p', { class: 'aide' }, 'Tourniquet s’ouvre comme une application, avec son icône. Sans connexion, tu peux consulter mais pas cocher.'),
    el('dl', {}, el('dt', {}, 'iPhone'), el('dd', {}, 'Partager, puis «\u00a0Sur l’écran d’accueil\u00a0».'),
      el('dt', {}, 'Android'), el('dd', {}, 'Menu du navigateur, puis «\u00a0Installer\u00a0» ou «\u00a0Ajouter à l’écran d’accueil\u00a0».')),
    bouton);
}
