import { envoyer, lire } from '../api.js';
import { el, remplir } from '../dom.js';
import { oublier } from '../suivi.js';

const nommer = i => `${i.numero ?? '–'} ${i.libelle}`;
const compte = (n, un, plusieurs) => n > 0 && el('li', {}, `${n} ${n > 1 ? plusieurs : un}`);

/** Import d'un programme : on choisit un fichier, on relit ce qui changerait, puis on applique. */
export async function carteImport() {
  const programmes = await lire('/admin/programmes');
  const rapport = el('div', { 'aria-live': 'polite' });
  const cible = el('select', { 'aria-label': 'Programme', onchange: () => rapport.replaceChildren() },
    programmes.map(p => el('option', { value: p.id }, `${p.faculte}, ${p.nom}`)));
  let rattachements = {};
  let ecraser = false;
  let fichier = null;

  const erreur = e => rapport.replaceChildren(el('p', { class: 'message erreur', role: 'alert' }, e.message));
  const chemin = () => `/admin/programmes/${cible.value}`;

  async function simuler() {
    try {
      montrer(await envoyer(`${chemin()}/simulation`, { fichier, rattachements, ecraser }));
    } catch (e) { erreur(e); }
  }

  async function appliquer(bouton, empreinte) {
    bouton.disabled = true;
    try {
      const r = await envoyer(`${chemin()}/import`, { fichier, rattachements, ecraser, empreinte });
      oublier();
      rapport.replaceChildren(el('p', { class: 'message', role: 'status' }, `Import terminé : ${r.items} items.`));
    } catch (e) { erreur(e); }
  }

  function montrer(r) {
    const pris = Object.entries(rattachements);
    remplir(rapport,
      el('ul', { class: 'bilan' },
        el('li', {}, el('strong', {}, `${r.items} items dans le fichier`), el('br'),
          Object.entries(r.par_semestre).map(([nom, n]) => `${nom} : ${n}`).join(', ')),
        compte(r.ajouts.length, 'ajout', 'ajouts'),
        compte(r.changements.length, 'changement', 'changements'),
        compte(r.archivages.length, 'retrait (archivé, rien n’est effacé)', 'retraits (archivés, rien n’est effacé)'),
        compte(r.retours.length, 'retour', 'retours'),
        pris.map(([n, a]) => el('li', {}, `${n} reprend l’avancement de ${a} `,
          el('button', { class: 'second', onclick() { delete rattachements[n]; simuler(); } }, 'Annuler')))),
      r.identites.length > 0 && el('div', { class: 'alerte' },
        el('strong', {}, 'Le numéro ou l’intitulé change. Les cases cochées suivent\u00a0:'),
        el('ul', {}, r.identites.map(i => el('li', {}, nommer(i.avant), el('br'), `→ ${nommer(i.apres)}`)))),
      r.ressemblances.length > 0 && el('div', { class: 'alerte' },
        el('strong', {}, 'Ces items semblent être les mêmes sous un autre code. Garder leur avancement\u00a0?'),
        el('ul', {}, r.ressemblances.map(x => el('li', {}, nommer(x.nouveau), el('br'),
          x.anciens.map(a => el('button', { class: 'second', onclick() { rattachements[x.nouveau.code] = a.code; simuler(); } },
            `Reprendre ${a.code}`)))))),
      (r.corrections.length > 0 || ecraser) && el('div', { class: 'alerte' },
        el('strong', {}, 'Corrigé ici, et différent dans le fichier\u00a0:'),
        el('ul', {}, r.corrections.flatMap(x => Object.entries(x.champs).map(([c, v]) =>
          el('li', {}, `${x.code}, ${c} : « ${v.ici} » ici, « ${v.fichier} » dans le fichier`)))),
        el('label', {}, el('input', { type: 'checkbox', checked: ecraser, onchange(e) { ecraser = e.target.checked; simuler(); } }),
          'Prendre les valeurs du fichier')),
      r.vide
        ? el('p', { class: 'message' }, 'Le programme est déjà à jour.')
        : el('button', { class: 'principal', onclick(e) { appliquer(e.currentTarget, r.empreinte); } }, 'Appliquer'));
  }

  const choisir = el('input', { type: 'file', accept: '.json,application/json', hidden: true, async onchange(e) {
    const f = e.target.files[0];
    if (!f) return;
    rattachements = {};
    ecraser = false;
    try {
      fichier = JSON.parse(await f.text());
    } catch { return erreur(new Error('Ce fichier n’est pas un JSON lisible.')); } finally { e.target.value = ''; }
    await simuler();
  } });
  return el('section', { class: 'carte' }, el('h2', {}, 'Importer un programme'),
    el('p', { class: 'doux' }, 'Rien ne change avant que tu aies relu le résultat.'),
    el('div', { class: 'rangee' }, programmes.length > 1 && cible,
      el('button', { class: 'second', onclick: () => choisir.click() }, 'Choisir un fichier'), choisir),
    rapport);
}
