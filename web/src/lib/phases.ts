// Each group (phase) on the map gets its own realm colour, so the journey reads as a series of
// worlds. Colours are picked for contrast on the night background.
const PALETTE = ['#6fb4ff', '#b48cff', '#ffcf5a', '#3fe0d0', '#ff7a8a', '#42e39b', '#ff9f4a'];

export function realmColors(groups: (string | undefined)[]): Map<string, string> {
  const map = new Map<string, string>();
  for (const g of groups) {
    if (g && !map.has(g)) map.set(g, PALETTE[map.size % PALETTE.length]);
  }
  return map;
}

export function daysUntil(date: string): number {
  const ms = new Date(date + 'T00:00:00').getTime() - Date.now();
  // Whole days left, matching the live countdown (11 days 22 hours reads as 11).
  return Math.max(0, Math.floor(ms / 86_400_000));
}

export function formatDate(date: string): string {
  return new Date(date + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}
