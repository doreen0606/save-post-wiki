"""Ready-made model combinations; the one marked default supplies routes to workspaces that chose none."""
import json
import shutil

from scripts.i18n import listing, tr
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
    return tr('{0} 組合', presets[key]['label']) if key else tr('已自訂')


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
    needs = listing((tr('{cli}（{0}）', listing((STAGES[s] for s in used)), cli=cli) for cli, used in missing.items()))
    current = describe(routes, presets)
    owner = tr('目前的 {current}', current=current) if matching_preset(routes, presets) else tr('目前的模型設定')
    raise RuntimeError(tr('{owner}需要 {needs}，但尚未安裝。安裝並登入後重試，或執行 spw models 改用你有權限的模型。', owner=owner, needs=needs))


def requirement(routes, presets=None):
    """One line naming the current combination and the CLIs it needs, marking the missing ones."""
    clis = sorted({route[0] for route in routes.values()})
    missing = [cli for cli in clis if not shutil.which(cli)]
    note = tr('；未安裝：{0}', listing(missing)) if missing else ''
    return tr('模型：{0}（需要 {1}{note}）。更換請執行 spw models。', describe(routes, presets), listing(clis), note=note)


def load_routes(path):
    """The workspace's saved routes, or the default combination; a file for other stages is rejected."""
    if not path.is_file():
        return default_routes()
    from scripts.models.usage import STAGES
    routes = json.loads(path.read_text())
    valid = (isinstance(routes, dict) and set(routes) == set(STAGES)
             and all(isinstance(r, list) and len(r) == 3 and all(isinstance(v, str) for v in r) for r in routes.values()))
    if not valid:
        raise ValueError(tr('{path} 的階段與目前版本不符（需要 {0}）。刪除這個檔案會改用預設的 Free Beta 組合，之後可用 spw models 重新選擇。', listing(STAGES), path=path))
    return routes
