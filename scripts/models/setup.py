"""Verify proposed workspace routes against fixed synthetic inputs before activation."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from scripts.i18n import listing, tr
from scripts.models import menu, verify_report
from scripts.notes.intents import INTENTS
from scripts.models.providers import ProviderFailure, ROOT, generate, stage_instructions
from scripts.models.usage import STAGES
from scripts.notes.writing import validate_sections
from scripts.storage.library import atomic, digest
from scripts.models.presets import describe, load_presets, load_routes

FIXTURE = ROOT / 'evals/setup-v1.json'
EFFORTS = {'codex': ('default', 'low', 'medium', 'high', 'xhigh'),
           'agy': ('default', 'none', 'low', 'medium', 'high', 'xhigh', 'max'),
           'claude': ('default', 'low', 'medium', 'high', 'xhigh', 'max')}
# Full IDs: an alias would not match the model Claude reports back.
CLAUDE_MODELS = ('claude-sonnet-5-6', 'claude-opus-5-6', 'claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5')
DONE, CUSTOM, PRESET, KEEP = ':done', ':custom', ':preset', ':keep'


def payload_for(stage, fixture):
    source, topic = fixture['source'], fixture['topic']
    anchor = source['id']
    decision = dict(id=anchor, anchor=anchor, topic=topic, reason='Worker handoffs',
                    intent='學習', evidence=fixture.get('evidence', 'shared log'))
    materials = [dict(source=source, classification=decision)]
    if stage == 'classify':
        payload = dict(sources=[source], existing=[], preferences=[], confirmed_examples=[])
    elif stage == 'write':
        payload = dict(sections=[dict(topic=topic, anchor=anchor, materials=materials)],
                       feedback=dict(reader=[], grader=None))
    elif stage == 'synthesize':
        payload = dict(topic=topic, sections={anchor: fixture['section']})
    else:
        payload = dict(topics=[dict(topic=topic, materials=materials, draft=fixture['draft'])])
    return dict(payload, output_language=fixture.get('language', 'en'))


def check_result(stage, items, fixture):
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise ValueError('Expected exactly one result.')
    item = items[0]
    anchor = fixture['source']['id']
    if stage == 'write':
        validate_sections(items, {anchor})
        return
    if stage == 'classify':
        fields = ('topic', 'reason', 'evidence')
        valid = (item.get('id') == item.get('anchor') == anchor and item.get('intent') in INTENTS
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
        raise ValueError(tr('階段或模型設定不正確：{stage}。可用的階段：{0}。', listing(STAGES), stage=stage))
    provider, model, effort = route
    if provider not in EFFORTS or not isinstance(model, str) or not re.fullmatch(r'[\w][\w.:/+@-]*', model):
        raise ValueError(tr('{stage} 的命令列工具或模型 ID 不正確。命令列工具只能是 codex、agy 或 claude，模型 ID 請填完整名稱。', stage=stage))
    if not isinstance(effort, str) or not re.fullmatch('[a-z][a-z0-9_-]*', effort):
        raise ValueError(tr('{stage} 的 effort 格式不正確，例如 default、low、medium、high。', stage=stage))
    if provider in ('agy', 'claude') and effort not in EFFORTS[provider]:
        raise ValueError(tr('{provider} 支援的 effort：', provider=provider) + listing(EFFORTS[provider]))


def verify(lib, stage, routes, fixture, line=None, position=1, verbose=False):
    """Send one live request for a stage, record it in the audit and print its result line."""
    provider, model, effort = routes[stage]
    line = line or verify_report.StageLine(routes, [stage])
    prefix = line.prefix(position, stage, routes[stage])
    payload = payload_for(stage, fixture)
    entry = dict(stage=stage, route=routes[stage], fixture=FIXTURE.stem,
                 input_digest=digest([payload, stage_instructions(stage, payload)]),
                 utc=datetime.now(timezone.utc).isoformat(), status='failed')
    start = time.monotonic()
    try:
        if not shutil.which(provider):
            raise RuntimeError(f'Install the {provider} CLI and retry.')
        version = subprocess.run([provider, '--version'], capture_output=True, text=True, timeout=10)
        match = re.search(r'\d+\.\d+(?:\.\d+)?', version.stdout)
        entry['cli_version'] = match.group() if match else None
        with verify_report.waiting(prefix):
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
    entry['seconds'] = round(time.monotonic() - start, 1)
    with lib.db:
        lib.audit('route_verification', entry)
    verify_report.stage_result(prefix, entry, verbose)
    return entry


def suggested_models(provider):
    routes = [route for preset in load_presets().values() for route in preset['routes'].values()]
    models = sorted({r[1] for r in routes if r[0] == provider})
    if provider == 'codex':
        models = list(dict.fromkeys([*models, *codex_catalog()]))
    if provider == 'claude':
        models = list(CLAUDE_MODELS)
    return models


def agy_models():
    if not shutil.which('agy'):
        return []
    try:
        listing = subprocess.run(['agy', 'models'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if listing.returncode:
        return []
    return [line.split('\t')[0].strip() for line in listing.stdout.splitlines() if '\t' in line]


def pick_route(stage, route):
    """Choose provider, model and effort from menus; None keeps the current route."""
    old_provider, old_model, old_effort = route
    provider = menu.select(tr('{stage} 的命令列工具', stage=stage), [(p, p) for p in EFFORTS], old_provider)
    if provider is None:
        return None
    current = old_model if provider == old_provider else None
    models = suggested_models(provider) + (agy_models() if provider == 'agy' else [])
    models = list(dict.fromkeys([*([current] if current else []), *models]))
    model = menu.select(tr('模型'), [(m, m) for m in models] + [(CUSTOM, tr('自行輸入模型 ID…'))], current)
    if model == CUSTOM:
        model = input(tr('模型 ID：')).strip()
    if not model:
        return None
    levels = effort_choices(provider, model)
    effort = menu.select(tr('推理強度'), [(e, e) for e in levels],
                         old_effort if provider == old_provider else 'default')
    return None if effort is None else [provider, model, effort]


def preset_options(presets):
    options = []
    for key, preset in presets.items():
        missing = sorted({r[0] for r in preset['routes'].values() if not shutil.which(r[0])})
        note = tr('（預設）') if preset.get('default') else ''
        note += tr('（未安裝：{0}）', ", ".join(missing)) if missing else ''
        options.append((key, preset['label'] + note))
    return options


def pick_routes(routes):
    selected = []
    stage = None
    while True:
        options = [(key, f'{key} ({label}): ' + ' / '.join(routes[key])) for key, label in STAGES.items()]
        options.append((PRESET, tr('套用預設組合…')))
        if selected:
            options.append((DONE, tr('檢查變更（{0} 個階段）', len(selected))))
        stage = menu.select(tr('選擇要變更的階段（目前：{0}）', describe(routes)), options, stage)
        if stage is None:
            return []
        if stage == DONE:
            return selected
        if stage == PRESET:
            presets = load_presets()
            choice = menu.select(tr('預設組合'), preset_options(presets))
            if choice:
                routes.update(presets[choice]['routes'])
                selected = list(STAGES)
            continue
        route = pick_route(stage, routes[stage])
        if route is None:
            continue
        try:
            validate_route(stage, route)
        except ValueError as exc:
            print(exc)
            continue
        routes[stage] = route
        if stage not in selected:
            selected.append(stage)


def confirm_changes(count):
    prompt = tr('{count} 次測試請求，會消耗 tokens。', count=count)
    if menu.interactive():
        print(prompt)
        options = [('v', tr('驗證並儲存')), ('e', tr('重選')), ('q', tr('取消'))]
        return menu.select(tr('下一步'), options) or 'q'
    return input(prompt + tr('v 驗證並儲存 / e 重選 / q 取消：')).strip()


def edit_routes(routes):
    """Typed prompts for pipes and terminals without cursor control."""
    selected = []
    while True:
        print(tr('目前：{0}', describe(routes)))
        for stage, label in STAGES.items():
            print(f'{stage} ({label}): ' + ' / '.join(routes[stage]))
        stage = input(tr('輸入階段；Enter 檢查變更，q 取消：')).strip()
        if stage == 'q':
            return []
        if not stage and selected:
            return selected
        if stage not in STAGES:
            continue
        old_provider, old_model, old_effort = routes[stage]
        provider = input(tr('命令列工具 codex / agy / claude [{old_provider}]：', old_provider=old_provider)).strip() or old_provider
        if provider not in EFFORTS:
            print(tr('請選 codex、agy 或 claude。'))
            continue
        models = suggested_models(provider)
        if provider == 'agy' and shutil.which(provider):
            try:
                listing = subprocess.run(['agy', 'models'], capture_output=True, text=True, timeout=10)
                if listing.returncode == 0:
                    print(listing.stdout.strip())
            except (OSError, subprocess.TimeoutExpired):
                pass
        default = old_model if provider == old_provider else models[0]
        model = input(tr('模型 ID（示例 {0}）[{default}]：', ", ".join(models), default=default)).strip() or default
        default = old_effort if provider == old_provider else 'default'
        effort = input(tr('推理強度 {0} [{default}]：', "/".join(effort_choices(provider, model)), default=default)).strip() or default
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
    routes = load_routes(path)
    original = routes.copy()
    if args.models:
        while True:
            selected = (pick_routes if menu.interactive() else edit_routes)(routes)
            if not selected:
                return False
            for stage in selected:
                print(stage, original[stage], '→', routes[stage])
            choice = confirm_changes(len(selected))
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
                raise ValueError(tr('同一個階段只能設定一次：{stage}。', stage=stage))
            routes[stage] = [provider, model, effort]
            selected.append(stage)
        selected = selected or getattr(args, 'stages', None) or list(STAGES)
    saving = bool(args.models or args.route)
    verify_routes(lib, routes, selected, saving, getattr(args, 'verbose', False))
    if saving:
        save_routes(lib, routes)
    return True


def verify_routes(lib, routes, selected, saving=False, verbose=False):
    for stage in STAGES:
        validate_route(stage, routes.get(stage))
    verify_report.header(len(selected), saving)
    fixture = json.loads(FIXTURE.read_text())
    line = verify_report.StageLine(routes, selected)
    start = time.monotonic()
    entries = [verify(lib, stage, routes, fixture, line, number, verbose)
               for number, stage in enumerate(selected, 1)]
    failed = verify_report.summary(entries, time.monotonic() - start, saving, verbose)
    if any(entry['status'] != 'passed' for entry in entries):
        raise ValueError(failed)


def save_routes(lib, routes):
    atomic(lib.path / 'routes.json', json.dumps(routes, indent=2, ensure_ascii=False) + '\n')


def suggested_preset(presets, installed):
    """With a single model CLI installed, start on the preset that uses only that CLI."""
    if len(installed) == 1:
        for key, preset in presets.items():
            if {route[0] for route in preset['routes'].values()} == installed:
                return key
    return KEEP


def offer_preset(lib):
    """Ask a new workspace which model combination to use."""
    presets = load_presets()
    cursor = suggested_preset(presets, {name for name in EFFORTS if shutil.which(name)})
    while True:
        keep = tr('沿用目前設定（{0}）', describe(lib.routes, presets))
        choice = menu.select(tr('選擇模型組合'), preset_options(presets) + [(KEEP, keep)], cursor)
        if choice in (None, KEEP):
            return
        routes = presets[choice]['routes']
        for stage in STAGES:
            print(f'{stage}: ' + ' / '.join(routes[stage]))
        answer = confirm_changes(len(STAGES))
        if answer == 'v':
            verify_routes(lib, routes, list(STAGES), saving=True)
            save_routes(lib, routes)
            return
        if answer != 'e':
            return
        cursor = choice
