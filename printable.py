"""Printable, escaped feasibility report built from the approved assessment."""
from html import escape


def present(value):
    if value is None:
        return 'Unavailable'
    if isinstance(value, dict):
        return '<dl>' + ''.join(
            f'<dt>{escape(str(key).replace("_", " ").capitalize())}</dt><dd>{present(item)}</dd>'
            for key, item in value.items()
        ) + '</dl>'
    if isinstance(value, list):
        return '<ul>' + ''.join(f'<li>{present(item)}</li>' for item in value) + '</ul>' if value else 'None recorded'
    if isinstance(value, float):
        return escape(f'{value:,.8g}')
    return escape(str(value))


def render_report(report):
    sections = ''.join(
        f'<section><h2>{escape(key.replace("_", " ").capitalize())}</h2>{present(value)}</section>'
        for key, value in report.items() if key != 'project'
    )
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Feasibility assessment</title>'
            '<style>body{font:16px system-ui;max-width:860px;margin:2rem auto;padding:0 1rem;'
            'color:#172734}dt{font-weight:600}dd{margin:0 0 .45rem 1rem}section{border-top:'
            '1px solid #b5c3c8;overflow-wrap:anywhere}@media print{h2{break-after:avoid}}</style>'
            f'<h1>{escape(str(report["project"]))}</h1><p>FeasibilityAI Oman · Preliminary assessment</p>'
            f'{sections}</html>')
