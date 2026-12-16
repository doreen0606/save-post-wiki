"""Verify proposed workspace routes against fixed synthetic inputs before activation."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from scripts.models.providers import ProviderFailure, ROOT, RULES, generate
from scripts.models.usage import STAGES
from scripts.notes.writing import validate_sections
from scripts.storage.library import atomic, digest

FIXTURE = ROOT / 'evals/setup-v1.json'
EFFORTS = {'codex': ('default', 'low', 'medium', 'high', 'xhigh'),
           'agy': ('default', 'none', 'low', 'medium', 'high', 'xhigh', 'max'),
           'claude': ('default', 'low', 'medium', 'high', 'xhigh', 'max')}
# Full IDs: an alias would not match the model Claude reports back.
CLAUDE_MODELS = ('claude-sonnet-5-5', 'claude-opus-5-5', 'claude-haiku-5-5')


def payload_for(stage, fixture):
    source, topic = fixture['source'], fixture['topic']
    anchor = source['id']
    decision = dict(id=anchor, anchor=anchor, topic=topic, index='Systems', reason='Worker handoffs',
                    intent='靈感' if stage == 'inspire' else '學習', evidence='shared log')
    materials = [dict(source=source, classification=decision)]
    if stage == 'classify':
        payload = dict(sources=[source], existing={anchor: []}, preferences=[], confirmed_examples=[])
    elif stage in ('learn', 'inspire'):
        payload = dict(sections=[dict(topic=topic, anchor=anchor, materials=materials)],
                       feedback=dict(reader=[], grader=None))
    elif stage == 'synthesize':
        payload = dict(topic=topic, sections={anchor: fixture['section']})
    else:
        payload = dict(topics=[dict(topic=topic, materials=materials, draft=fixture['draft'])])
    return dict(payload, output_language='en')


def check_result(stage, items, fixture):
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise ValueError('Expected exactly one result.')
    item = items[0]
    anchor = fixture['source']['id']
    if stage in ('learn', 'inspire'):
        validate_sections(items, {anchor})
        return
    if stage == 'classify':
        fields = ('topic', 'reason', 'index', 'evidence')
        valid = (item.get('id') == item.get('anchor') == anchor and item.get('intent') in ('學習', '靈感')
                 and isinstance(item.get('evidence'), str) and item['evidence'] in fixture['source']['text'])
    elif stage == 'synthesize':
        fields = ('overview', 'display_title')
        valid = item.get('topic') == fixture['topic']
    else:
        fields = ('issue', 'evidence')
        scores = item.get('scores')
        valid = (item.get('topic') == fixture['topic'] and type(item.get('fatal')) is bool
                 and isinstance(scores, list) and len(scores) == 5 and
                 all(type(s) is int and 0 <= s <= m for s, m in zip(scores, (35, 25, 20, 15, 5))))
    if not valid or not all(isinstance(item.get(k), str) and item[k].strip() for k in fields):
        raise ValueError('Response does not meet the stage contract.')


def codex_catalog():
    cache = Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex') / 'models_cache.json'
    try:
        models = json.loads(cache.read_text())['models']
        return {m['slug']: tuple(level['effort'] for level in m['supported_reasoning_levels'])
                for m in models if m.get('visibility') != 'hide'}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def effort_choices(provider, model):
    if provider == 'codex':
        levels = codex_catalog().get(model)
        if levels:
            return ('default', *levels)
    return EFFORTS[provider]


def validate_route(stage, route):
    if stage not in STAGES or not isinstance(route, list) or len(route) != 3:
        raise ValueError(f'Invalid stage or route: {stage}')
    provider, model, effort = route
    if provider not in EFFORTS or not isinstance(model, str) or not re.fullmatch(r'[\w][\w.:/+@-]*', model):
        raise ValueError(f'Invalid provider or model for {stage}.')
    if not isinstance(effort, str) or not re.fullmatch('[a-z][a-z0-9_-]*', effort):
        raise ValueError(f'Invalid effort for {stage}.')
    if provider in ('agy', 'claude') and effort not in EFFORTS[provider]:
        raise ValueError(f'{provider} effort: ' + ', '.join(EFFORTS[provider]))


def verify(lib, stage, routes, fixture):
    provider, model, effort = routes[stage]
    payload = payload_for(stage, fixture)
    entry = dict(stage=stage, route=routes[stage], fixture=FIXTURE.stem,
                 input_digest=digest([payload, (ROOT / RULES[stage]).read_text()]),
                 utc=datetime.now(timezone.utc).isoformat(), status='failed')
    try:
        if not shutil.which(provider):
            raise RuntimeError(f'Install the {provider} CLI and retry.')
        version = subprocess.run([provider, '--version'], capture_output=True, text=True, timeout=10)
        match = re.search(r'\d+\.\d+(?:\.\d+)?', version.stdout)
        entry['cli_version'] = match.group() if match else None
        items, receipt = generate(stage, payload, routes)
        entry.update(receipt)
        check_result(stage, items, fixture)
        if receipt.get('reported_model') and receipt['reported_model'] != model:
            raise RuntimeError('Provider returned a different model. Review the identifier and retry.')
        entry['status'] = 'passed'
        if stage == 'grade':
            entry.update(scores=items[0]['scores'], fatal=items[0]['fatal'])
    except ProviderFailure as exc:
        entry.update(exc.receipt, error=str(exc))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        entry['error'] = 'Invalid stage output. Edit the model or effort and retry.'
    except subprocess.TimeoutExpired:
        entry['error'] = 'Check timed out. Retry or select a different effort.'
    except OSError:
        entry['error'] = 'Could not run the provider CLI. Check installation and permissions.'
    except RuntimeError as exc:
        entry['error'] = str(exc)
    with lib.db:
        lib.audit('route_verification', entry)
    print(f"{entry['status']} · {stage} · {provider} / {model} / {effort} · {entry['utc']}")
    print(f"  服務回報模型：{entry.get('reported_model') or '未回報'}")
    print(f"  {entry['fixture']} · input_digest {entry['input_digest']}")
    if entry.get('usage'):
        print('  tokens:', json.dumps(entry['usage']))
    if 'scores' in entry:
        print(f"  評分：{entry['scores']} · fatal={entry['fatal']}")
    if 'error' in entry:
        print('  ' + entry['error'])
    return entry['status'] == 'passed'


def edit_routes(routes):
    suggestions = json.loads((ROOT / 'routes.json').read_text())
    selected = []
    while True:
        for stage, label in STAGES.items():
            print(f'{stage} ({label}): ' + ' / '.join(routes[stage]))
        stage = input('輸入階段；Enter 檢查變更，q 取消：').strip()
        if stage == 'q':
            return []
        if not stage and selected:
            return selected
        if stage not in STAGES:
            continue
        old_provider, old_model, old_effort = routes[stage]
        provider = input(f'工具 codex / agy / claude [{old_provider}]：').strip() or old_provider
        if provider not in EFFORTS:
            print('請選 codex、agy 或 claude。')
            continue
        models = sorted({r[1] for r in suggestions.values() if r[0] == provider})
        if provider == 'codex':
            models = list(dict.fromkeys([*models, *codex_catalog()]))
        if provider == 'claude':
            models = list(CLAUDE_MODELS)
        if provider == 'agy' and shutil.which(provider):
            try:
                listing = subprocess.run(['agy', 'models'], capture_output=True, text=True, timeout=10)
                if listing.returncode == 0:
                    print(listing.stdout.strip())
            except (OSError, subprocess.TimeoutExpired):
                pass
        default = old_model if provider == old_provider else models[0]
        model = input(f'模型 ID（示例 {", ".join(models)}）[{default}]：').strip() or default
        default = old_effort if provider == old_provider else 'default'
        effort = input(f'推理強度 {"/".join(effort_choices(provider, model))} [{default}]：').strip() or default
        try:
            validate_route(stage, [provider, model, effort])
        except ValueError as exc:
            print(exc)
            continue
        routes[stage] = [provider, model, effort]
        if stage not in selected:
            selected.append(stage)


def configure(lib, args):
    # Read the active file under the workspace lock.
    path = lib.path / 'routes.json'
    routes = json.loads((path if path.exists() else ROOT / 'routes.json').read_text())
    routes.setdefault('synthesize', routes['learn'])
    original = routes.copy()
    if args.models:
        while True:
            selected = edit_routes(routes)
            if not selected:
                return False
            for stage in selected:
                print(stage, original[stage], '→', routes[stage])
            choice = input(f'{len(selected)} 次固定樣本實測，可能消耗 tokens。v 驗證並儲存 / e 重選 / q 取消：').strip()
            if choice == 'v':
                break
            if choice != 'e':
                return False
            routes = original.copy()
    else:
        selected = []
        for stage, provider, model, effort in args.route or []:
            validate_route(stage, [provider, model, effort])
            if stage in selected:
                raise ValueError(f'Duplicate stage: {stage}')
            routes[stage] = [provider, model, effort]
            selected.append(stage)
        selected = selected or list(STAGES)
    for stage in STAGES:
        validate_route(stage, routes.get(stage))
    print(f'{len(selected)} 次固定樣本驗證 · {FIXTURE.stem} · 可能消耗 tokens')
    fixture = json.loads(FIXTURE.read_text())
    results = [verify(lib, stage, routes, fixture) for stage in selected]
    if not all(results):
        raise ValueError('驗證未全部通過。保留原模型設定。')
    if args.models or args.route:
        atomic(path, json.dumps(routes, indent=2, ensure_ascii=False) + '\n')
    return True
