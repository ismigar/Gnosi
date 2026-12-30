import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Plus, Trash2 } from 'lucide-react';

import {
    type ContactFieldKey,
    type ContactFieldItem,
    type ContactMultiField,
} from './contactFormModel';
import { inputStyle, sectionTitleStyle, selectStyle } from './contactFormStyles';

interface FieldLabelOption {
    readonly label: string;
    readonly value: string;
}

export interface ContactMultiFieldSectionProps {
    readonly field: ContactMultiField;
    readonly icon: ReactNode;
    readonly inputType?: string;
    readonly items: readonly ContactFieldItem[];
    readonly labels: readonly FieldLabelOption[];
    readonly onAdd: (field: ContactMultiField) => void;
    readonly onChange: (
        field: ContactMultiField,
        index: number,
        key: ContactFieldKey,
        value: string,
    ) => void;
    readonly onRemove: (field: ContactMultiField, index: number) => void;
    readonly placeholder: string;
    readonly title: string;
}

export function ContactMultiFieldSection({
    field,
    icon,
    inputType = 'text',
    items,
    labels,
    onAdd,
    onChange,
    onRemove,
    placeholder,
    title,
}: ContactMultiFieldSectionProps) {
    const { t } = useTranslation();
    return (
        <div className="border-t border-[var(--border-primary)] pt-3">
            <div style={sectionTitleStyle}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    {icon} {title}
                </span>
                <button
                    type="button"
                    onClick={() => {
                        onAdd(field);
                    }}
                    className="gnosi-button gnosi-button--secondary"
                >
                    <Plus size={12} /> {t('common.btn.add', "Add")}
                </button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {items.map((item, index) => (
                    <div key={index} style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' }}>
                        <select aria-label={title}
                            value={item.label}
                            onChange={(event) => {
                                onChange(field, index, 'label', event.target.value);
                            }}
                            style={{ ...selectStyle, marginTop: 0 }}
                        >
                            {labels.map((option) => (
                                <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                        </select>
                        {item.label === 'other' && (
                            <input
                                type="text"
                                value={item.customLabel || ''}
                                onChange={(event) => {
                                    onChange(field, index, 'customLabel', event.target.value);
                                }}
                                placeholder={t('contacts.label_custom_placeholder', "Specify...")}
                                style={{ ...inputStyle, marginTop: 0, width: '120px', flex: 'none' }}
                            />
                        )}
                        <input
                            type={inputType} aria-label={title}
                            value={item.value}
                            onChange={(event) => {
                                onChange(field, index, 'value', event.target.value);
                            }}
                            placeholder={placeholder}
                            style={{ ...inputStyle, marginTop: 0, flex: 1, minWidth: '150px' }}
                            required={index === 0 && field === 'emails'}
                        />
                        {items.length > 1 && (
                            <button
                                type="button"
                                onClick={() => {
                                    onRemove(field, index);
                                }}
                                aria-label={t('common.btn.delete', 'Delete') + ' · ' + title}
                                className="gnosi-icon-button"
                            >
                                <Trash2 size={16} />
                            </button>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
}
