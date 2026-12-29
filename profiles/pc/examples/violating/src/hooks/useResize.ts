export function useResize(handler: () => void) {
  window.addEventListener('resize', handler);
  return () => window.removeEventListener('resize', handler);
}
