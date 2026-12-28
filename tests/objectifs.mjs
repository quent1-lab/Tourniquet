// Règles du planning, sans navigateur ni serveur. Lancé par test_objectifs.py : node objectifs.mjs <dossier js>
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const JOUR = '2026-01-07'; // un mercredi
const Vraie = Date;
globalThis.Date = class extends Vraie { constructor(...a) { super(...(a.length ? a : [`${JOUR}T10:00:00`])); } };

const ETAPES = [{ cle: 'fiche', nom: 'Fiche' }, { cle: 'qcm', nom: 'QCM' }, { cle: 'dp', nom: 'DP', a_part: true, apres: 3 }];
const ECOS = { passages: 4, etapes: [{ cle: 'ecos_fiche', nom: 'Fiche', passages: 4 }, { cle: 'ecos_ent', nom: 'Entraînement', passages: 2, a_part: true }] };
const REGLAGES = { niveaux: [{ cle: 'a_revoir', nom: 'À revoir' }, { cle: 'acquis', nom: 'Acquis' }], annees: [], sessions: 2, semestre: null };
const RYTHMES = [['aucun', 0], ['moitie', 15], ['normal', 30], ['renforce', 45]].map(([cle, items]) => ({ cle, nom: cle, items }));
const dossier = pathToFileURL(`${process.argv[2]}/`).href;
const suivi = await import(`${dossier}suivi.js`);
const o = await import(`${dossier}objectifs.js`);

/** Deux semestres : A (n items) et B (10) au premier, C (10) au second. Les étapes : { item: [fiche, qcm] }. */
async function monde({ ecos = { sdd: [], annees: [] }, prevus = [4, 4], n = 40, etapes = {}, niveaux = {}, partiels = [], periodes = [], rythmes = RYTHMES, seances = [], semestre = null, dernier = null }) {
  const module = (id, k) => ({ id, nom: id, numero: 1, teinte: 0, ton: 'base',
    items: Array.from({ length: k }, (_, i) => ({ id: `${id}${i + 1}`, numero: i, libelle: 'x', colleges: [] })) });
  const reponses = {
    '/api/v1/programme': { reglages: { ...REGLAGES, semestre, passages: Math.max(...prevus.slice(0, 2)), ecos: ECOS, etapes: prevus.map((passages, i) => ({ ...ETAPES[i], passages })) },
      ecos, semestres: [{ id: 's1', nom: 'S1', modules: [module('A', n), module('B', 10)] }, { id: 's2', nom: 'S2', modules: [module('C', 10)] }] },
    '/api/v1/suivi': { etapes: Object.fromEntries(Object.entries(etapes).map(([i, faits]) => [i, Array.isArray(faits) ? Object.fromEntries(faits.map((f, k) => [ETAPES[k].cle, f])) : faits])),
      niveaux, notes_etapes: [], remarques: {}, annales: [], notes: [], dernier },
    '/api/v1/planning': { partiels: partiels.map((p, id) => ({ id, nom: 'P', ...p })), periodes: periodes.map((p, id) => ({ id, type: 'stage', ...p })),
      seances, ecos: [], rythmes, types: [] },
  };
  globalThis.fetch = async url => ({ ok: true, status: 200, json: async () => structuredClone(reponses[url]) });
  await suivi.charger();
}
const totaux = r => r.semaines.map(s => s.total);
const faits = (k, jour, prefixe = 'A', debut = 1) => Object.fromEntries(Array.from({ length: k }, (_, i) => [`${prefixe}${i + debut}`, [[jour], [jour]]]));
// 28 jours du lundi 5 janvier à la veille du lundi 2 février
const PARTIEL = { jour: '2026-02-02', modules: { A: 1 } };

const essais = {
  async 'la copie gardée contient les derniers gestes'() {
    await monde({ etapes: { A1: [['2026-01-04'], []] }, dernier: 'A1' });
    suivi.item('A1').faits.qcm.push(JOUR);
    suivi.item('A2').remarque = 'à voir';
    suivi.item('A2').niveau = 'acquis';
    suivi.modules[0].annales['2025|2'] = [{ id: 7, note: 12 }];
    suivi.memoire.dernier = suivi.item('A2');
    const copie = JSON.parse(JSON.stringify(suivi.instantane()));
    await monde({});
    assert.deepEqual(suivi.item('A1').faits.qcm, []);
    suivi.installer(copie);
    assert.deepEqual(suivi.item('A1').faits, { fiche: ['2026-01-04'], qcm: [JOUR] });
    assert.deepEqual([suivi.item('A2').remarque, suivi.item('A2').niveau, suivi.memoire.dernier.id], ['à voir', 'acquis', 'A2']);
    assert.equal(suivi.modules[0].annales['2025|2'][0].note, 12);
    suivi.oublier();
    assert.equal(suivi.instantane(), null);
  },
  async 'une séance est faite par l’étape prévue, le jour dit ou après'() {
    const seance = (etapes, lignes) => ({ id: 1, titre: 'S', jour: '2026-01-05', etapes, lignes });
    const etapes = { A1: [['2026-01-04'], ['2026-01-05']], A2: [['2026-01-06'], []], A3: [[null], [null]], A4: [['2026-01-05'], ['2026-01-06']] };
    await monde({ etapes, seances: [seance(['qcm'], ['A1', 'A2', 'parti']), seance([], ['A1', 'A2', 'A3']), seance(['masquee'], ['A1']), seance(['fiche', 'qcm'], ['A1', 'A4'])] });
    const [qcm, tour, masquee, deux] = o.seancesDu('2026-01-05');
    const vus = s => s.items.map(i => o.prevuFait(s, i));
    assert.deepEqual(vus(qcm), [true, false]);
    assert.deepEqual(vus(tour), [true, false, false]);
    assert.deepEqual(vus(masquee), [true]);
    assert.deepEqual(vus(deux), [false, true]); // la fiche de A1 date d'avant
    assert.deepEqual(o.seancesDu('2026-01-06'), []);
  },
  async 'tours par étape : la même table que côté serveur'() {
    for (const cas of JSON.parse(readFileSync(new URL('tours.json', import.meta.url)))) {
      await monde({ prevus: cas.prevus, etapes: { A1: cas.faits } });
      const i = suivi.item('A1');
      assert.equal(suivi.tours(i), cas.tours, cas.nom);
      assert.deepEqual(cas.fins.map((_, k) => o.finDuTour(i, k + 1)), cas.fins, cas.nom);
    }
  },
  async 'tours par étape : traits, pourcentages et terminé'() {
    const deux = [['2026-01-01', '2026-01-02'], ['2026-01-01', '2026-01-02'], ['2026-01-01', '2026-01-02']];
    const trois = [[...deux[0], '2026-01-03'], deux[1], deux[2]];
    await monde({ prevus: [3, 3, 2], n: 2, etapes: { A1: trois, A2: deux } });
    const m = suivi.modules[0];
    const x = suivi.avancement(m);
    assert.deepEqual([x.tour, x.fini, m.items.map(x.part)], [3, false, [.5, 0]]); // le DP ne compte pas dans le tour
    assert.deepEqual(['fiche', 'qcm', 'dp'].map(e => suivi.pourcent(m, e)), [83, 67, 100]);
    for (const i of m.items) for (const e of ['fiche', 'qcm']) i.faits[e] = ['2026-01-01', '2026-01-02', '2026-01-03'];
    assert.equal(suivi.avancement(m).fini, true);
    m.items[1].faits.dp = ['2026-01-01'];
    const fin = suivi.avancement(m);
    assert.deepEqual([fin.fini, fin.bout, fin.reste.map(i => i.id), m.items.map(fin.part)], [false, true, ['A2'], [1, .5]]);
    assert.deepEqual([suivi.termine(m.items[0]), suivi.termine(m.items[1]), suivi.phrase(m)[0]], [true, false, 'Encore 1 DP']);
  },
  async 'les DP se prévoient, glissés après le tour réglé'() {
    const partiels = [{ jour: '2026-02-02', modules: { A: 4 } }];
    await monde({ prevus: [4, 4, 1], n: 8, partiels });
    const b = o.bilan();
    assert.equal(o.reste(suivi.modules[0]), 40); // 8 items : 4 tours et 1 DP chacun
    assert.equal(o.demande(suivi.modules[0]), 40);
    const dp = b.semaines.map(s => [...s.taches.values()].flat().filter(t => t.etape).length);
    assert.deepEqual([totaux(b), dp], [[10, 10, 10, 10], [0, 0, 6, 2]]); // après les 24 premiers tours
    const rangs = (prevus, but) => { suivi.R.etapes[2].passages = prevus; return o.taches(suivi.item('A1'), but).map(t => (t.etape ? 'dp' : t.rang)); };
    assert.deepEqual(rangs(1, 4), [1, 2, 3, 'dp', 4]);
    assert.deepEqual(rangs(2, 4), [1, 2, 3, 'dp', 4, 'dp']);
    assert.deepEqual(rangs(1, 2), [1, 2, 'dp']); // moins de tours visés que le réglage
    suivi.R.etapes[2].apres = 1;
    assert.deepEqual(rangs(2, 4), [1, 'dp', 2, 'dp', 3, 4]);
    assert.deepEqual(rangs(2, 0), []);
  },
  async 'un DP fait compte le jour même, sans boucler de tour'() {
    await monde({ prevus: [4, 4, 1], n: 8, partiels: [{ jour: '2026-02-02', modules: { A: 4 } }],
      etapes: { A1: [['2026-01-05'], [], ['2026-01-06']], A2: [['2026-01-05'], ['2026-01-06'], []] } });
    const b = o.bilan();
    assert.deepEqual([b.but, b.faits, b.enPlus, o.reste(suivi.modules[0])], [10, 2, 0, 38]);
    assert.deepEqual(b.parts[0].marques.slice(0, 3).map(t => [Boolean(t.fait), t.etape?.cle ?? null]), [[true, null], [true, 'dp'], [false, null]]);
    assert.deepEqual(Object.entries(o.faitsParJour()).map(([j, l]) => [j, l.length]), [['2026-01-06', 2]]); // la fiche seule attend son QCM
  },
  async 'l’avance de la semaine ne revient pas dans le prévu des suivantes'() {
    await monde({ prevus: [4, 4, 1], n: 2, partiels: [{ jour: '2026-02-02', modules: { A: 1 } }],
      etapes: { A1: [['2026-01-05'], ['2026-01-05'], ['2026-01-06']] } });
    const [s, suite] = o.bilan().semaines;
    assert.deepEqual([s.total, suite.total], [1, 1]); // 4 tâches sur 4 semaines, 2 déjà faites
    assert.equal(suite.taches.get(suivi.modules[0])[0].item.id, 'A2');
  },
  async 'une date de QCM changée déplace le tour au planning'() {
    await monde({ etapes: { A1: [['2026-01-05'], ['2026-01-06']] } });
    suivi.item('A1').faits.qcm[0] = '2026-01-02';
    assert.deepEqual(Object.keys(o.faitsParJour()), ['2026-01-05']);
    suivi.item('A1').faits.fiche[0] = '2026-01-01';
    assert.deepEqual(Object.keys(o.faitsParJour()), ['2026-01-02']);
  },
  async 'ECOS : une SDD partagée n’a qu’un suivi, à part des items'() {
    const ecos = { sdd: [{ id: 'x', numero: 14, libelle: 'X' }, { id: 'y', numero: 15, libelle: 'Y' }],
      annees: [{ nom: 'S', modules: [{ id: 'A', sdd: ['x', 'y'] }, { id: 'B', sdd: ['x'] }] }] };
    const avant = async etapes => { await monde({ n: 2, etapes, partiels: [PARTIEL], ecos }); return JSON.stringify([o.bilan().but, o.bilan().faits, o.semestreCourant().id]); };
    const vide = await avant({});
    const faits = { ecos_fiche: Array(4).fill(JOUR), ecos_ent: [JOUR, JOUR] };
    assert.equal(await avant({ x: faits }), vide); // l'objectif des partiels ne bouge pas
    assert.deepEqual([o.bilan().enPlus, o.bilan().ecos, o.faitsParJour()[JOUR].length], [6, 6, 6]); // 4 tours et 2 entraînements, une seule fois
    const [a, b] = suivi.annees[0].modules;
    assert.equal(a.items[0], b.items[0]);
    assert.deepEqual([suivi.avancement(b).fini, suivi.avancement(a).fini, suivi.tours(a.items[0])], [true, false, 4]);
    assert.deepEqual([suivi.etapesDuJour(a), suivi.etapesDuJour(suivi.modules[0])], [6, 0]);
    assert.deepEqual(suivi.phrase(a)[0], 'Plus qu’une SDD');
    a.items[1].faits.ecos_ent.push(JOUR);
    suivi.memoire.derniereSdd = a.items[1];
    const copie = JSON.parse(JSON.stringify(suivi.instantane()));
    await monde({ n: 2, ecos });
    suivi.installer(copie);
    assert.deepEqual([suivi.item('y').faits.ecos_ent, suivi.memoire.derniereSdd.id, suivi.memoire.dernier], [[JOUR], 'y', null]);
  },
  async 'une séance sur une étape à son nombre n’attend plus rien'() {
    const seance = { id: 1, titre: 'S', jour: '2026-01-06', etapes: ['fiche', 'qcm'], lignes: ['A1', 'A2'] };
    await monde({ prevus: [2, 1], seances: [seance], etapes: { A1: [['2026-01-06'], ['2026-01-01']], A2: [['2026-01-01'], ['2026-01-01']] } });
    const [s] = o.seancesDu('2026-01-06');
    assert.deepEqual(s.items.map(i => o.prevuFait(s, i)), [true, false]);
  },
  async 'réparti également, sans rien perdre'() {
    await monde({ partiels: [PARTIEL] });
    assert.deepEqual(totaux(o.repartir()), [10, 10, 10, 10]);
    assert.equal(o.repartir().demande, 10);
    await monde({ n: 37, partiels: [PARTIEL] });
    assert.equal(totaux(o.repartir()).reduce((a, b) => a + b), 37);
  },
  async 'la semaine du partiel ne compte que ses jours d’avant'() {
    await monde({ n: 20, partiels: [{ jour: '2026-01-15', modules: { A: 1 } }] });
    assert.deepEqual(totaux(o.repartir()), [14, 6]);
  },
  async 'les périodes pèsent selon leur rythme'() {
    const periodes = [{ debut: '2026-01-12', fin: '2026-01-18', rythme: 'aucun' }, { debut: '2026-01-19', fin: '2026-01-25', rythme: 'moitie' },
      { debut: '2026-01-26', fin: '2026-02-01', rythme: 'renforce' }];
    await monde({ n: 60, partiels: [PARTIEL], periodes });
    assert.deepEqual(totaux(o.repartir()), [20, 0, 10, 30]);
  },
  async 'la dernière période ajoutée l’emporte'() {
    const periodes = [{ debut: '2026-01-05', fin: '2026-02-01', rythme: 'moitie' }, { debut: '2026-01-12', fin: '2026-01-18', rythme: 'aucun' }];
    await monde({ n: 30, partiels: [PARTIEL], periodes });
    assert.deepEqual(totaux(o.repartir()), [10, 0, 10, 10]);
  },
  async 'valider ne déplace pas l’objectif de la semaine'() {
    await monde({ partiels: [PARTIEL], etapes: faits(6, '2026-01-06') });
    const b = o.bilan();
    assert.deepEqual([b.but, b.faits, b.suite.total], [10, 6, 10]);
  },
  async 'un tour ne compte que si toutes ses étapes sont faites'() {
    await monde({ partiels: [PARTIEL], etapes: { A1: [['2026-01-05'], []], A2: [['2025-12-01'], ['2026-01-06']] } });
    assert.equal(o.bilan().faits, 1);
    assert.equal(o.finDuTour(suivi.item('A2'), 1), '2026-01-06');
  },
  async 'le rattrapage sans date allège sans compter dans la semaine'() {
    await monde({ partiels: [PARTIEL], etapes: { ...faits(20, null), A21: [[null], ['2026-01-06']] } });
    const b = o.bilan();
    assert.deepEqual(totaux(b), [5, 5, 5, 5]);
    assert.equal(b.faits, 1); // complété cette semaine
    assert.deepEqual(Object.keys(o.faitsParJour()), ['2026-01-06']);
  },
  async 'la répartition par jour tombe juste et s’arrête la veille'() {
    await monde({ partiels: [{ jour: '2026-01-15', modules: { A: 1, B: 1 } }], etapes: faits(3, '2026-01-06') });
    const b = o.bilan();
    const jours = o.prevusParJour(b);
    const total = j => jours[j]?.length ?? 0;
    assert.equal(['07', '08', '09', '10', '11'].reduce((s, j) => s + total(`2026-01-${j}`), 0), b.but - 3);
    assert.equal(['12', '13', '14'].reduce((s, j) => s + total(`2026-01-${j}`), 0), b.suite.total);
    assert.equal(total('2026-01-06') + total('2026-01-15'), 0);
  },
  async 'un autre semestre attend la fin du partiel d’avant'() {
    const s2 = { jour: '2026-02-16', modules: { C: 1 } };
    await monde({ partiels: [PARTIEL, s2] });
    const b = o.bilan();
    assert.deepEqual(totaux(b), [10, 10, 10, 10, 5, 5]);
    assert.deepEqual([b.demande, b.des], [10, JOUR]); // l'un après l'autre : rien ne s'additionne
    const jours = Object.entries(o.prevusParJour(b)).filter(([, l]) => l.some(x => x.m.id === 'C')).map(([j]) => j).sort();
    assert.ok(jours[0] >= '2026-02-03' && jours.at(-1) < '2026-02-16');
    // Le même semestre n'attend pas.
    await monde({ partiels: [PARTIEL, { jour: '2026-02-16', modules: { B: 1 } }] });
    assert.ok(o.bilan().parts.some(x => x.m.id === 'B'));
    // Une date choisie l'emporte, plus tard ou tout de suite.
    await monde({ partiels: [PARTIEL, { ...s2, debut: '2026-02-09' }] });
    assert.deepEqual(totaux(o.repartir()), [10, 10, 10, 10, 0, 10]);
    await monde({ partiels: [PARTIEL, { ...s2, debut: JOUR }] });
    assert.ok(o.bilan().parts.some(x => x.m.id === 'C'));
    // Le lendemain d'un autre semestre : aucun jour entre les deux, donc pas d'attente.
    await monde({ partiels: [PARTIEL, { jour: '2026-02-03', modules: { C: 1 } }] });
    assert.equal(totaux(o.repartir()).reduce((x, y) => x + y), 50);
    // Le premier partiel passé, le second n'avance pas ses dates.
    await monde({ partiels: [{ jour: '2026-01-06', modules: { A: 1 } }, { jour: '2026-01-19', modules: { C: 1 } }] });
    assert.deepEqual([o.debutRevisions(suivi.planning.partiels[1]), totaux(o.repartir())], ['2026-01-07', [4, 6]]);
  },
  async 'l’avance sur un partiel lointain ne remplit pas la semaine'() {
    await monde({ partiels: [PARTIEL, { jour: '2026-02-16', modules: { C: 1 } }], etapes: faits(4, '2026-01-06', 'C') });
    const b = o.bilan();
    assert.deepEqual([b.but, b.faits, totaux(b).reduce((x, y) => x + y)], [10, 0, 46]);
  },
  async 'une demande plus forte plus tard dit quand elle commence'() {
    await monde({ n: 4, partiels: [PARTIEL, { jour: '2026-02-10', modules: { C: 4 } }] });
    const b = o.bilan();
    assert.deepEqual([b.demande, b.des], [40, '2026-02-03']);
    assert.equal(o.conseil(b, {}).moins.m.id, 'C');
  },
  async 'un jour sans rien faire se répartit sur les suivants'() {
    await monde({ n: 28, partiels: [PARTIEL] }); // 7 par semaine ; lundi et mardi sont passés sans rien
    const b = o.bilan();
    const jours = o.prevusParJour(b);
    assert.equal(['07', '08', '09', '10', '11'].reduce((s, j) => s + (jours[`2026-01-${j}`]?.length ?? 0), 0), 7);
  },
  async 'aucun jour de travail : une demande sans fin, pas une erreur'() {
    await monde({ partiels: [PARTIEL], periodes: [{ debut: '2026-01-01', fin: '2026-02-10', rythme: 'aucun' }] });
    const b = o.bilan();
    assert.equal(b.demande, Infinity);
    assert.deepEqual(totaux(b), [0, 0, 0, 0]);
    assert.deepEqual(o.prevusParJour(b), {});
    assert.equal(o.conseil(b, {}).moins, null);
  },
  async 'conseil : au-delà du maximum, le tour qui allège le plus'() {
    await monde({ n: 60, partiels: [{ jour: '2026-02-02', modules: { A: 2, B: 3 } }] });
    const b = o.bilan(); // 150 tours en 4 semaines
    assert.equal(b.demande, 37.5);
    const c = o.conseil(b, {});
    assert.deepEqual([c.trop, c.moins.m.id, c.moins.tours, c.moins.demande], [true, 'A', 1, 22.5]);
  },
  async 'conseil : au-delà du rythme réel, avec sa marge'() {
    await monde({ partiels: [PARTIEL] });
    const b = o.bilan(); // 10 par semaine
    assert.equal(o.conseil(b, { normal: 9 }).trop, false);
    assert.equal(o.conseil(b, { normal: 8 }).trop, true);
    assert.equal(o.conseil(b, {}).trop, false);
  },
  async 'rythme réel après quatorze jours seulement'() {
    await monde({ etapes: faits(26, '2025-12-25') }); // 13 jours passés
    assert.deepEqual(o.rythmeReel(), {});
    await monde({ etapes: faits(26, '2025-12-24') });
    assert.deepEqual(o.rythmeReel(), { normal: 13 });
  },
  async 'visés au-delà des tours suivis : ramenés au réglage'() {
    await monde({ n: 1, partiels: [{ jour: '2026-02-02', modules: { A: 8 } }] });
    assert.equal(o.reste(suivi.modules[0]), 4);
  },
  async 'semestre en cours : choisi, puis partiel, puis dernier item'() {
    await monde({ dernier: 'C1' });
    assert.equal(o.semestreCourant().id, 's2');
    await monde({ dernier: 'C1', partiels: [PARTIEL] });
    assert.deepEqual([o.semestreCourant().id, o.moduleCourant().id], ['s1', 'A']);
    await monde({ semestre: 's2', partiels: [PARTIEL] });
    assert.equal(o.semestreCourant().id, 's2');
    await monde({ partiels: [{ jour: JOUR, modules: { C: 1 } }] }); // le jour même, il est passé
    assert.equal(o.semestreCourant().id, 's1');
  },
  async 'à faire d’abord : tours, puis fragiles, puis ordre'() {
    await monde({ n: 4, partiels: [{ jour: '2026-02-02', modules: { A: 2 } }], etapes: faits(1, '2026-01-06'), niveaux: { A3: 'a_revoir', A1: 'a_revoir' } });
    assert.deepEqual(o.aFaireDabord(9).map(i => i.id), ['A3', 'A2', 'A4', 'A1']);
  },
};
let rates = 0;
for (const [nom, essai] of Object.entries(essais)) {
  try { await essai(); } catch (e) { rates++; console.log(`RATÉ ${nom}\n${e.message}`); }
}
console.log(`${Object.keys(essais).length - rates} sur ${Object.keys(essais).length}`);
process.exit(rates ? 1 : 0);
