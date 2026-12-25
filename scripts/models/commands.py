"""The `models` subcommand: choose, set, test and apply preset model routes."""
from argparse import Namespace

from scripts.i18n import listing, metavar, tr
from scripts.models.usage import STAGES

VERBOSE_HELP = '另外顯示 input digest、時間戳與完整 usage'


def add_parser(commands):
    models = commands.add_parser('models', help=tr('選擇或測試各階段使用的模型（不帶動作時開啟選單）'))
    actions = models.add_subparsers(dest='models_action', metavar=metavar('動作'))
    preset = actions.add_parser('preset', help=tr('套用預設組合，驗證通過才儲存'))
    preset.add_argument('name', metavar=metavar('組合'), help=tr('claude、codex 或 beta'))
    single = actions.add_parser('set', help=tr('指定一個階段的模型，驗證通過才儲存'))
    single.add_argument('stage', metavar=metavar('階段'), choices=STAGES, help=tr('要更換模型的階段'))
    single.add_argument('provider', metavar=metavar('命令列工具'), choices=('claude', 'codex', 'agy'), help=tr('送出請求的命令列工具'))
    single.add_argument('model', metavar=metavar('模型'), help=tr('完整的模型 ID'))
    single.add_argument('effort', metavar=metavar('推理強度'), help=tr('例如 default、low、medium、high'))
    test = actions.add_parser('test', help=tr('用內建範例測試模型能否正常回應，不變更設定'))
    # Validated in route_args: argparse rejects an empty list when nargs='*' has choices.
    test.add_argument('stages', nargs='*', metavar=metavar('階段'), help=tr('只測這些階段：') + listing(STAGES) + tr('；省略時全部測試'))
    for parser in (preset, single, test):
        parser.add_argument('--verbose', action='store_true', help=tr(VERBOSE_HELP))
    from scripts.cli_help import describe_commands
    describe_commands(actions)
    return models


def route_args(args, presets):
    """Translate `models …` into the options that setup.configure() reads."""
    options = dict(models=False, route=None, verify=True, stages=None,
                   verbose=getattr(args, 'verbose', False))
    action = args.models_action
    if action is None:
        return Namespace(**dict(options, models=True, verify=False))
    if action == 'test':
        unknown = [stage for stage in args.stages if stage not in STAGES]
        if unknown:
            raise ValueError(tr('未知的階段：{0}。可選：{1}', listing(unknown), listing(STAGES)))
        return Namespace(**dict(options, stages=args.stages or None))
    if action == 'set':
        return Namespace(**dict(options, route=[[args.stage, args.provider, args.model, args.effort]]))
    if args.name not in presets:
        raise ValueError(tr('未知的組合：{0}。可選：{1}', args.name, listing(presets)))
    routes = presets[args.name]['routes']
    return Namespace(**dict(options, route=[[stage, *routes[stage]] for stage in STAGES]))
