import type { PackTheme } from './types';

/** CSS variables that recolour the app for a franchise. --red is the app's accent name. */
export function themeStyle(theme: PackTheme | undefined): string {
  if (!theme) return '';
  const accent = theme.Accent;
  return [
    `--red: ${accent}`,
    `--red-deep: color-mix(in srgb, ${accent} 62%, #000)`,
    `--on-red: ${isLight(accent) ? '#0a0a0b' : '#fff'}`,
  ].join('; ');
}

/** True for accents too light for white text (relative luminance above ~0.45). */
export function isLight(hex: string): boolean {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
  if (!m) return false;
  const [r, g, b] = m.slice(1).map((h) => {
    const c = parseInt(h, 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45;
}
