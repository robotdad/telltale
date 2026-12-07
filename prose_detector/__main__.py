"""One discoverable entry point, with no model imports before dispatch."""
import json
from pathlib import Path
import runpy
import sys


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    commands = json.loads(Path(__file__).with_name('commands.json').read_text(encoding='utf-8'))
    if not args or args[0] in ('-h', '--help'):
        print('Telltale — tools for studying human and AI writing\n')
        print('Usage: python -m prose_detector GROUP COMMAND [arguments]')
        print('\nGroups:')
        for group in sorted(commands):
            print(f'  {group:12} {len(commands[group])} commands')
        print('\nUse GROUP --help to list commands. Start with README.md and docs/REPRODUCING.md.')
        return 0
    group = args.pop(0)
    if group not in commands:
        raise SystemExit('Unknown command group: '+group)
    if not args or args[0] in ('-h', '--help'):
        for command, spec in sorted(commands[group].items()):
            print(f'  {command:36} {spec["summary"]}')
        return 0
    command = args.pop(0)
    if command not in commands[group]:
        raise SystemExit(f'Unknown {group} command: {command}')
    spec = commands[group][command]
    if any(a in ('-h', '--help') for a in args) and not spec['argparse']:
        print(spec['summary'])
        print('This legacy workflow has no argument parser. See docs/ and its module before running.')
        return 0
    sys.argv = [spec['module'], *args]
    runpy.run_module(spec['module'], run_name='__main__')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
