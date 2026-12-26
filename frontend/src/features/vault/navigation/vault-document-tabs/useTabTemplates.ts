import { useEffect, useState } from 'react';
import { fetchVaultPagesByTable } from '../../../../shared/api/vaults';

interface TemplateList {
    tableId: string;
    items: { id: string; title: string; isDefault: boolean }[];
    selected: string | null;
    error: boolean;
}

export function useTabTemplates(initialTable: string | null) {
    const [tableId, setTableId] = useState(initialTable);
    const [list, setList] = useState<TemplateList | null>(null);
    const [attempt, setAttempt] = useState(0);
    useEffect(() => {
        if (!tableId) return;
        const controller = new AbortController();
        const { signal } = controller;
        void fetchVaultPagesByTable(tableId, { include_templates: true }, signal).then(rows => {
            if (signal.aborted) return;
            const items = rows.filter(row => row.metadata.is_template).map(row => ({
                id: row.id, title: row.title, isDefault: Boolean(row.metadata.is_default_template),
            }));
            setList({ tableId, items, selected: items.find(item => item.isDefault)?.id ?? null, error: false });
        }).catch(() => {
            if (!signal.aborted) setList({ tableId, items: [], selected: null, error: true });
        });
        return () => { controller.abort(); };
    }, [tableId, attempt]);

    const current = list?.tableId === tableId ? list : null;
    return {
        tableId,
        changeTable: (id: string) => {
            if (id === tableId) return;
            setList(null);
            setTableId(id);
        },
        items: current?.items ?? [],
        ready: Boolean(current && !current.error),
        error: current?.error,
        selected: current?.selected ?? null,
        select: (selected: string | null) => {
            if (current) setList({ ...current, selected });
        },
        retry: () => {
            setList(null);
            setAttempt(value => value + 1);
        },
    };
}
