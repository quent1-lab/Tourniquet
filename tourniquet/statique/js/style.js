// Lu avant l'affichage, pour que la page s'ouvre tout de suite dans le style choisi la dernière fois.
try {
  document.documentElement.dataset.style = localStorage.getItem('style') || 'lilas';
} catch { /* stockage refusé : le style arrive avec le compte */ }
