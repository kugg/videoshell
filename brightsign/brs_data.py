"""Compile an external ticket pack and layout pool into legacy BrightScript.

The caller supplies the game engine. Its BuildPacks() and BuildPlans() calls
must use the generated data format. No game text or engine code lives here.
"""

import re
import unicodedata

MARKER = "' BEGIN GENERATED DATA"


def quote(value):
    if not isinstance(value, str):
        raise ValueError('ticket text must be a string')
    value = value.replace('“', '"').replace('”', '"').replace('’', "'")
    value = value.replace('—', '-').replace('–', '-').replace('…', '...')
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()
    value = re.sub(r'[\x00-\x1f\x7f]+', ' ', value)
    return '"' + value.replace('"', '""') + '"'


def validated(content, plans):
    if not isinstance(content, dict) or not isinstance(plans, dict):
        raise ValueError('content and plans must be JSON objects')
    tickets = content.get('tickets')
    layouts = plans.get('layouts')
    if not isinstance(tickets, list) or not tickets or not isinstance(layouts, list) or not layouts:
        raise ValueError('content needs tickets and plans need layouts')
    if not all(isinstance(t, dict) and type(t.get('id')) is int for t in tickets):
        raise ValueError('every ticket needs an integer id')
    tickets = sorted(tickets, key=lambda ticket: ticket['id'])
    ids = [t['id'] for t in tickets]
    if ids != list(range(1, len(ids) + 1)):
        raise ValueError('ticket ids must be contiguous from 1')
    if any(type(t.get('source_id', t['id'])) is not int for t in tickets):
        raise ValueError('source_id must be an integer')
    first = layouts[0]
    if not isinstance(first, list) or len(first) != 4:
        raise ValueError('the HD120 engine needs four round groups per layout')
    lengths = [len(group) if isinstance(group, list) else 0 for group in first]
    if min(lengths) < 1 or sum(lengths) != len(tickets):
        raise ValueError('round sizes must cover every ticket exactly once')
    for index, layout in enumerate(layouts):
        if (not isinstance(layout, list) or len(layout) != 4 or
                [len(group) if isinstance(group, list) else 0 for group in layout] != lengths or
                any(type(item) is not int for group in layout for item in group) or
                sorted(item for group in layout for item in group) != ids):
            raise ValueError(f'layout {index} must be a permutation of all ticket ids')
    for ticket in tickets:
        for field in ('title', 'question'):
            quote(ticket.get(field))
        if type(ticket.get('power_question', False)) is not bool:
            raise ValueError(f'ticket {ticket["id"]}: power_question must be boolean')
        multiplier = ticket.get('power_multiplier', 2)
        if ticket.get('power_question') and (type(multiplier) is not int or multiplier != 2):
            raise ValueError(f'ticket {ticket["id"]}: this engine supports a 2x power question')
        for branch in ('yes', 'no'):
            outcome = ticket.get(branch)
            if not isinstance(outcome, dict):
                raise ValueError(f'ticket {ticket["id"]}: missing {branch} branch')
            for item in (outcome, outcome.get('delayed_consequence')):
                if item is None:
                    continue
                if not isinstance(item, dict):
                    raise ValueError(f'ticket {ticket["id"]}: delayed consequence must be an object')
                if type(item.get('company_value_delta_millions')) is not int:
                    raise ValueError(f'ticket {ticket["id"]}: monetary delta must be an integer')
                quote(item.get('outcome'))
    return tickets, layouts, lengths


def compile_brs(engine, content, plans):
    tickets, layouts, lengths = validated(content, plans)
    if engine.count(MARKER) > 1:
        raise ValueError('engine has multiple generated-data markers')
    base = engine.split(MARKER)[0]
    if not re.search(r'\bBuildPacks\(\)', base) or not re.search(r'\bBuildPlans\(\)', base):
        raise ValueError('engine must call BuildPacks() and BuildPlans()')
    if not base.endswith('\n'):
        base += '\n'

    lines = [MARKER, 'Function BuildPacks() As Object', '    packs = []']
    at = 0
    for length in lengths:
        lines.append('    p = []')
        for ticket in tickets[at : at + length]:
            lines.append('    t = {}')
            lines.append(f'    t.id = {ticket["id"]} : t.sourceId = {ticket.get("source_id", ticket["id"])}')
            lines.append(f'    t.title = {quote(ticket["title"])}')
            lines.append(f'    t.question = {quote(ticket["question"])}')
            lines.append(f'    t.power = {"true" if ticket.get("power_question") else "false"}')
            for branch in ('yes', 'no'):
                outcome = ticket[branch]
                later = outcome.get('delayed_consequence')
                fields = [f'delta: {outcome["company_value_delta_millions"]}',
                          f'outcome: {quote(outcome["outcome"])}',
                          f'laterDelta: {later["company_value_delta_millions"] if later else 0}',
                          f'laterOutcome: {quote(later["outcome"] if later else "")}']
                lines.append(f'    t.{branch} = {{ ' + ', '.join(fields) + ' }')
            lines.append('    p.Push(t)')
        lines.append('    packs.Push(p)')
        at += length
    lines += ['    return packs', 'End Function', '', 'Function BuildPlans() As Object', '    plans = []']
    for layout in layouts:
        lines.append('    layout = []')
        for round_ids in layout:
            lines.append('    layout.Push([' + ','.join(map(str, round_ids)) + '])')
        lines.append('    plans.Push(layout)')
    lines += ['    return plans', 'End Function', "' END GENERATED DATA", '']
    return base + '\n'.join(lines)
