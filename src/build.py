#!/usr/bin/env python3
"""Generate index.html for the BizLibrary SCIM API v1.2 docs portal from the live OpenAPI JSON."""
import json, html, re

spec = json.load(open('scim-api-v1.2-openapi.json'))
C = spec['components']
E = html.escape
METHODS = ('get', 'post', 'put', 'patch', 'delete')
BT = chr(96)

def resolve(o):
    while isinstance(o, dict) and '$ref' in o:
        cur = spec
        for part in o['$ref'].lstrip('#/').split('/'):
            cur = cur[part]
        o = cur
    return o

def refname(o):
    if isinstance(o, dict) and '$ref' in o:
        return o['$ref'].split('/')[-1]
    return None

def inline_md(t):
    t = E(t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(BT + r'([^' + BT + r']+)' + BT, r'<code>\1</code>', t)
    return t

def md(text):
    if not text:
        return ''
    text = text.replace('<details>', '\n<details>\n').replace('</details>', '\n</details>\n')
    text = re.sub(r'<summary>(.*?)</summary>', lambda m: '\n<summary>' + m.group(1) + '</summary>\n', text, flags=re.S)
    out, in_list = [], False
    def close_list():
        nonlocal in_list
        if in_list:
            out.append('</ul>'); in_list = False
    for raw in text.split('\n'):
        line = raw.strip()
        if not line:
            continue
        if line == '<details>':
            close_list(); out.append('<details class="spec-details">'); continue
        if line == '</details>':
            close_list(); out.append('</details>'); continue
        m = re.match(r'<summary>(.*)</summary>', line)
        if m:
            out.append('<summary>' + inline_md(m.group(1)) + '</summary>'); continue
        if line == '---':
            close_list(); continue
        m = re.match(r'(#{1,4})\s+(.*)', line)
        if m:
            close_list(); out.append('<p class="md-h">' + inline_md(m.group(2)) + '</p>'); continue
        if line.startswith('- '):
            if not in_list:
                out.append('<ul>'); in_list = True
            out.append('<li>' + inline_md(line[2:]) + '</li>'); continue
        close_list(); out.append('<p>' + inline_md(line) + '</p>')
    close_list()
    return '\n'.join(out)

def plain(text):
    t = re.sub(r'<[^>]+>', ' ', text or '')
    t = re.sub(r'[#*' + BT + r']+', '', t)
    return re.sub(r'\s+', ' ', t).strip()

def schema_refs(s):
    names = []
    def walk(x):
        if isinstance(x, dict):
            n = refname(x)
            if n: names.append(n)
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(s)
    return names

def type_label(s):
    if not isinstance(s, dict):
        return ''
    n = refname(s)
    if n: return n
    for k in ('oneOf', 'anyOf'):
        if k in s:
            return ' | '.join(type_label(x) for x in s[k])
    t = s.get('type', 'object')
    if t == 'array':
        it = s.get('items', {})
        inner = type_label(it) if it else 'object'
        if not it or (isinstance(it, dict) and 'properties' in it and 'type' not in it):
            inner = 'object'
        return inner + '[]'
    return t

def field_rows(s, prefix='', depth=0):
    rows = []
    if not isinstance(s, dict):
        return rows
    for k in ('oneOf', 'anyOf'):
        if k in s:
            for sub in s[k]:
                rows += field_rows(resolve(sub), prefix, depth)
            return rows
    if refname(s):
        s = resolve(s)
    if s.get('type') == 'array':
        return field_rows(s.get('items', {}), prefix, depth)
    props = s.get('properties', {})
    req = set(s.get('required', []) or [])
    for name, p in props.items():
        full = prefix + name
        desc = p.get('description') or ''
        ex = p.get('example')
        if ex is None and isinstance(p.get('items'), dict):
            ex = p['items'].get('example')
        rows.append({'name': full, 'depth': depth, 'type': type_label(p), 'required': name in req,
                     'desc': desc, 'example': ex, 'enum': p.get('enum')})
        target = p
        if p.get('type') == 'array':
            target = p.get('items', {})
        if isinstance(target, dict) and target.get('properties'):
            rows += field_rows(target, full + '.', depth + 1)
    return rows

def render_fields(rows, open_default=False, title='Schema fields'):
    if not rows:
        return ''
    body = []
    for r in rows:
        pad = 12 + r['depth'] * 18
        req = ' <span class="req">required</span>' if r['required'] else ''
        extra = ''
        if r['desc']:
            extra = E(r['desc'])
        elif r['example'] not in (None, ''):
            extra = '<span class="ex">' + E(str(r['example']) if not isinstance(r['example'], (dict, list)) else json.dumps(r['example'])) + '</span>'
        if r['enum']:
            extra += ' <span class="enum">' + ', '.join('<code>' + E(str(x)) + '</code>' for x in r['enum']) + '</span>'
        body.append(f'<tr><td class="fname" style="padding-left:{pad}px"><code>{E(r["name"])}</code>{req}</td><td class="ftype">{E(r["type"])}</td><td class="fdesc">{extra}</td></tr>')
    return (f'<details class="fields"{" open" if open_default else ""}><summary>{E(title)} <span class="count">{len(rows)}</span></summary>'
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Field</th><th>Type</th><th>Description / example</th></tr></thead><tbody>'
            + ''.join(body) + '</tbody></table></div></details>')

def slug(method, path):
    s = path.replace('{', '').replace('}', '').replace('.', '')
    s = re.sub(r'[^a-zA-Z0-9]+', '-', s).strip('-').lower()
    return method + '-' + s

ops = []
for path, item in spec['paths'].items():
    for m in METHODS:
        if m not in item:
            continue
        o = item[m]
        tag = (o.get('tags') or ['Other'])[0]
        params = []
        for p in item.get('parameters', []) + o.get('parameters', []):
            pr = resolve(p)
            sch = pr.get('schema', {})
            sref = refname(sch)
            rs = resolve(sch)
            enum = rs.get('enum') if isinstance(rs, dict) else None
            params.append({'name': pr.get('name'), 'in': pr.get('in'), 'required': bool(pr.get('required')),
                           'type': rs.get('type', 'string') if isinstance(rs, dict) else 'string',
                           'desc': pr.get('description', ''), 'enum': enum, 'schemaRef': sref})
        # stable order: billing_id, resource_type, id
        order = {'billing_id': 0, 'resource_type': 1, 'id': 2}
        params.sort(key=lambda p: order.get(p['name'], 9))
        rb = None
        if 'requestBody' in o:
            b = resolve(o['requestBody'])
            content = b.get('content', {})
            ctype = next(iter(content), None)
            media = content.get(ctype, {}) if ctype else {}
            sch = media.get('schema', {})
            examples = []
            for ename, ex in (media.get('examples') or {}).items():
                exr = resolve(ex)
                examples.append({'name': ename, 'value': exr.get('value')})
            rb = {'description': b.get('description', ''), 'required': bool(b.get('required')), 'contentType': ctype,
                  'schemaNames': schema_refs(sch), 'schema': sch, 'examples': examples}
        responses = []
        for code, r in o.get('responses', {}).items():
            rr = resolve(r)
            content = rr.get('content', {})
            ctype = next(iter(content), None)
            media = content.get(ctype, {}) if ctype else {}
            examples = []
            for ename, ex in (media.get('examples') or {}).items():
                exr = resolve(ex)
                examples.append({'name': ename, 'value': exr.get('value')})
            responses.append({'code': code, 'description': rr.get('description', ''), 'contentType': ctype,
                              'schemaNames': schema_refs(media.get('schema', {})), 'schema': media.get('schema', {}), 'examples': examples})
        oauth = '/oauth/' in path
        desc = o.get('description', '')
        ops.append({'id': slug(m, path), 'method': m.upper(), 'path': path, 'tag': tag, 'oauth': oauth,
                    'summary': plain(desc),
                    'description': desc, 'params': params, 'requestBody': rb, 'responses': responses,
                    'security': o.get('security', [])})

op_count = len(ops)
schema_names = list(C['schemas'].keys())

TAG_LABEL = {'SCIM Representation': 'Discovery · x-api-key', 'SCIM': 'Resources · x-api-key',
             'OAuth Representation': 'Discovery · OAuth', 'OAuth': 'Resources · OAuth'}
TAG_ORDER = [t['name'] for t in spec.get('tags', [])]
tag_desc = {t['name']: t.get('description', '') for t in spec.get('tags', [])}
def tagid(tag):
    return re.sub(r'[^a-z0-9]+', '-', tag.lower()).strip('-')

side = []
side.append('<div class="side-group"><a class="side-link plain" href="#overview">Overview</a><a class="side-link plain" href="#authentication">Authentication</a><a class="side-link plain" href="#resources">Supported resources</a></div>')
for tag in TAG_ORDER:
    group = [o for o in ops if o['tag'] == tag]
    if not group: continue
    gid = 'grp-' + tagid(tag)
    side.append(f'<div class="side-group" data-group><button type="button" class="side-head" aria-expanded="true" aria-controls="{gid}"><span>{E(tag)}</span><small>{E(TAG_LABEL.get(tag, ""))}</small><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg></button><div class="side-items" id="{gid}">')
    for o in group:
        short = o['path'].replace('/{billing_id}/scim/v2', '')
        side.append(f'<a class="side-link" href="#{o["id"]}" data-op="{o["id"]}" data-search="{E((o["method"] + " " + o["path"] + " " + o["summary"] + " " + tag).lower())}"><span class="m m-{o["method"].lower()}">{o["method"]}</span><span class="sp">{E(short)}</span></a>')
    side.append('</div></div>')
side.append('<div class="side-group" data-group><div class="side-head static"><span>Data Models</span><small>Schemas</small></div><div class="side-items">')
for n in schema_names:
    side.append(f'<a class="side-link" href="#schema-{E(n)}" data-search="{E(("schema model " + n).lower())}"><span class="m m-model">OBJ</span><span class="sp">{E(n)}</span></a>')
side.append('</div></div>')

def param_table(params):
    if not params:
        return ''
    rows = []
    for p in params:
        enum = ''
        if p['enum']:
            enum = '<div class="enum">Allowed: ' + ', '.join('<code>' + E(str(x)) + '</code>' for x in p['enum']) + '</div>'
        req = '<span class="req">required</span>' if p['required'] else '<span class="opt">optional</span>'
        rows.append(f'<tr><td class="fname"><code>{E(p["name"])}</code> {req}</td><td class="ftype">{E(p["in"])} · {E(p["type"])}</td><td class="fdesc">{E(p["desc"])}{enum}</td></tr>')
    return '<h4 class="sub">Parameters</h4><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Name</th><th>In · Type</th><th>Description</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'

def code_block(obj):
    return f'<pre class="json"><code>{E(json.dumps(obj, indent=2, ensure_ascii=False))}</code></pre>'

def builder(o):
    inputs = []
    defaults = {'billing_id': 'YOUR_BILLING_ID', 'id': 'YOUR_SYNC_GUID'}
    for p in o['params']:
        if p['enum']:
            opts = ''.join(f'<option value="{E(x)}">{E(x)}</option>' for x in p['enum'])
            inputs.append(f'<label><span>{E(p["name"])}</span><select data-param="{E(p["name"])}">{opts}</select></label>')
        else:
            inputs.append(f'<label><span>{E(p["name"])}</span><input type="text" data-param="{E(p["name"])}" value="{E(defaults.get(p["name"], ""))}" spellcheck="false" autocomplete="off"></label>')
    body_sel = ''
    filt = ''
    if o['requestBody'] and o['requestBody']['examples']:
        exs = o['requestBody']['examples']
        if len(exs) > 1:
            opts = ''.join(f'<option value="{i}" data-exname="{E(x["name"].lower())}">{E(x["name"])}</option>' for i, x in enumerate(exs))
            body_sel = f'<label><span>Body example</span><select data-bodyex>{opts}</select></label>'
        if any(isinstance(x['value'], dict) and 'filter' in x['value'] for x in exs):
            filt = '<label class="wide"><span>filter (overrides body filter)</span><input type="text" data-filter value="" placeholder="Leave blank to use the example filter" spellcheck="false" autocomplete="off"></label>'
    return (f'<div class="builder" data-builder="{o["id"]}"><div class="builder-head"><span class="builder-title">Try request builder</span><span class="builder-note">Client-side preview only · no request is sent</span></div>'
            f'<div class="builder-grid">{"".join(inputs)}{body_sel}{filt}</div>'
            f'<div class="builder-url"><span class="m m-{o["method"].lower()}">{o["method"]}</span><code data-url></code><button type="button" class="copy sm" data-copy-url>Copy URL</button></div></div>')

cards = []
for tag in TAG_ORDER:
    group = [o for o in ops if o['tag'] == tag]
    if not group: continue
    cards.append(f'<div class="tag-head" id="tag-{tagid(tag)}"><span class="eyebrow">{E(TAG_LABEL.get(tag, ""))}</span><h2>{E(tag)}</h2><div class="tag-desc">{md(tag_desc.get(tag, ""))}</div></div>')
    for o in group:
        auth_badge = '<span class="auth-badge oauth">Authorization: Bearer</span>' if o['oauth'] else '<span class="auth-badge">x-api-key</span>'
        parts = [f'<article class="op" id="{o["id"]}" data-op="{o["id"]}" data-auth="{"oauth" if o["oauth"] else "apikey"}">',
                 f'<div class="op-top"><span class="m m-{o["method"].lower()} lg">{o["method"]}</span><code class="op-path">{E(o["path"])}</code><a class="anchor" href="#{o["id"]}" aria-label="Link to this endpoint">#</a></div>',
                 f'<div class="op-meta"><span class="tag-pill">{E(tag)}</span>{auth_badge}</div>']
        if o['summary']:
            parts.append(f'<h3 class="op-title">{E(o["summary"])}</h3>')
        rb = o['requestBody']
        parts.append(param_table(o['params']))
        if rb:
            parts.append('<h4 class="sub">Request body' + (' <span class="req">required</span>' if rb['required'] else '') + f' <span class="ctype">{E(rb["contentType"] or "")}</span></h4>')
            if rb['description']:
                parts.append(f'<div class="op-desc">{md(rb["description"])}</div>')
            if rb['examples']:
                if len(rb['examples']) > 1:
                    tabs = ''.join(f'<button type="button" class="tab{" on" if i == 0 else ""}" data-extab="{i}">{E(x["name"])}</button>' for i, x in enumerate(rb['examples']))
                    parts.append(f'<div class="extabs" data-exgroup>{tabs}</div>')
                for i, x in enumerate(rb['examples']):
                    parts.append(f'<div class="expane{"" if i == 0 else " hide"}" data-expane="{i}">{code_block(x["value"])}</div>')
            for sn in rb['schemaNames']:
                parts.append(render_fields(field_rows(C['schemas'][sn]), False, f'{sn} fields'))
        parts.append(builder(o))
        if o['responses']:
            parts.append('<h4 class="sub">Responses</h4>')
            tabs = ''.join(f'<button type="button" class="tab{" on" if i == 0 else ""}" data-restab="{i}"><span class="dot"></span>{E(r["code"])}</button>' for i, r in enumerate(o['responses']))
            parts.append(f'<div class="extabs resp" data-resgroup>{tabs}</div>')
            for i, r in enumerate(o['responses']):
                rp = [f'<div class="respane{"" if i == 0 else " hide"}" data-respane="{i}"><p class="rdesc"><b>{E(r["code"])}</b> {E(r["description"])}' + (f' <span class="ctype">{E(r["contentType"])}</span>' if r['contentType'] else '') + '</p>']
                if r['schemaNames']:
                    rp.append('<p class="schema-line">Schema: ' + ' <span class="or">or</span> '.join(f'<a href="#schema-{E(n)}"><code>{E(n)}</code></a>' for n in r['schemaNames']) + '</p>')
                if r['examples']:
                    if len(r['examples']) > 1:
                        rp.append('<div class="extabs" data-exgroup>' + ''.join(f'<button type="button" class="tab{" on" if j == 0 else ""}" data-extab="{j}">{E(x["name"])}</button>' for j, x in enumerate(r['examples'])) + '</div>')
                    for j, x in enumerate(r['examples']):
                        rp.append(f'<div class="expane{"" if j == 0 else " hide"}" data-expane="{j}">{code_block(x["value"])}</div>')
                    rp.append('<p class="exnote">Response examples are reproduced exactly as published in the live OpenAPI spec; field values there describe each attribute.</p>')
                for n in r['schemaNames']:
                    rp.append(render_fields(field_rows(C['schemas'][n]), False, f'{n} fields'))
                rp.append('</div>')
                parts.append(''.join(rp))
        parts.append('</article>')
        cards.append('\n'.join(parts))

sch_html = []
for n in schema_names:
    s = C['schemas'][n]
    meta = []
    if s.get('type'): meta.append(s['type'])
    if s.get('enum'): meta.append('enum: ' + ', '.join(s['enum']))
    if s.get('required'): meta.append('required: ' + ', '.join(s['required']))
    sch_html.append(f'<article class="op schema-card" id="schema-{E(n)}"><div class="op-top"><span class="m m-model lg">SCHEMA</span><code class="op-path">{E(n)}</code><a class="anchor" href="#schema-{E(n)}" aria-label="Link to this schema">#</a></div><p class="schema-meta">{E(" · ".join(meta))}</p>')
    rows = field_rows(s)
    if rows:
        sch_html.append(render_fields(rows, True, f'{n} fields'))
    elif s.get('enum'):
        sch_html.append('<p>Allowed values: ' + ', '.join('<code>' + E(x) + '</code>' for x in s['enum']) + '</p>')
    sch_html.append('</article>')

client = {'baseUrl': spec['servers'][0]['url'], 'ops': [{
    'id': o['id'], 'method': o['method'], 'path': o['path'], 'oauth': o['oauth'], 'tag': o['tag'], 'summary': o['summary'],
    'params': [{'name': p['name'], 'enum': p['enum']} for p in o['params']],
    'bodyExamples': (o['requestBody'] or {}).get('examples', []) if o['requestBody'] else [],
    'responses': [{'code': r['code'], 'description': r['description'], 'examples': r['examples']} for r in o['responses']],
} for o in ops]}
client_json = json.dumps(client, ensure_ascii=False).replace('</', '<\\/')

info = spec['info']
page = open('src/template.html').read()
page = (page.replace('{{SIDEBAR}}', '\n'.join(side))
            .replace('{{ENDPOINTS}}', '\n'.join(cards))
            .replace('{{SCHEMAS}}', '\n'.join(sch_html))
            .replace('{{CLIENT_DATA}}', client_json)
            .replace('{{OP_COUNT}}', str(op_count))
            .replace('{{SCHEMA_COUNT}}', str(len(schema_names)))
            .replace('{{INFO_DESC}}', E(info.get('description', '')))
            .replace('{{BASE_URL}}', E(spec['servers'][0]['url'])))
open('index.html', 'w').write(page)
print('ops', op_count, 'schemas', len(schema_names))
for o in ops:
    print(o['id'], '|', o['summary'], '|', [p['name'] for p in o['params']], (o['requestBody'] or {}).get('schemaNames'))
