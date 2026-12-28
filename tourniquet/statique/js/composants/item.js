// La ligne d'un item, ou d'une SDD, dans une liste.
import { $, el, icone } from '../dom.js';
import { cela, college, court, fois, lienLisa, niveau, phraseNotes, R, regle, termine, tours } from '../suivi.js';
import { ton } from './module.js';

const couleurNiveau = (e, n) => (n ? e.style.setProperty('--n', n.couleur) : e.style.removeProperty('--n'));

/** `avecModule` : dit de quel module vient l'item, quand la liste en mêle plusieurs. */
export function ligneItem(i, { valider, evaluer, detail }, avecModule = false) {
  const autres = i.colleges.slice(1);
  const lien = lienLisa(i);
  const numero = i.numero ?? '';
  const nom = `${i.sdd ? 'SDD' : 'item'} ${numero}`;
  const { etapes } = regle(i);
  const ligne = el('article', { class: 'item', 'data-id': i.id },
    el('span', { class: 'num' }, i.numero ?? '?'),
    el('div', { class: 'nom' },
      el('a', lien ? { href: lien, target: '_blank', rel: 'noreferrer', title: 'Ouvrir la fiche LISA' } : {}, i.libelle),
      el('p', {}, avecModule && el('b', {}, `${court(i.module)} `), !i.sdd && college(i),
        autres.length > 0 && el('span', { class: 'aut' }, `, ${autres.slice(0, 2).join(', ')}${autres.length > 2 ? '…' : ''}`),
        el('span', { class: 'nivtxt' })),
      i.sdd && el('p', { class: 'notees' }),
      el('button', { type: 'button', class: 'rq', title: 'Modifier la remarque', onclick: () => detail(i, true) }, el('span'))),
    el('div', { class: 'ets', variables: { '--ne': etapes.length } }, etapes.map(e =>
      el('button', { type: 'button', class: 'et', onclick: () => valider(i, e.cle) }, el('span', {}, e.nom),
        el('span', { class: 'jauge' }, Array.from({ length: e.passages }, () => el('b')))))),
    el('div', { class: 'nw' }, el('select', { class: 'niv', 'aria-label': `Maîtrise, ${nom}`,
      onchange: e => evaluer(i, e.target.value || null) },
    el('option', { value: '' }, 'Maîtrise'), R.niveaux.map(n => el('option', { value: n.cle }, n.nom)))),
    el('span', { class: 'finitxt' }, 'Terminé'),
    el('button', { type: 'button', class: 'plus', 'aria-label': `Dates et remarque, ${nom}`, onclick: () => detail(i) }, icone('note')));
  peindre(i, ligne);
  return ligne;
}

/** Accorde une ligne déjà affichée à l'état de son item. */
export function peindre(i, ligne = $(`.item[data-id="${i.id}"]`)) {
  if (!ligne) return;
  const t = tours(i);
  const n = niveau(i.niveau);
  ligne.classList.toggle('fini', termine(i));
  ligne.querySelectorAll('.et').forEach((b, rang) => {
    const e = regle(i).etapes[rang];
    const { cle, nom, passages } = e;
    const k = fois(i, cle);
    b.classList.toggle('reste', k < passages && (e.a_part ? t >= Math.min((e.apres ?? 0) + k, regle(i).passages) : k <= t));
    b.disabled = k >= passages;
    b.querySelectorAll('b').forEach((s, p) => { s.classList.toggle('ok', p < k); s.classList.toggle('pro', p === k); });
    b.setAttribute('aria-label', `${nom} : ${k} sur ${passages}${k < passages ? `, valider ${cela(e, k + 1)}` : ', terminé'}`);
  });
  $('.niv', ligne).value = i.niveau ?? '';
  couleurNiveau($('.nw', ligne), n);
  const texte = $('.nivtxt', ligne);
  couleurNiveau(texte, n);
  texte.textContent = n?.nom ?? '';
  texte.hidden = !n;
  if (i.sdd) {
    $('.notees', ligne).textContent = phraseNotes(i);
    $('.notees', ligne).hidden = !phraseNotes(i);
  }
  $('.rq span', ligne).textContent = i.remarque;
  $('.rq', ligne).hidden = !i.remarque.trim();
  ligne.classList.toggle('avecrq', Boolean(i.remarque.trim()));
}

/** Un tour bouclé traverse la ligne de sa couleur. */
export function balayer(ligne, tour) {
  ligne.classList.remove('boucle', 'ton1', 'ton2', 'ton3', 'ton4');
  void ligne.offsetWidth; // relance l'animation
  ligne.classList.add('boucle', ton(tour));
  setTimeout(() => ligne.classList.remove('boucle'), 720);
}
