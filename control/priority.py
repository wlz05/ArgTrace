# -*- coding: utf-8 -*-
# ArgTrace: What Must Agents Remember for Stable Argument Binding Across Tool Calls?

'Infer first choices across changing producer sets under a shared priority order.'
from __future__ import annotations
from collections import Counter, defaultdict
from control import evidence, identity, relations
from control.context import embedding
def _advance(menus, live, worlds):
    'Place admissible outside versions first, separately in each deletion world.'
    covered = [0]*len(menus)
    while True:
        ready = dict.fromkeys(live, worlds)
        for row, done in zip(menus, covered, strict=True):
            for version, allowed in row.items():
                ready[version] = ready.get(version, worlds) & (done | allowed)
        changed = False
        for i, row in enumerate(menus):
            before = covered[i]
            for version in row:
                if version not in live:
                    covered[i] |= ready[version]
            changed |= covered[i] != before
        if not changed:
            return ready
def compile_menus(observations):
    'Bit zero keeps all questions. Each other bit deletes one shared question.'
    questions = sorted({ids[0] for row in observations for ids in row.values() if len(ids) == 1})
    deletion = {q: 1 << i for i, q in enumerate(questions, 1)}
    worlds = (1 << (len(questions)+1))-1
    def allowed(ids):
        return worlds if not ids else deletion[ids[0]] if len(ids) == 1 else 0
    menus = [{v: allowed(ids) for v, ids in row.items()} for row in observations]
    # A contradiction in the complete history invalidates the priority assumption.
    if not all(_advance(menus, set(), 1).values()):
        return None
    return dict(menus=menus, worlds=worlds)
def first(model, live):
    'Return exactly the possible first live versions and their deletion masks.'
    if model is None:
        return {}
    live = set(live)
    ready = _advance(model['menus'], live, model['worlds'])
    return {version: ready[version] for version in sorted(live) if ready[version]}
def freeze(model):
    'Compile the singleton decision only. A partial order cannot recover all possible heads.'
    if model is None:
        return None
    rows, worlds = model['menus'], model['worlds']
    versions = sorted({v for row in rows for v in row})
    bits = {v: 1 << i for i, v in enumerate(versions)}
    def successors(groups, v):
        # Protect v alone. Any other ready version can appear before it in some world.
        ready = _advance(groups, {v}, worlds)
        return sum(bits[u] for u, mask in ready.items() if u != v and not mask)
    index = {}
    for v in versions:
        local = [row for row in rows if v in row]
        compared = sum(bits[u] for u in {u for row in local for u in row})
        full = successors(rows, v)
        anchored = successors(local, v) if full and len(local) < len(rows) else full
        index[v] = (bits[v], full, anchored, compared)
    return dict(index=index, exact_orders=frozenset(model.get('exact_orders', ())))
def read_bank(memory):
    'Keep the signed training snapshot separate from the transient read index.'
    return dict(memory, priorities={target: [(path, field, kind, freeze(model))
        for path, field, kind, model in rules] for target, rules in memory['priorities'].items()})
def _rivals(index, live, winner):
    return sum(index[v][0] for v in live if v != winner)
def _read(model, values):
    index = model['index']
    if not values or any(v not in index for v in values):
        return None, 'ambiguous'
    winner = next(iter(values))
    for v in values:
        if index[v][1] & index[winner][0]:
            winner = v
    rivals = _rivals(index, values, winner)
    _, full, _, compared = index[winner]
    if rivals & ~full:
        return None, 'ambiguous'
    if list(values.values()).count(values[winner]) != 1:
        return None, 'tied'
    if evidence.canonical_hash(list(values)) in model['exact_orders']:
        return winner, 'exact'
    return winner, 'unpaired' if rivals & ~compared else 'transfer'
def decide(model, values):
    'Distinguish exact repetition from choices requiring a different comparison set.'
    if model is not None and 'index' in model:
        return _read(model, values)
    possible = first(model, values)
    if not possible:
        return None, 'conflict'
    if len(possible) != 1:
        return None, 'ambiguous'
    winner, = possible
    if list(values.values()).count(values[winner]) != 1:
        return None, 'tied'
    if 'exact_orders' in model and evidence.canonical_hash(list(values)) in model['exact_orders']:
        return winner, 'exact'
    compared = set()
    for row in model['menus']:
        if winner in row:
            compared.update(row)
            if ('exact_orders' not in model and list(row) == list(values)
                    and all(mask == 0 for v, mask in row.items() if v != winner)):
                return winner, 'exact'
    return winner, 'transfer' if compared.issuperset(values) else 'unpaired'
def fold(rows):
    'Intersect first-choice constraints by set, keeping ordered matches separate for attribution.'
    merged, exact = {}, set()
    for row in rows:
        key = tuple(sorted(row))
        if key not in merged:
            merged[key] = {v: [] for v in key}
        if sum(not ids for ids in row.values()) == 1 and all(len(ids) != 1 for ids in row.values()):
            exact.add(evidence.canonical_hash(list(row)))
        for v, ids in row.items():
            merged[key][v] = sorted(set(merged[key][v]).union(ids))[:2]
    return list(merged.values()), sorted(exact)
def needs_outside(model, live, winner):
    'Test a certified winner using only comparisons that actually included it.'
    if 'index' in model:
        index = model['index']
        return bool(_rivals(index, live, winner) & ~index[winner][2])
    local = [row for row in model['menus'] if winner in row]
    if len(local) == len(model['menus']):
        return False
    # Removed constraints cannot eliminate the old winner. Keep common deletion bits.
    possible = first(dict(menus=local, worlds=model['worlds']), live)
    return any(v != winner for v in possible)
def fit(memory, pool, limit):
    'Keep whole comparison scopes so a budget cut cannot hide a contradiction.'
    evidence.validate_match_pool(pool, identification=True)
    if memory['format'] != evidence.CONTRAST_BINDINGS or memory['proposals'] or memory['pending']:
        raise ValueError('Priority transfer requires a shared explicit-only base')
    scopes = defaultdict(list)
    for key in sorted(pool):
        row = pool[key]
        target, path, field, kind, versions = row['family']
        if any(row['excluded']):
            scopes[target, path, field, kind].append(dict(zip(versions, row['excluded'], strict=True)))
    retained, rules = Counter(), {}
    skipped = conflicts = eligible = folded = 0
    for (target, path, field, kind), observations in sorted(scopes.items()):
        rows, exact = fold(observations)
        folded += len(observations)-len(rows)
        if retained[target]+len(rows) > limit:
            skipped += len(rows)
            continue
        retained[target] += len(rows)
        model = compile_menus(rows)
        if model is not None:
            model['exact_orders'] = exact
        conflicts += int(model is None)
        eligible += int(model is not None)
        rules.setdefault(target, []).append([path, field, kind, model])
    return {'priority': dict(memory, priorities=rules)}, dict(retained_groups=sum(retained.values()),
        folded_groups=folded, over_capacity=skipped, conflicting_scopes=conflicts, eligible_groups={'priority': eligible})
def choices(rules, outputs, schema, audit, origins=None):
    for path, field, kind, model in rules:
        if field not in schema['required']:
            continue
        values = evidence._group_values(outputs.get(path, {}), kind, schema['properties'][field])
        if len(values) < 2:
            continue
        winner, reason = decide(model, values)
        if winner is not None and origins is not None:
            origins[field, path, winner] = (model, tuple(values), winner, reason)
        if audit is not None:
            audit.append(reason)
        yield [path, field, kind, list(values), winner, reason]
def expose(hints, origins, schemas, context, turn, mode):
    'Intervene only on resolved references after retrieval and slot arbitration.'
    outside = []
    unpaired = 0
    for hint in hints:
        if hint.get('status') != 'proposed':
            continue
        model, live, winner, reason = origins[hint['tool']]
        if needs_outside(model, live, winner):
            outside.append(hint['tool'])
            unpaired += int(reason == 'unpaired')
    point = None
    if outside and 'first' not in context['priority_usage']:
        point = dict(turn=turn, prefix_sha256=evidence.canonical_hash([context['history'], context['calls']]),
            candidates_sha256=evidence.canonical_hash(schemas), hints_sha256=evidence.canonical_hash([hints, outside]))
    shown = outside if mode == 'deployed' else []
    visible = hints if shown else [hint for hint in hints if hint['tool'] not in outside]
    return visible, dict(outside=len(outside), unpaired=unpaired, shown=shown, first=point)
def correction(semantic, contributions, affinity, shrinkage):
    'Project zero onto the interval of corrections under all single deletions.'
    if affinity <= 0 or len(contributions) < 2:
        return 0.0
    mass = sum(weight for weight, _ in contributions)
    signed = sum(value for _, value in contributions)
    # For each deletion minimize kappa*(x-s)^2 + affinity*sum_i w_i*(x-r_i)^2.
    def shift(weight, value):
        remaining = mass-weight
        if remaining <= 0:
            return 0.0
        residual = (signed-value)-semantic*remaining
        return affinity*residual/(shrinkage+affinity*remaining)
    low = high = shift(0, 0)
    for weight, value in contributions:
        delta = shift(weight, value)
        low, high = min(low, delta), max(high, delta)
    return max(low, min(0.0, high))
def teach(result, registry, alignment, encoder, view, hints, schemas, ledger):
    'Use observed transition feedback only for a certified live version pair.'
    memory = registry['relations']
    versions = {item['name']: item['tool_version'] for item in schemas}
    calls = {call['call_id']: call['tool_version'] for call in ledger}
    sources = {versions[hint['tool']]: calls[hint['value'][evidence.REFERENCE]['call_id']]
               for hint in hints if hint.get('status') == 'proposed' and hint['tool'] in versions}
    if not sources:
        return {}
    query = identity.project(alignment, embedding(encoder, view['goal']), semantic=True)
    shifts, support = {}, {}
    for row in result['candidates']:
        target = row['version']
        if target not in sources:
            continue
        source = sources[target]
        terms = {}
        receipt = relations.estimate(memory, source, target, result['context_features'], view,
                                     unconditional=True, contributions=terms)
        row['edges'] = [dict(source=source, target=target, **receipt)]
        if not receipt['mass']:
            continue
        node = identity.node_vector(registry, alignment, encoder, row['canonical'])
        cosine = sum(a*b for a, b in zip(query, node, strict=True))
        affinity = min(1.0, max(0.0, (1+cosine)/2))
        delta = correction(row['semantic'], terms.values(), affinity, memory['shrinkage'])
        if not delta:
            continue
        shifts[target] = delta
        row['structure'] = row['semantic']+delta
        for base, weight in receipt['support_by_base'].items():
            support[base] = support.get(base, 0.0)+affinity*weight
    if shifts:
        size = len(result['rankings'][0.0])
        result['rankings'][1.0] = sorted(result['candidates'],
            key=lambda row: (-row['structure'], row['canonical'], row['version']))[:size]
        result['edge_support'] = True
        largest = max(support.values())
        scaled = [value/largest for value in support.values()]
        result['abstention'].update(effective_count=sum(scaled)**2/sum(x*x for x in scaled),
            eligible_edges=len(shifts), reason='priority_supported')
    return shifts

# Author: Weiliang Zhu; Other main author: Yaming Lv
# Email: wlzchina05@gmail.com
