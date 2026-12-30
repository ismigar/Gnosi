import { articleOutline } from './ideaChoices';

export function words(text: string): number {
    return text.match(/\S+/gu)?.length ?? 0;
}

export function budget(text: string) {
    const total = words(text);
    return { total, min: Math.ceil(total * 15 / 100), max: Math.floor(total / 5) };
}

export function boldInput(text: string, instruction: string) {
    const { total, min, max } = budget(text);
    const { context, lines } = articleOutline(text);
    const ranges = lines.filter(line => words(line) <= Math.min(36, max) && text.indexOf(line) === text.lastIndexOf(line))
        .slice(0, 100).map(line => {
            const start = text.indexOf(line);
            return { start, end: start + line.length };
        });
    const needed = ranges.length >= 4 ? fitBold(text, ranges).length : 0;
    const target = String(Math.round(total * 0.175));
    if (!needed) {
        return { context: text, choices: undefined, prompt: instruction +
            '\nRead the whole article. Quote its essential ideas verbatim in complete clauses, ' +
            String(min) + '–' + String(max) + ' words total (15–20%).' };
    }
    const average = ranges.reduce((sum, r) => sum + words(text.slice(r.start, r.end)), 0) / ranges.length;
    const count = String(Math.min(100, Math.max(Math.ceil(min / average) + 2, Math.round(total / 85))));
    const prompt = instruction +
        '\nSummarize this entire article by selecting about ' + count + ' S-codes. Copy ONLY the exact S-codes into passages. ' +
        'Include the most informative definition (what it does), the original problem, concrete steps in order, and the final action. ' +
        'Never return prose. Aim for ' + target + ' words across the lines plus alternatives.';
    return { context, choices: lines, prompt };
}

interface Range { start: number; end: number }

interface Selection { score: number; ranges: Range[] }

// Process the article in reading order. At each word count keep the best
// combination with and without a highlight in the current section separately.
// This makes the coverage bonus apply just once per section.
export function fitBold(text: string, matches: Range[], outline = false): Range[] {
    const { total, min, max } = budget(text);
    if (!min || min > max || !matches.length) return [];
    // Anchor the beginning, centre and end in the selected material. Keep
    // provider priority separate from document order and word count.
    const middle = text.length / 2;
    const distance = (r: Range) => Math.abs((r.start + r.end) / 2 - middle);
    const ordered = [...matches].sort((a, b) => a.start - b.start);
    // When several parts of the final sentence were nominated, the last
    // modifier need not be the conclusion. Use the model's preferred part.
    const last = ordered.at(-1);
    const sentence = last && outline
        ? new Intl.Segmenter(undefined, { granularity: 'sentence' }).segment(text).containing(last.start)
        : undefined;
    const conclusion = sentence ? matches.find(r => r.start >= sentence.index) : last;
    const anchors = new Set([ordered[0], matches.reduce((a, b) => distance(a) < distance(b) ? a : b), conclusion]);
    const sections = Math.min(matches.length, Math.ceil(total / 70));
    const options = new Map<number, Selection>([[0, { score: 0, ranges: [] }]]);
    const local = new Map<number, Selection>();
    const finishSection = () => {
        for (const [count, candidate] of local) {
            if (candidate.score > (options.get(count)?.score ?? -Infinity)) options.set(count, candidate);
        }
        local.clear();
    };
    let section = -1;
    let paragraphEnd = -1;
    for (const range of ordered) {
        const next = Math.floor((range.start + range.end) * sections / (2 * text.length));
        // Even nearby sentences can represent different paragraphs.
        if ((!outline && next !== section) || range.start > paragraphEnd) {
            const newline = text.indexOf('\n', range.start);
            paragraphEnd = newline < 0 ? text.length : newline;
            finishSection();
            section = next;
        }
        const size = words(text.slice(range.start, range.end));
        const priority = range === matches[0] ? 100 : 1 / (1 + matches.indexOf(range));
        const standalone = /^\p{Lu}/u.test(text.slice(range.start, range.end)) ? 2 : 0;
        const penalty = outline ? -(priority + standalone + (anchors.has(range) ? 20 : 0)) : Math.abs(size - 12);
        const extend = (count: number, selected: Selection, bonus: number) => {
            const sum = count + size;
            if (sum > max) return;
            const score = selected.score + bonus - penalty;
            if (score > (local.get(sum)?.score ?? -Infinity)) {
                local.set(sum, { score, ranges: [...selected.ranges, range] });
            }
        };
        for (const [count, selected] of Array.from(local)) extend(count, selected, 0);
        for (const [count, selected] of options) extend(count, selected, outline ? 10 : 24);
    }
    finishSection();
    let best: Range[] = [];
    let highest = -Infinity;
    for (const [count, selected] of options) {
        if (count < min) continue;
        const score = selected.score - (Math.abs(count - (min + max) / 2) * (outline ? 0.25 : 1));
        if (score > highest) {
            best = selected.ranges;
            highest = score;
        }
    }
    return best;
}
