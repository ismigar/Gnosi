import { BlockNoteEditor } from '@blocknote/core';
import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import { blocksToRichMarkdown } from '../../../shared/editor/markdown-mapper';
import { createEditorSchema } from './block-editor/schema';
import { useGeneratedContent } from './block-editor/useGeneratedContent';
import { useInitialDocument } from './block-editor/useInitialDocument';
import { articleMarkdown } from './block-editor/articleSource';
import { articleOutline } from './ideaChoices';
import { boldInput } from './boldBudget';
import { markBold, planBold } from './articleBold';

const schema = createEditorSchema({
    allTables: [], idToTitle: {}, pageId: null, registry: { databases: [], tables: [], views: [] },
    onCreateRecord: null, onDeletePage: null, onEditSchema: null, onOpenParallel: null,
});

it('only inserts markers around verbatim, unambiguous passages in source order', () => {
    const source = '  First  idea.\n\nThen “an idea”. Repeated. Repeated. **Prior**  \n';
    const result = planBold(source, JSON.stringify({
        passages: ['an idea', 'First  idea', 'First  idea.', 'Repeated', 'prior', 'Prior', 'invented', 'hen'],
    }));
    expect(result?.preview).toBe('  **First  idea**.\n\nThen “**an idea**”. Repeated. Repeated. **Prior**  \n');
    expect(result?.passages).toEqual(['First  idea', 'an idea']);
    for (const unsafe of ['new article', '{"passages":["First idea"]}', '{"passages":["Repeated"]}', '{}']) {
        expect(planBold(source, unsafe)).toBeNull();
    }
});

it('never splits Unicode characters or joined emoji', () => {
    const text = 'Mira 🌟 avui 👩‍💻.';
    expect(planBold(text, JSON.stringify({ passages: ['\ud83c', '👩'] }))).toBeNull();
    expect(planBold(text, JSON.stringify({ passages: ['🌟', '👩‍💻'] }))?.preview).toBe('Mira **🌟** avui **👩‍💻**.');
});

it('uses only bold marks on the reviewed document, without reparsing, reordering or replacing blocks', async () => {
    const editor = BlockNoteEditor.create({ schema, initialContent: [
        { type: 'paragraph', content: 'Sovint  ens cal obeir. Ànima i cos.' },
        { type: 'paragraph', content: [{ type: 'link', href: 'https://example.org', content: 'Link' }] },
    ] });
    const save = vi.fn(async () => {});
    const replace = vi.spyOn(editor, 'replaceBlocks');
    const before = editor.document;
    const source = blocksToRichMarkdown(before);
    const plan = planBold(source, JSON.stringify({ passages: ['Sovent', 'obedir', 'Anima i cos', 'ens cal obeir'] }));
    if (!plan) throw new Error('Expected literal matches');
    expect(() => markBold(editor, { ...plan, preview: 'altered' }, 'blocked')).toThrow('blocked');
    expect(editor.document).toEqual(before);
    expect(markBold(editor, { preview: '', passages: ['ens cal obeir', 'Link'] }, 'blocked')).toBe(false);
    expect(editor.document).toEqual(before);
    let current!: ReturnType<typeof useGeneratedContent>;
    function Harness() {
        current = useGeneratedContent(editor, schema, save, 'article');
        return null;
    }
    mountTestComponent(<Harness />);
    act(() => { current.openPageEdit(); });
    const anchor = current.aiRequest?.anchor;
    await expect(current.insertGeneratedMarkdown('rewritten', anchor, plan.passages)).rejects.toThrow();
    expect(save).not.toHaveBeenCalled();
    await current.insertGeneratedMarkdown(plan.preview, anchor, plan.passages);
    expect(save).toHaveBeenCalledOnce();
    expect(replace).not.toHaveBeenCalled();
    expect(editor.document.map(block => block.id)).toEqual(before.map(block => block.id));
    expect(editor.document[1]).toEqual(before[1]);
    expect(blocksToRichMarkdown(editor.document)).toEqual(plan.preview);
    expect(plan.preview.replaceAll('**', '')).toEqual(source);
    await expect(current.insertGeneratedMarkdown(plan.preview, anchor, plan.passages)).rejects.toThrow();
    expect(save).toHaveBeenCalledOnce();
});

it.each(['second idea', 'First paragraph.'])('preserves line breaks when marking %s', async passage => {
    const source = 'First paragraph.\nA second idea.\n<empty-block/>\n[Read more](https://example.org)';
    const editor = BlockNoteEditor.create({ schema });
    const save = vi.fn(() => { saved = articleMarkdown(editor, 'page', true); return Promise.resolve(); });
    let saved = '';
    let current!: ReturnType<typeof useGeneratedContent>;
    const set = vi.fn();
    function Harness() {
        useInitialDocument({ editor, schema, noteFilename: 'page', initialContent: source, setBlocks: set, setIsParsing: set });
        current = useGeneratedContent(editor, schema, save, 'page');
        return null;
    }
    mountTestComponent(<Harness />);
    await act(async () => { await Promise.resolve(); });
    act(() => { current.openPageEdit(); });
    expect(current.aiRequest?.context).toBe(source);
    const expected = source.replace(passage, `**${passage}**`);
    await current.insertGeneratedMarkdown(expected, current.aiRequest?.anchor, [passage]);
    expect(saved).toBe(expected);
    expect(articleMarkdown(editor, 'different', true)).toBe(blocksToRichMarkdown(editor.document));
    editor.replaceBlocks(editor.document, [{ type: 'paragraph', content: 'New text' }]);
    expect(articleMarkdown(editor, 'page', true)).toBe('New text');
});

it('resolves vowel accents to the original slices, including decomposed endings', () => {
    const source = '📝 Raó i decisio\u0301. País i qüestió. Cafe.';
    const plan = planBold(source, JSON.stringify({ passages: ['Raò i decisio', 'Pais i questio', 'Café'] }));
    expect(plan?.passages).toEqual(['Raó i decisio\u0301', 'País i qüestió', 'Cafe']);
    expect(plan?.preview).toBe('📝 **Raó i decisio\u0301**. **País i qüestió**. **Cafe**.');
});

it('prefers exact matches and rejects ambiguous, partial or rewritten selections', () => {
    const source = 'Més Mes. Això. Això. Cançó. Decisió. **Fàcil**.';
    expect(planBold(source, '{"passages":["Mes"]}')?.preview).toBe('Més **Mes**. Això. Això. Cançó. Decisió. **Fàcil**.');
    expect(planBold(source, JSON.stringify({
        passages: ['MÉS', 'Mès', 'Aixo', 'Canco', 'decisio', 'Decisi', 'cisio', 'Facil'],
    }))).toBeNull();
});

it('fits whole verified clauses to the article budget and preserves the original accents', () => {
    const source = 'Un dos tres quatre cinc sis set vuit nou deu onze dotze tretze catorze quinze setze disset divuit dinou vint-i-dos.';
    const select = (...passages: string[]) => planBold(source, JSON.stringify({ passages }), true);
    expect(select('Un dos', 'tres quatre cinc sis set', 'nou deu')?.preview)
        .toBe('**Un dos** tres quatre cinc sis set vuit **nou deu** onze dotze tretze catorze quinze setze disset divuit dinou vint-i-dos.');
    expect(select('Un dos tres quatre cinc', 'tres', 'nou')).toBeNull();
    expect(select('Un dos tres quatre cinc', 'Un dos tres')?.passages).toEqual(['Un dos tres']);
    expect(planBold('one two three four five six seven', '{"passages":["one two three four"]}', true)).toBeNull();
    expect(select('Un dos trés')?.passages).toEqual(['Un dos tres']);
});

it('uses later candidates to spread emphasis, preserving the original apostrophe', () => {
    const tokens = Array.from({ length: 210 }, (_, index) => 'word' + String(100 + index));
    tokens[190] = "l'article";
    const quote = (start: number, size = 12) => tokens.slice(start, start + size).join(' ');
    const result = planBold(tokens.join(' '), JSON.stringify({
        passages: [quote(0), quote(15), quote(31), quote(60, 25), quote(91), quote(190).replace("'", "’")],
    }), true);
    expect(result?.passages).toEqual([quote(0), quote(91), quote(190)]);
});

it('accepts only whole offered ideas and keeps the budget tied to the original', () => {
    const lines = [
        'Quina funció tenen les places del barri?',
        'Els espais públics creen vincles entre veïns.',
        'Les biblioteques faciliten el diàleg entre generacions.',
        'Compartir experiències ajuda a construir projectes comuns.',
        'La convivència requereix temps i escolta activa.',
        'Tothom ha de poder participar en igualtat.',
    ];
    const source = lines.join(' ');
    const { choices, context } = boldInput(source, 'Highlight');
    expect(context).toBe(lines.map((line, i) => 'S' + String(i + 1) + ' ' + line).join('\n'));
    const select = (...passages: string[]) => planBold(source, JSON.stringify({ passages }), true, choices);
    expect(select('Els espais públics creen', 'Les biblioteques faciliten')).toBeNull();
    expect(select('Els espais publics creen vincles entre veïns.')?.passages).toEqual([lines[1]]);
});

it('does not split a quotation at an internal pause to meet the length goal', () => {
    const statement = '«Quan no trobem una resposta, encara ens queda la possibilitat de preguntar»';
    const source = statement + ', va dir el professor als alumnes durant la sessió inaugural de la nova escola.';
    const input = boldInput(Array.from({ length: 5 }, (_, i) => source.replace('resposta', 'resposta ' + String(i))).join('\n'), 'Highlight');
    expect(input.context).toContain(statement.replace('resposta', 'resposta 0'));
});

it('retains direct selection when no combination of whole lines can fit', () => {
    const lines = ['One', 'Two', 'Three', 'Four'].map(label => label + ' simple ideas can reshape a whole neighbourhood.');
    const text = [...lines, Array.from({ length: 26 }, () => 'word').join(' ')].join('\n');
    const input = boldInput(text, 'Highlight');
    expect(input.choices).toBeUndefined();
    expect(input.context).toBe(text);
});

it('requests enough short sentences to reach the lower bound', () => {
    const lines = Array.from({ length: 50 }, (_, index) => 'Team ' + String(index) + ' completed its assignment today.');
    const text = lines.join('\n');
    const { choices, prompt } = boldInput(text, 'Highlight');
    const count = Number(/about (\d+)/u.exec(prompt)?.[1]);
    expect(choices?.length).toBe(50);
    expect(planBold(text, JSON.stringify({ passages: lines.slice(0, count) }), true, choices)).not.toBeNull();
});

it('keeps a short appositive with the claim that names it', () => {
    const idea = 'La ciutat va recuperar un espai essencial de la vida col·lectiva, la plaça major';
    expect(articleOutline(idea + ', després de molts anys de reivindicacions de les entitats del barri.').lines[0]).toContain(idea);
});

it('recovers one substituted word from the original, never from the suggestion', () => {
    const clause = 'El temps passa més o menys de pressa';
    const source = '📝 ' + clause + '. ' + 'mot '.repeat(35);
    const reply = JSON.stringify({ passages: ['El temps passa mes o menos de pressa'] });
    const selection = planBold(source, reply, true, [clause]);
    expect(selection?.passages).toEqual([clause]);
    expect(selection?.preview).toBe(source.replace(clause, '**' + clause + '**'));
    expect(planBold(source, reply, true, ['other'])).toBeNull();
});

it('declines weak or ambiguous word substitutions, preferring exact originals', () => {
    const phrase = 'Cal escoltar les persones amb molta cura';
    const other = phrase.replace('molta', 'més');
    const select = (source: string, term: string) =>
        planBold(source + '. ' + 'mot '.repeat(35 - source.split(' ').length), JSON.stringify({ passages: [term] }), true);
    expect(select(phrase, other)?.passages).toEqual([phrase]);
    expect(planBold(phrase, JSON.stringify({ passages: [other] }))).toBeNull();
    expect(select(phrase + '. ' + other, other)?.passages).toEqual([other]);
    expect(select(phrase + '. ' + other, phrase.replace('molta', 'poca'))).toBeNull();
    expect(select(phrase, 'Cal mirar les persones amb poca cura')).toBeNull();
    expect(select(phrase, 'persones amb poca cura')).toBeNull();
    expect(select(phrase.replace('amb', '\namb'), other)).toBeNull();
    expect(select(phrase.replace('molta', '12'), phrase.replace('molta', '13'))).toBeNull();
});

it('keeps the definition inside a long paragraph available and resolves only consistent references', () => {
    const intro = 'Many people know the name of this method.';
    const definition = 'The method helps a group resolve disagreements by listening carefully to all sides and then identifying common ground before choosing a solution.';
    const source = [intro, definition, ...Array.from({ length: 10 }, (_, i) =>
        'This is another supporting point in the article number ' + String(i) + '.')].join(' ');
    const { choices, context } = boldInput(source, 'Highlight');
    expect(context).toContain('S2 ' + definition);
    expect(choices?.join(' ')).toBe(source);
    const select = (entry: string) => planBold(source, JSON.stringify({ passages: [entry] }), true, choices);
    expect(select('S2')?.passages).toEqual([definition]);
    expect(select('S2 ' + definition.replace('resolve', 'solve'))?.preview).toBe(source.replace(definition, '**' + definition + '**'));
    expect(select('S1 ' + definition)).toBeNull();
    expect(select('S99')).toBeNull();
});

it('respects editorial priority even when a later choice fills the same budget', () => {
    const lines = Array.from({ length: 10 }, (_, i) => 'Team ' + String(i) + ' created a new approach to the shared problem.');
    const text = lines.join(' ');
    const result = planBold(text, JSON.stringify({ passages: ['S10', 'S1', 'S2', 'S6'] }), true, lines);
    expect(result?.passages).toEqual([lines[0], lines[9]]);
});

it('keeps the preferred action ahead of a trailing modifier in the same sentence', () => {
    const start = 'We can share resources by pooling our household budgets.';
    const middle = 'The members vote on proposals at a monthly assembly.';
    const action = 'The group then buys the chosen supplies for everyone,';
    const detail = 'allowing neighbours to enjoy the benefits of working together.';
    const text = [start, 'context '.repeat(60), middle, 'context '.repeat(60), action + ' ' + detail].join('\n');
    const choices = [start, middle, action, detail];
    const reply = JSON.stringify({ passages: ['S1', 'S2', 'S3', 'S4'] });
    expect(planBold(text, reply, true, choices)?.passages).toEqual([start, middle, action.slice(0, -1)]);
});
