// Import des SDD : on colle la liste, on relit ce qui changerait, puis on applique.
import { envoyer, lire } from '../api.js';
import { $, el, remplir } from '../dom.js';
import { oublier } from '../suivi.js';

const EXEMPLE = 'Module 3\n14 - Émission de sang par la bouche\n17 - Amaigrissement';
const numeros = (texte, liste) => liste.length > 0 && ` ${texte} ${liste.join(', ')}.`;

export function importSdd() {
  const rapport = el('div', { 'aria-live': 'polite' });
  const cible = el('span');
  const zone = el('textarea', { rows: 8, placeholder: EXEMPLE, 'aria-label': 'Liste des SDD', oninput: () => rapport.replaceChildren() });
  const erreur = e => rapport.replaceChildren(el('p', { class: 'message erreur', role: 'alert' }, e.message));
  const chemin = () => `/admin/programmes/${$('select', cible).value}/sdd`;

  async function pendant(bouton, faire) {
    bouton.disabled = true;
    try { await faire(); } catch (e) { erreur(e); } finally { bouton.disabled = false; }
  }
  const verifier = e => pendant(e.currentTarget, async () => {
    const texte = zone.value;
    montrer(await envoyer(`${chemin()}/simulation`, { texte }), texte);
  });

  function montrer(r, texte) {
    remplir(rapport,
      el('ul', { class: 'bilan' }, r.modules.map(m => el('li', {}, el('strong', {}, `${m.nom} : ${m.sdd} SDD.`),
        numeros('Ajoutées :', m.ajouts), numeros('Retirées :', m.retraits)))),
      r.renommees.length > 0 && el('div', { class: 'alerte' },
        el('strong', {}, 'Le libellé change. Les cases cochées restent sur ce numéro\u00a0:'),
        el('ul', {}, r.renommees.map(x => el('li', {}, `${x.numero} ${x.avant}`, el('br'), `→ ${x.apres}`)))),
      r.archivees.length > 0 && el('div', { class: 'alerte' },
        el('strong', {}, 'Dans plus aucun module. Archivées, rien n’est effacé\u00a0:'),
        el('ul', {}, r.archivees.map(x => el('li', {}, `${x.numero} ${x.libelle}`)))),
      r.ignorees.length > 0 && el('div', { class: 'alerte' },
        el('strong', {}, 'Lignes laissées de côté, sans numéro\u00a0:'), el('ul', {}, r.ignorees.map(x => el('li', {}, x)))),
      r.vide ? el('p', { class: 'message' }, 'Ces SDD sont déjà à jour.')
        : el('button', { type: 'button', class: 'principal', onclick: e => pendant(e.currentTarget, async () => {
          const fait = await envoyer(`${chemin()}/import`, { texte, empreinte: r.empreinte });
          oublier();
          zone.value = '';
          rapport.replaceChildren(el('p', { class: 'message', role: 'status' }, `Import terminé : ${fait.sdd} SDD.`));
        }) }, 'Appliquer'));
  }

  const contenu = el('div', { class: 'deplie liste-sdd', hidden: true },
    el('p', { class: 'aide' }, 'Un titre par module, puis une SDD par ligne avec son numéro. Les modules absents de la liste ne changent pas.'),
    cible, zone, el('button', { type: 'button', class: 'second', onclick: verifier }, 'Vérifier'), rapport);
  const commande = el('button', { type: 'button', class: 'second', 'aria-expanded': 'false', async onclick(e) {
    contenu.hidden = !contenu.hidden;
    e.currentTarget.setAttribute('aria-expanded', String(!contenu.hidden));
    if (contenu.hidden) return;
    zone.focus();
    if (cible.firstChild) return;
    try {
      const programmes = await lire('/admin/programmes');
      cible.replaceChildren(el('select', { 'aria-label': 'Programme', hidden: programmes.length < 2, onchange: () => rapport.replaceChildren() },
        programmes.map(p => el('option', { value: p.id }, `${p.faculte}, ${p.nom}`))));
    } catch (x) { erreur(x); }
  } }, 'Importer des SDD');
  return { commande, contenu };
}
