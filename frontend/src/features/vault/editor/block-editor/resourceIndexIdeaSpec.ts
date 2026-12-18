import { createBlockSpec, createToggleWrapper } from '@blocknote/core';

const expansionByEditor = new WeakMap<object, Map<string, boolean>>();

export const resourceIndexIdeaSpec = createBlockSpec({
    type: 'resource_index_idea',
    propSchema: { ordinal: { default: '1' } },
    content: 'inline',
}, {
    meta: { isolating: false },
    render(block, editor) {
        const contentDOM = document.createElement('p');
        contentDOM.className = 'gnosi-native-index-idea';
        contentDOM.dataset.ordinal = block.props.ordinal;
        const expanded = expansionByEditor.get(editor) ?? new Map<string, boolean>();
        expansionByEditor.set(editor, expanded);
        const wrapper = createToggleWrapper(block, editor, contentDOM, {
            set: (entry, open) => { expanded.set(entry.id, open); },
            get: entry => expanded.get(entry.id) === true,
        });
        return { ...wrapper, contentDOM };
    },
    toExternalHTML(block) {
        const dom = document.createElement('li');
        dom.value = Number(block.props.ordinal) || 1;
        const contentDOM = document.createElement('p');
        dom.appendChild(contentDOM);
        return { dom, contentDOM };
    },
});
