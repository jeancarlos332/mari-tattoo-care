/** iPhone o iPad. El iPad se identifica como un Mac, pero con pantalla táctil. */
export const isAppleMobile =
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1);
