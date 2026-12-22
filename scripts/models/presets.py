"""Ready-made model combinations; the one marked default supplies routes to workspaces that chose none."""
import json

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
