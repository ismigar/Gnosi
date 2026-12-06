type BlockNoteNamedColor =
    | 'gray'
    | 'brown'
    | 'red'
    | 'orange'
    | 'yellow'
    | 'green'
    | 'blue'
    | 'purple'
    | 'pink';

const BLOCKNOTE_NAMED_COLORS = new Set<string>([
    'default',
    'gray',
    'brown',
    'red',
    'orange',
    'yellow',
    'green',
    'blue',
    'purple',
    'pink',
]);

// Exact hex matches for Notion (light/dark) and BlockNote (light/dark) palettes.
const EXACT_HEX_TO_TOKEN: Readonly<Record<string, BlockNoteNamedColor>> = {
    // Notion light backgrounds
    '#f1f1ef': 'gray',
    '#f4eeee': 'brown',
    '#fbecdd': 'orange',
    '#fbf3db': 'yellow',
    '#edf3ec': 'green',
    '#e7f3f8': 'blue',
    '#f6f3f9': 'purple',
    '#faf1f5': 'pink',
    '#fdebec': 'red',
    // BlockNote light backgrounds
    '#ebeced': 'gray',
    '#e9e5e3': 'brown',
    '#fbe4e4': 'red',
    '#f6e9d9': 'orange',
    '#ddedea': 'green',
    '#ddebf1': 'blue',
    '#eae4f2': 'purple',
    '#f4dfeb': 'pink',
    // Notion dark backgrounds
    '#252525': 'gray',
    '#2f2f2f': 'gray',
    '#4a3228': 'brown',
    '#5c3b23': 'orange',
    '#564328': 'yellow',
    '#243d30': 'green',
    '#143a4e': 'blue',
    '#3c2d49': 'purple',
    '#4e2c3c': 'pink',
    '#522e2a': 'red',
    // BlockNote dark backgrounds & shared text colors
    '#9b9a97': 'gray',
    '#787774': 'gray',
    '#bebdb8': 'gray',
    '#64473a': 'brown',
    '#9f6b53': 'brown',
    '#8e6552': 'brown',
    '#be3434': 'red',
    '#e03e3e': 'red',
    '#d44c47': 'red',
    '#ec4040': 'red',
    '#b7600a': 'orange',
    '#d9730d': 'orange',
    '#e3790d': 'orange',
    '#b58b00': 'yellow',
    '#dfab01': 'yellow',
    '#cb912f': 'yellow',
    '#4d6461': 'green',
    '#448361': 'green',
    '#6b8b87': 'green',
    '#0b6e99': 'blue',
    '#337ea9': 'blue',
    '#0e87bc': 'blue',
    '#6940a5': 'purple',
    '#9065b0': 'purple',
    '#8552d7': 'purple',
    '#ad1a72': 'pink',
    '#c14c8a': 'pink',
    '#da208f': 'pink',
};

interface RgbColor {
    readonly r: number;
    readonly g: number;
    readonly b: number;
    readonly a?: number;
}

function clampChannel(value: number): number {
    return Math.max(0, Math.min(255, Math.round(value)));
}

function parseCssColor(raw: string): RgbColor | null {
    const trimmed = raw.trim().toLowerCase();
    const shortHex = /^#([0-9a-f]{3})$/.exec(trimmed);
    if (shortHex?.[1]) {
        const hex = shortHex[1];
        return {
            r: Number.parseInt(hex.charAt(0).repeat(2), 16),
            g: Number.parseInt(hex.charAt(1).repeat(2), 16),
            b: Number.parseInt(hex.charAt(2).repeat(2), 16),
        };
    }
    const fullHex = /^#([0-9a-f]{6})([0-9a-f]{2})?$/.exec(trimmed);
    if (fullHex?.[1]) {
        const hex = fullHex[1];
        const alphaHex = fullHex[2];
        return {
            r: Number.parseInt(hex.slice(0, 2), 16),
            g: Number.parseInt(hex.slice(2, 4), 16),
            b: Number.parseInt(hex.slice(4, 6), 16),
            a: alphaHex ? Number.parseInt(alphaHex, 16) / 255 : undefined,
        };
    }
    const rgb = /^rgba?\(\s*(\d+(?:\.\d+)?)\s*[,\s]\s*(\d+(?:\.\d+)?)\s*[,\s]\s*(\d+(?:\.\d+)?)(?:\s*[,/]\s*(\d*(?:\.\d+)?)(%?))?\s*\)$/.exec(trimmed);
    if (rgb?.[1] && rgb[2] && rgb[3]) {
        let a: number | undefined;
        if (rgb[4]) {
            const parsedAlpha = Number.parseFloat(rgb[4]);
            a = rgb[5] === '%' ? parsedAlpha / 100 : parsedAlpha;
        }
        return {
            r: clampChannel(Number.parseFloat(rgb[1])),
            g: clampChannel(Number.parseFloat(rgb[2])),
            b: clampChannel(Number.parseFloat(rgb[3])),
            a,
        };
    }
    return null;
}

function toHex(rgb: RgbColor): string {
    return `#${rgb.r.toString(16).padStart(2, '0')}${rgb.g.toString(16).padStart(2, '0')}${rgb.b.toString(16).padStart(2, '0')}`;
}

function nearestTokenFromRgb(rgb: RgbColor): BlockNoteNamedColor {
    const r = rgb.r / 255;
    const g = rgb.g / 255;
    const b = rgb.b / 255;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const delta = max - min;
    const lightness = (max + min) / 2;
    const saturation = delta === 0 ? 0 : delta / (1 - Math.abs(2 * lightness - 1));

    if (saturation < 0.08) return 'gray';

    const rawHue = max === r
        ? ((g - b) / delta) % 6
        : max === g
            ? (b - r) / delta + 2
            : (r - g) / delta + 4;
    let hue = Math.round(rawHue * 60);
    if (hue < 0) hue += 360;

    if (hue < 15 || hue >= 345) return 'red';
    if (hue < 42) {
        return (saturation < 0.35 && lightness < 0.72) || lightness < 0.42 ? 'brown' : 'orange';
    }
    if (hue < 70) return 'yellow';
    if (hue < 175) return 'green';
    if (hue < 250) return 'blue';
    if (hue < 305) return 'purple';
    return 'pink';
}

/**
 * Maps CSS rgb()/rgba()/#hex colors (e.g. Notion imports) to BlockNote's 9
 * built-in color tokens so BlockNote's theme-aware CSS rules match in both
 * light and dark modes.
 */
export function normalizeBlockNoteColor(raw: unknown): string | undefined {
    if (typeof raw !== 'string') return undefined;
    const trimmed = raw.trim();
    if (!trimmed) return undefined;
    const lower = trimmed.toLowerCase();
    if (lower === 'transparent') return 'default';
    if (lower === 'grey') return 'gray';
    if (BLOCKNOTE_NAMED_COLORS.has(lower)) return lower;

    const rgb = parseCssColor(lower);
    if (!rgb) return trimmed;
    if (rgb.a !== undefined && rgb.a <= 0.01) return 'default';

    const exact = EXACT_HEX_TO_TOKEN[toHex(rgb)];
    if (exact) return exact;

    return nearestTokenFromRgb(rgb);
}
