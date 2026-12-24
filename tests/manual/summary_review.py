"""Audit the summary and the thesis together against their original evidence."""

from local_editor import AUDIT, request


def summary_request(edition):
    used = {s["finding"] for s in edition["answer"]["support"]}
    return request(
        AUDIT,
        [[i, c["quote"]] for i, c in enumerate(edition["findings"], 1) if i in used],
        edition["answer"]["summary"],
    )
