"""Ready-made model combinations; the one marked default supplies routes to workspaces that chose none."""
import json
import shutil

from scripts.models.providers import ROOT

PRESETS = ROOT / 'presets.json'


def load_presets():
    return json.loads(PRESETS.read_text())


def default_routes(presets=None):
    presets = presets or load_presets()
    defaults = [preset for preset in presets.values() if preset.get('default')]
    if len(defaults) != 1:
        raise ValueError('presets.json must mark exactly one combination as default.')
    return dict(defaults[0]['routes'])


def matching_preset(routes, presets=None):
    """Return the key of the combination these routes equal, or None when they were customized."""
    presets = presets or load_presets()
    for key, preset in presets.items():
        if all(list(routes.get(stage, [])) == list(route) for stage, route in preset['routes'].items()):
            return key
    return None


def describe(routes, presets=None):
    presets = presets or load_presets()
    key = matching_preset(routes, presets)
    return f"{presets[key]['label']} 組合" if key else '已自訂'


def missing_clis(routes, stages):
    """Provider CLIs the given stages need that are not on PATH, each with the stages that use it."""
    missing = {}
    for stage in stages:
        provider = routes[stage][0]
        if not shutil.which(provider):
            missing.setdefault(provider, []).append(stage)
    return missing


def require_clis(routes, stages, presets=None):
    """Stop before any request when a stage's provider CLI is missing, instead of failing midway."""
    missing = missing_clis(routes, stages)
    if not missing:
        return
    from scripts.models.usage import STAGES
    needs = '、'.join(f"{cli}（{'、'.join(STAGES[s] for s in used)}）" for cli, used in missing.items())
    current = describe(routes, presets)
    owner = f'目前的 {current}' if current != '已自訂' else '目前的模型設定'
    raise RuntimeError(f'{owner}需要 {needs}，但尚未安裝。安裝並登入後重試，'
                       '或執行 spw models 改用你有權限的模型。')


def requirement(routes, presets=None):
    """One line naming the current combination and the CLIs it needs, marking the missing ones."""
    clis = sorted({route[0] for route in routes.values()})
    missing = [cli for cli in clis if not shutil.which(cli)]
    note = f'；未安裝：{"、".join(missing)}' if missing else ''
    return f'模型：{describe(routes, presets)}（需要 {"、".join(clis)}{note}）。更換請執行 spw models。'
