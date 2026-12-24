// Style de couleur de la page. Les jetons de chacun sont dans css/styles.css.
export const styleCourant = () => document.documentElement.dataset.style;

/** La barre du téléphone prend la couleur du fond. */
export function teinterCadre() {
  document.querySelector('meta[name=theme-color]').content = getComputedStyle(document.body).backgroundColor;
}

export function appliquerStyle(style) {
  document.documentElement.dataset.style = style ?? 'lilas';
  teinterCadre();
  try { localStorage.setItem('style', style ?? 'lilas'); } catch { /* stockage refusé : relu avec le compte */ }
}
