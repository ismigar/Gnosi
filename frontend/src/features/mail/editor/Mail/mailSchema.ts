import {
    addDefaultPropsExternalHTML, BlockNoteSchema, createBlockSpec, defaultProps, parseDefaultProps,
} from '@blocknote/core';

function paragraph() {
    const dom = document.createElement('p');
    return { dom, contentDOM: dom };
}

export const noticeStyle = { fontSize: '11px', lineHeight: '1.4', color: '#555555' };

const signatureNotice = createBlockSpec({
    type: 'signatureNotice',
    propSchema: defaultProps,
    content: 'inline',
}, {
    parse(element) {
        if (!element.matches('div[data-mail-notice=lopd]')) return undefined;
        return { ...parseDefaultProps(element), textColor: 'default' };
    },
    render: paragraph,
    toExternalHTML(block) {
        const dom = document.createElement('div');
        addDefaultPropsExternalHTML(block.props, dom);
        dom.dataset.mailNotice = 'lopd';
        Object.assign(dom.style, noticeStyle);
        return { dom, contentDOM: dom };
    },
});

export const mailSchema = BlockNoteSchema.create().extend({
    blockSpecs: { signatureNotice: signatureNotice() },
});

export type MailEditor = typeof mailSchema.BlockNoteEditor;
