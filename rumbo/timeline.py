"""Render an offline, script-free report from the same verified forecast as the CLI."""
from collections import Counter
from datetime import date
from html import escape

from .schedule import _Calendar

_MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
_WEEK = 'Mon Tue Wed Thu Fri Sat Sun'.split()


def _day(iso, year=True):
    d = date.fromisoformat(iso)
    return f'{_MONTHS[d.month - 1]} {d.day}' + (f', {d.year:04d}' if year else '')


def _days(n, unit='day'):
    return f'{n:,} {unit}' + ('' if n == 1 else 's')


def _metrics(plan):
    finish = plan['finish']
    label = 'Planned finish' if 'slots' in plan else 'Earliest finish'
    pairs = [(_day(finish) if finish else 'No work left', label, ''),
             (_days(plan['workdays'], 'workday'), 'Duration', '')]
    if 'deadline' in plan:
        delta = plan['deadline_margin_workdays']
        pairs.append((_day(plan['deadline']), 'Deadline', ''))
        if delta is None:
            pairs.append(('—', 'Margin', ''))
        elif delta < 0:
            pairs.append((_days(-delta, 'workday') + ' late', 'Margin', 'late'))
        elif delta > 0:
            pairs.append((_days(delta, 'workday') + ' early', 'Margin', 'early'))
        else:
            pairs.append(('On time', 'Margin', ''))
    metrics = ''.join(f'<div><dt>{label}</dt><dd class="{kind}">{value}</dd></div>'
                      for value, label, kind in pairs)
    return f'<dl class="metrics">{metrics}</dl>'


def _ids(keys):
    return ', '.join(f'<code>{escape(key)}</code>' for key in keys)


def _view(schedule):
    if 'capacity' not in schedule:
        return schedule
    result = dict(schedule['capacity'], unlimited=schedule['finish'])
    if 'deadline' in schedule:
        result['deadline'] = schedule['deadline']
    return result


def _limits(plan):
    if 'slots' not in plan or not plan['finish']:
        return ''
    slots = _days(plan['slots'], 'slot')
    if plan['optimal']:
        message = 'This is the earliest finish under these estimates.'
    else:
        message = ('The earliest finish lies between ' + _day(plan['lower_bound_finish'])
                   + ' and ' + _day(plan['finish']) + '.')
    if plan.get('deadline_status') == 'unresolved':
        message += ' This plan is late. A different assignment might meet the deadline.'
    elif plan.get('deadline_status') == 'impossible':
        if 'compression' in plan:
            message += ' The current estimates miss the deadline.'
        elif 'deadline_options' in plan:
            message += ' The current assignment cannot meet the deadline.'
        else:
            message += ' The deadline is out of reach.'
    return (f'<p class="limits"><strong>{slots}</strong> · {message} '
            f'With no slot limit, the forecast ends {_day(plan["unlimited"])}.</p>')


def _comparison(plan, scenario, titles):
    future = _view(scenario['schedule'])
    days = plan['workdays'] - future['workdays']
    if not future['finish']:
        change = 'no work would remain'
    elif not days:
        change = 'the finish would stay ' + _day(future['finish'])
    else:
        direction = 'earlier' if days > 0 else 'later'
        change = (f"the plan would finish {_day(future['finish'])}, "
                  f"{_days(abs(days), 'workday')} {direction}")
    keys = scenario["assumed_ids"]
    show_titles = 'compression' in plan or ('deadline_options' in plan and 'slots' in plan)
    names = ', '.join(titles[k] for k in keys) if show_titles else _ids(keys)
    return f'<p class="note">If {names} were already accepted, {change}.</p>'


def _limited_view(options, titles):
    choices = options['choices']
    if options['status'] == 'out_of_reach':
        gap = _days(options['shortfall_workdays_at_least'], 'workday')
        message = (f'Even with every open task already accepted, the remaining work would finish '
                   f'at least {gap} late.')
    elif options['status'] == 'unresolved':
        message = 'No feasible option was found. Another assignment might still meet the deadline.'
    elif options['status'] == 'on_time':
        message = 'This assignment meets the deadline without any additional assumptions.'
    elif options['minimum_count'] is None:
        lower = options['count_lower_bound']
        upper = len(choices[0]['assume_ids'])
        message = (f"One option fits with {_days(upper, 'additional task')} already accepted. "
                   f'The smallest number is between {lower} and {upper}.')
    else:
        count = _days(options['minimum_count'], 'additional task')
        message = f'To meet the deadline, at least {count} would need to be accepted in advance.'
        if options['minimum_set_count'] is None:
            message += ' One smallest set is shown.'
        elif 1 < options['minimum_set_count'] <= len(choices):
            message += ' Any one of the sets below would work.'
        elif options['minimum_set_count'] > len(choices):
            message += f' Showing {len(choices)} of {options["minimum_set_count"]} equally small sets.'

    rows = []
    for option in choices:
        if not option['assume_ids']:
            continue
        names = ', '.join(titles[key] for key in option['assume_ids'])
        done = 'No work left' if not option['finish'] else 'Finish ' + _day(option['finish'])
        rows.append(f'<li><span>{names}</span><strong>{done}</strong></li>')
    alternatives = '<ol>' + ''.join(rows) + '</ol>' if rows else ''
    return ('<details class="options limited" open><summary>Deadline options</summary><p>' + message
            + '</p>' + alternatives + '<p>Only tasks open in the original plan are eligible. '
            'No decision is recorded.</p></details>')


_LIMITED_STYLE = """
.limited ol{list-style:none;padding:0;margin:0;font-size:.9em;counter-reset:choice}
.limited li{display:flex;align-items:baseline;gap:.7em;padding:.72em .65em;border-top:1px solid var(--rule)}
.limited li::before{counter-increment:choice;content:counter(choice,decimal-leading-zero);
  font:600 .95em ui-monospace,monospace;color:var(--muted)}
.limited li span{min-width:0;flex:1}
.limited strong{color:#0a6961}
@media(max-width:620px){
  .limited li{display:grid;grid-template-columns:auto minmax(0,1fr);row-gap:.24em}
  .limited strong{grid-column:2}
}
"""


def _options(plan, titles):
    options = plan.get('deadline_options')
    if not options:
        return ''
    if 'slots' in plan:
        return _limited_view(options, titles)
    if options['status'] == 'out_of_reach':
        path = ' → '.join(f'<code>{escape(key)}</code>' for key in options['limiting_path'])
        message = (f'Even if every open task were already accepted, {path} would still put the finish '
                   f'on {_day(options["earliest_finish"])}, '
                   f'{_days(options["shortfall_workdays"], "workday")} late.')
    elif options['required_ids']:
        finish = options['finish_with_required']
        effect = 'the plan would finish ' + _day(finish) if finish else 'no work would remain'
        message = (f'If {_ids(options["required_ids"])} were also accepted, {effect}. '
                   'Every one of these tasks is needed to meet the deadline under this model.')
    else:
        message = 'No additional assumptions are needed to meet the deadline.'
    return ('<details class="options"><summary>Deadline options</summary><p>' + message +
            ' This comparison considers only tasks open in the original snapshot. '
            'It records no decision.</p></details>')


def _compression(plan, titles):
    comparison = plan.get('compression')
    if not comparison:
        return ''
    scope = ('Slot assignments and task order stay fixed. A different order may change the answer.'
             if comparison['basis'] == 'fixed_slot_order' else 'Independent tasks may run in parallel.')
    if comparison['status'] == 'out_of_reach':
        shortfall = _days(comparison['shortfall_workdays'], 'workday')
        message = (f'Even at the shortest durations you supplied, the work would finish '
                   f'on {_day(comparison["earliest_finish"])}, {shortfall} late.')
    elif comparison['status'] == 'on_time':
        message = 'No shorter estimates are needed to meet the deadline.'
    else:
        amount = _days(comparison['minimum_reduction_workdays'], 'task-day')
        message = (f'Finishing by {_day(comparison["finish"])} requires saving at least '
                   f'{amount} in total. One possible revision is shown below.')
    rows = []
    for change in comparison['changes']:
        before, after = change['from_workdays'], change['to_workdays']
        rows.append(f'<li><span>{titles[change["id"]]}</span>'
                    f'<strong>{before:,} → {_days(after, "workday")}</strong></li>')
    changes = '<ol>' + ''.join(rows) + '</ol>' if rows else ''
    return ('<details class="options limited compression" open><summary>Keep every remaining task</summary>'
            f'<p>{message}</p>{changes}<p>{scope} The chart uses the original estimates.</p></details>')


def _position(n, total):
    # Even a one-day interval over the full supported calendar stays nonzero.
    return f'{100 * n / total:.7f}%'


def _axis(calendar, first, length):
    # Rendering size stays bounded even when the forecast spans millennia.
    count = length if length <= 6 else min(6, length // 2)
    offsets = [i * length // count for i in range(count + 1)]
    dates = [date.fromisoformat(calendar.iso(first + i)) for i in offsets[:-1]]
    end = date.fromisoformat(calendar.iso(first + length - 1))
    single_month = (dates[0].month, dates[0].year) == (end.month, end.year)
    ticks = []
    for d in dates:
        if single_month:
            label = f'{_WEEK[d.weekday()]} {d.day}'
        elif end.year - dates[0].year >= 2 and len({(v.year, v.month) for v in dates}) == count:
            label = f'{_MONTHS[d.month - 1]} {d.year:04d}'
        else:
            label = _day(d.isoformat(), end.year != dates[0].year)
        ticks.append(f'<time datetime="{d.isoformat()}">{label}</time>')
    columns = ' '.join(f'minmax(0,{b - a}fr)' for a, b in zip(offsets, offsets[1:]))
    lines = ','.join(f'linear-gradient(to right,transparent {x},#c6d6df {x} calc({x} + 1px),'
                     f'transparent calc({x} + 1px))'
                     for x in (_position(i, length) for i in offsets[1:-1]))
    return ''.join(ticks), f'--columns:{columns};--lines:{lines or "none"}'


def _task(row, title, first, length, calendar):
    start = calendar.through(date.fromisoformat(row['start']).toordinal()) - first
    width = row['workdays']
    dates = f'{_day(row["start"])} – {_day(row["finish"])} · {_days(width, "workday")}'
    if 'slot' in row:
        delay = row['delay_workdays']
        kind = 'Delayed' if delay else 'Scheduled'
        shift = (_days(delay, 'workday') + ' after the earliest unrestricted start'
                 if delay else 'Starts as early as in the unrestricted forecast')
        detail = f'Slot {row["slot"]} · {dates} · {shift}'
        value = f'<span class="a11y">Slot </span>{row["slot"]}<span class="a11y"> · {shift}</span>'
    else:
        slack = row['slack_workdays']
        kind = 'Flexible' if slack else 'Critical'
        detail = f"{kind} · {dates} · {_days(slack, 'workday')} of slack"
        value = f'{slack:,} d<span class="a11y"> of slack, {kind}</span>'
    space = row.get('slack_workdays', 0)
    style = (f'--start:{_position(start, length)};--width:{_position(width, length)};'
             f'--space:{_position(space, length)}')
    hatch = '<span class="hatch"></span>' if space else ''
    return f'''<details class="row">
<summary class="grid" title="{detail}">
<span class="task">{title}</span>
<span class="track" aria-hidden="true" style="{style}"><span class="bar {kind.lower()}"></span>{hatch}</span>
<span class="slack">{value}</span>
</summary>
<p class="detail"><code>{escape(row["id"])}</code> · {detail}</p></details>'''


def _chart(plan, titles, calendar, first, length):
    if not plan['tasks']:
        return '<p class="empty">No tasks remain in this forecast.</p>'
    ticks, style = _axis(calendar, first, length)
    marker = ''
    if 'deadline' in plan:
        index = calendar.through(date.fromisoformat(plan['deadline']).toordinal()) - first + 1
        if 0 <= index <= length:
            marker = ' marker'
            style += ';--deadline:' + _position(index, length)
    key = '<span class="deadline">Deadline</span>' if marker else ''
    if 'slots' in plan:
        column = 'Slot'
        legend = '<span class="scheduled">Earliest start</span><span class="delayed">Delayed start</span>'
        rows = sorted(plan['tasks'], key=lambda row: (row['slot'], row['start'], row['id']))
    else:
        column = 'Slack'
        legend = ('<span class="critical">Critical</span><span class="flexible">Flexible</span>'
                  '<span class="hatched">Slack</span>')
        rows = sorted(plan['tasks'], key=lambda row: (row['start'], row['slack_workdays'], row['id']))
    body = ''.join(_task(row, titles[row['id']], first, length, calendar) for row in rows)
    return f'''<div class="legend-head"><h2>Task timeline</h2>
<div class="legend">{legend}{key}</div></div>
<div class="chart{marker}" style="{style}">
<div class="grid axis" aria-hidden="true"><span>Task</span><div class="ticks">{ticks}</div><span>{column}</span></div>
{body}</div>
<p class="hint">Open a task for exact dates and duration.</p>'''


def _calendar_note(calendar, first, length, slots):
    days = [_day(date.fromordinal(d).isoformat()) for d in calendar.excluded
            if first <= calendar.through(d) < first + length - 1]
    parts = ['Weekdays only']
    if days:
        parts.append((days[0] if len(days) == 1 else _days(len(days))) + ' excluded')
    if slots:
        parts.append('Each task occupies one slot until it finishes')
    else:
        parts.append('Independent tasks run in parallel')
    return '<footer>' + ' · '.join(parts) + '</footer>'


def render(state, spec, impact):
    """Embed only project ID, contract revision, titles, IDs and planning data."""
    project = escape(state['project_id'])
    counts = Counter(t['title'] for t in state['tasks'])
    titles = {t['id']: '<bdi>' + escape(t['title']) + '</bdi>' +
              (' · ' + _ids([t['id']]) if counts[t['title']] > 1 else '') for t in state['tasks']}
    calendar = _Calendar(spec.get('days_off', []), spec.get('workweek', 5))
    first = calendar.through(date.fromisoformat(spec['start']).toordinal() - 1) + 1
    plan = _view(impact['schedule'])
    show_list = 'compression' in plan or ('slots' in plan and 'deadline_options' in plan)
    style = _STYLE + (_LIMITED_STYLE if show_list else '')
    length = plan['workdays']
    scenario = impact.get('scenario')
    controls = labels = note = ''
    views = [('current', plan)]
    if scenario:
        preview = _view(scenario['schedule'])
        length = max(length, preview['workdays'])
        views.append(('preview', preview))
        controls = '''<input class="a11y" type="radio" name="view" id="current" checked>
<input class="a11y" type="radio" name="view" id="preview">'''
        labels = '''<div class="choices"><label for="current">Current plan</label><label for="preview">Preview</label></div>'''
        note = _comparison(plan, scenario, titles)
    sections = []
    for name, forecast in views:
        chart = _chart(forecast, titles, calendar, first, length)
        sections.append(f'<section class="{name}" aria-label="{name.capitalize()} forecast">'
                        + _metrics(forecast) + _limits(forecast) + note + chart + _options(forecast, titles)
                        + _compression(forecast, titles) + '</section>')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Workday forecast · {project}</title><style>{style}</style></head>
<body><header><div><strong>Rumbo</strong><span>/</span><code>{project}</code></div>
<span>Revision {int(state["contract_revision"])} · Read-only</span></header>
<main>{controls}<div class="heading"><h1>Workday forecast</h1>{labels}</div>
{''.join(sections)}</main>{_calendar_note(calendar, first, length, plan.get("slots"))}</body></html>
'''


_STYLE = """
*{box-sizing:border-box}
:root{--ink:#0a1824;--muted:#50606f;--rule:#a8becb;--blue:#1265ed;--teal:#66b7ae;
  --hatch:repeating-linear-gradient(135deg,#f0f5f7 0 6px,#c2d3de 6px 8px)}
body{margin:0 auto;padding:0 clamp(16px,2.5vw,42px);max-width:1680px;
  background:#f9fcfd;color:var(--ink);font:clamp(16px,1.65vw,27px)/1.35 system-ui,sans-serif;
  overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
header,header div,.heading,.legend-head,.legend,.legend span,.choices{display:flex;align-items:center}
header,.heading,.legend-head{justify-content:space-between;flex-wrap:wrap;gap:.5em}
header{padding:.63em 0;color:var(--muted);border-bottom:2px solid var(--rule)}
header div{gap:.8em;min-width:0}
header strong{font-size:1.6em;font-weight:850;letter-spacing:-.04em;color:var(--ink)}
code{font:1em ui-monospace,monospace}
header code{color:var(--ink);font-size:1.1em}
.heading{padding:1.45em 0}
h1,h2{margin:0;letter-spacing:-.04em;line-height:1.15;font-weight:820}
h1{font-size:2.5em}
h2{font-size:1.75em}
.a11y{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden;white-space:nowrap}
.choices{border:1px solid #879fad;border-radius:.28em}
label{padding:.45em 1.05em;cursor:pointer;text-align:center;border-radius:.24em;font-weight:550}
label:hover,summary:hover{background:#eaf2f6}
#current:checked~.heading [for=current],#preview:checked~.heading [for=preview]{background:#142634;color:white}
#current:focus-visible~.heading [for=current],#preview:focus-visible~.heading [for=preview],
summary:focus-visible{outline:3px solid #1163cd;outline-offset:3px}
.preview,#preview:checked~.current{display:none}
#preview:checked~.preview{display:block}
.metrics{display:grid;grid-auto-columns:1fr;grid-auto-flow:column;margin:0;
  border-block:1px solid var(--rule);padding:.7em 0}
.metrics div{padding:0 .3em;display:flex;flex-direction:column-reverse;justify-content:flex-end;gap:.16em}
.metrics div+div{border-left:1px solid var(--rule);padding-left:1.2em}
dt,footer{color:var(--muted)}
dd{margin:0;font-size:1.52em;font-weight:775;line-height:1.2;letter-spacing:-.03em}
.late{color:#ae3b24}
.early{color:#0a6961}
.note{margin:1em 0 0;color:#0b3a8a;background:#e0efff;border-radius:.27em;
  border-left:.33em solid var(--blue);padding:.57em .85em}
.legend-head{padding:1.45em 0 1.12em}
.legend{font-size:.92em;gap:1.55em}
.legend span{gap:.65em}
.legend span::before{content:"";height:1em;width:2.18em;border-radius:.21em}
.legend span.deadline::before{width:0;border-left:.14em dashed #c97505;border-radius:0}
.hint{font-size:.83em;color:var(--muted);margin:.7em 0 0}
.legend .scheduled::before,.bar.scheduled,.legend .critical::before,.bar.critical{background:var(--blue)}
.legend .delayed::before,.bar.delayed{background:#237971}
.limits{font-size:.94em;margin:1em 0 0}
.legend .flexible::before,.bar.flexible{background:var(--teal)}
.legend .hatched::before,.hatch{background:var(--hatch);box-shadow:inset 0 0 0 1px #ccdce5}
.chart{border-top:1px solid var(--rule);font-size:.96em}
.grid{display:grid;grid-template-columns:25.7% minmax(0,1fr) 10.5%;text-align:center;align-items:center}
.grid>span{padding:.57em .45em}
.grid>span:first-child{text-align:left}
.axis,.row{border-bottom:1px solid var(--rule)}
.axis{font-weight:700}
.ticks,.track{border-inline:1px solid var(--rule);align-self:stretch}
.ticks{display:grid;grid-template-columns:var(--columns);align-items:stretch}
time{display:grid;place-items:center;line-height:1.15;padding:.26em .1em}
time+time{border-left:1px solid #c6d6df}
summary{cursor:pointer}
summary.grid{list-style:none}
summary.grid::-webkit-details-marker{display:none}
summary:hover .task,.row[open] .task{text-decoration:underline;text-underline-offset:.15em}
.track{position:relative;min-height:2.4em;background-image:var(--lines)}
.bar,.hatch{position:absolute;top:50%;transform:translateY(-50%);height:1.35em;border-radius:.25em}
.bar{--pad:min(.3em,var(--width) / 8);left:calc(var(--start) + var(--pad));
  width:calc(var(--width) - 2 * var(--pad));min-width:1px}
.hatch{--pad:min(.3em,var(--space) / 8);left:calc(var(--start) + var(--width) + var(--pad));
  width:calc(var(--space) - 2 * var(--pad))}
.marker .track::after{content:"";position:absolute;top:0;bottom:0;left:var(--deadline);
  border-left:.13em dashed #e28b09;transform:translateX(-50%)}
.detail,.options p{font-size:.9em;margin:0;padding:.65em;background:#eef5f8}
.options{margin-top:1em}
.options summary{font-weight:700;padding:.4em}
.empty{padding:1em 0}
footer{font-size:.92em;padding:1em 0 1.5em}
@media (max-width:900px){
  .metrics div+div{padding-left:.58em}dd{font-size:1.35em}.legend{gap:1em}
  .legend span{gap:.4em}.legend span::before{width:1.4em}
}
@media (max-width:740px){
  header{font-size:.87em}header div{gap:.5em}header code{font-size:1em}
  .heading{padding:1.3em 0 .95em;gap:.85em}h1{font-size:clamp(1.9em,7vw,2.45em)}
  .choices{width:100%}label{flex:1;padding:.67em .3em}
  .metrics{grid-template-columns:repeat(2,minmax(0,1fr));grid-auto-flow:row;row-gap:1em}
  .metrics div,.metrics div+div{padding:0 .24em}
  .metrics div:nth-child(odd){border:0}.metrics div:nth-child(even){padding-left:.48em}
  dd{font-size:clamp(1.04em,4.6vw,1.5em)}dt{font-size:.87em}
  .legend-head{padding:1.2em 0 .85em;gap:.75em}h2{font-size:1.5em}
  .legend{font-size:.84em;flex-wrap:wrap;gap:.6em 1em}
  .legend span{gap:.28em}.legend span:not(.deadline)::before{width:1em}
  .grid{grid-template-columns:1fr auto}
  .grid>span{padding:.5em .2em}
  .ticks,.track{grid-column:1/-1;grid-row:2}
  .ticks{font-size:.83em;border-top:1px solid #c6d6df}
  .track{min-height:1.9em}.bar,.hatch{height:1.1em}
  .slack{white-space:nowrap}
}
@media print{
  body{font-size:11pt;padding:0;background:white;print-color-adjust:exact;-webkit-print-color-adjust:exact}
  .choices label{display:none}
  #current:checked~.heading [for=current],#preview:checked~.heading [for=preview]{display:block}
  .row,.note,.metrics{break-inside:avoid}
}
"""
