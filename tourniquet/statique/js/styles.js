// Style de couleur de la page. Les jetons de chacun sont dans css/styles.css.
export const styleCourant = () => document.documentElement.dataset.style;

export function appliquerStyle(style) {
  document.documentElement.dataset.style = style ?? 'lilas';
  try { localStorage.setItem('style', style ?? 'lilas'); } catch { /* stockage refusé : relu avec le compte */ }
}
