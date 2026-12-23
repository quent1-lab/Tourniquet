import { noterAnnale, retirerAnnale } from '../actions.js';
import { $, el, icone, large, remplir, svg } from '../dom.js';
import { cleSession, nombre, R, sessionsFaites, sessionsPrevues } from '../suivi.js';
import { barre } from './barre.js';

const LARGEUR = 150;

/** Évolution des notes d'une session, dans l'ordre de saisie. Au-delà de cinq, la première et la dernière sont écrites. */
function courbe(liste) {
  const v = liste.map(x => x.note);
  const milieu = (Math.min(...v) + Math.max(...v)) / 2;
  const etendue = Math.max(Math.max(...v) - Math.min(...v), 3);
  const n = v.length;
  const points = v.map((y, i) => [n === 1 ? LARGEUR / 2 : 20 + i * (LARGEUR - 40) / (n - 1), 38 - ((y - milieu) / etendue) * 24]
    .map(z => Math.round(z * 10) / 10));
  return svg('svg', { class: 'courbe', viewBox: `0 0 ${LARGEUR} 60`, preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' },
    svg('polyline', { points: points.map(p => p.join()).join(' ') }),
    points.flatMap(([x, y], i) => [
      svg('circle', { cx: x, cy: y, r: 4 }),
      (n <= 5 || !i || i === n - 1) && svg('text', { x, y: y - 9 }, nombre(v[i])),
    ]));
}

/** Annales d'un module : une case par session, qui s'ouvre pour ajouter ou retirer des notes. */
export function annales(m) {
  let ouverte = null; // { annee, session }
  const zone = el('div', { id: 'ans', class: 'defile' });
  const compte = el('span');
  const estOuverte = (annee, session) => ouverte?.annee === annee && ouverte.session === session;

  function ouvrir(annee, session, saisir) {
    ouverte = estOuverte(annee, session) && !saisir ? null : { annee, session };
    dessiner(saisir);
  }

  function session(annee, s) {
    const liste = m.annales[cleSession(annee, s)] ?? [];
    const ouv = estOuverte(annee, s);
    const etat = liste.length ? `notes ${liste.map(x => nombre(x.note)).join(', puis ')}` : 'aucune note';
    return el('div', { class: `se${liste.length ? ' a' : ''}${ouv ? ' ouv' : ''}` },
      el('button', { type: 'button', class: 'voir', 'aria-expanded': String(ouv), 'aria-label': `${annee}, session ${s} : ${etat}`,
        onclick: () => ouvrir(annee, s, false) }, el('span', {}, `Session ${s}`), liste.length > 0 && courbe(liste)),
      el('button', { type: 'button', class: 'aj', 'aria-label': `Ajouter une note, ${annee}, session ${s}`,
        onclick: () => ouvrir(annee, s, true) }, icone('plus')));
  }

  function editeur() {
    const { annee, session: s } = ouverte;
    const liste = m.annales[cleSession(annee, s)] ?? [];
    const saisie = el('input', { inputmode: 'decimal', autocomplete: 'off', placeholder: `Note sur ${R.bareme}`,
      'aria-label': `Note sur ${R.bareme}, ${annee}, session ${s}` });
    return el('div', { class: 'edit' },
      liste.map(x => el('span', { class: 'un' }, nombre(x.note),
        el('button', { type: 'button', 'aria-label': `Retirer la note ${nombre(x.note)}`, onclick() {
          const remettre = retirerAnnale(liste, x);
          dessiner();
          barre(`Note ${nombre(x.note)} retirée`, () => { remettre(); dessiner(); });
        } }, icone('croix')))),
      el('form', { onsubmit(e) {
        e.preventDefault();
        const note = /^\d+([.,]\d+)?$/.test(saisie.value.trim()) ? parseFloat(saisie.value.replace(',', '.')) : NaN;
        if (!(note >= 0 && note <= R.bareme)) {
          saisie.value = '';
          saisie.placeholder = `Entre 0 et ${R.bareme}`;
          return;
        }
        noterAnnale(m, annee, s, Math.round(note * 100) / 100);
        dessiner(true);
      } }, saisie, el('button', { class: 'val' }, 'Ajouter')));
  }

  function dessiner(saisir = false) {
    const haut = zone.scrollTop;
    compte.textContent = `${sessionsFaites(m)} sur ${sessionsPrevues()}`;
    remplir(zone, R.annees.map(a => el('div', { class: 'an' }, el('p', {}, a),
      el('div', { class: 'sess' }, Array.from({ length: R.sessions }, (_, i) => session(a, i + 1))),
      ouverte?.annee === a && editeur())));
    zone.scrollTop = haut;
    if (saisir) $('.edit input', zone)?.focus({ preventScroll: true });
    $('.edit', zone)?.scrollIntoView({ block: 'nearest' });
  }

  dessiner();
  // Toujours ouvert sur PC, replié sur téléphone.
  return large()
    ? el('section', { class: 'annales' }, el('div', { class: 'tete' }, 'Annales ', compte), zone)
    : el('details', { class: 'annales' }, el('summary', { class: 'tete' }, 'Annales ', compte), zone);
}
