"""Verify truthful keymap generation, including rejected unsupported semantics."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('karabiner_map', ROOT / '.config/dotfiles/scripts/karabiner_map.py')
MAP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MAP)


class KarabinerMap(unittest.TestCase):
    def setUp(self):
        # A fixed input fixture keeps future real keymap changes from requiring
        # edits to renderer tests. The freshness check covers the real JSON.
        def single(key, to, alone=None):
            m = {'type': 'basic', 'from': {'key_code': key, 'modifiers': {'optional': ['any']}},
                 'to': [{'key_code': to}]}
            if alone:
                m['to'][0]['lazy'] = True
                m['to_if_alone'] = [{'key_code': alone}]
            return m
        self.config = {'profiles': [{
            'name': 'Fixture', 'selected': True,
            'simple_modifications': [
                {'from': {'key_code': 'left_option'}, 'to': [{'key_code': 'delete_or_backspace'}]},
                {'from': {'key_code': 'left_control'}, 'to': [{'key_code': 'right_option'}]},
                {'from': {'key_code': 'delete_or_backspace'}, 'to': [{'key_code': 'vk_none'}]},
            ],
            'complex_modifications': {'rules': [{'manipulators': [
                {'type': 'basic', 'from': {'key_code': k, 'modifiers': {'mandatory': ['option'], 'optional': ['caps_lock']}},
                 'to': [{'key_code': to}]} for k, to in zip('hjkl', ['left_arrow', 'down_arrow', 'up_arrow', 'right_arrow'])
            ] + [single('tab', 'left_alt', 'tab'), single('caps_lock', 'left_control', 'escape'),
                 single('left_command', 'left_command', 'japanese_eisuu'), single('right_command', 'japanese_kana')]}]},
        }]}

    def test_single_tap_and_chord_mappings(self):
        _, keys, bindings, chords = MAP.model(self.config)
        self.assertEqual(bindings['left_option'], [('押す', 'delete_or_backspace')])
        self.assertEqual(bindings['left_control'], [('押す', 'right_option')])
        self.assertEqual(bindings['right_command'], [('押す', 'japanese_kana')])
        self.assertEqual(bindings['delete_or_backspace'], [('押す', 'vk_none')])
        self.assertNotIn('right_shift', bindings)
        self.assertEqual(bindings['tab'], [('単押し', 'tab'), ('併用', 'left_option')])
        self.assertEqual([c['to'] for c in chords], ['left_arrow', 'down_arrow', 'up_arrow', 'right_arrow'])
        self.assertTrue(all(c['optional'] == ['caps_lock'] for c in chords))
        right = next(k for k in keys if k['code'] == 'right_arrow')
        self.assertAlmostEqual(right['x'] + right['units'], 15)

    def test_changed_assignment_regenerates_both_outputs(self):
        config = copy.deepcopy(self.config)
        profile = next(p for p in config['profiles'] if p.get('selected'))
        remap = next(m for m in profile['simple_modifications'] if m['from']['key_code'] == 'left_option')
        remap['from']['key_code'] = 'right_option'
        outputs = MAP.generate(json.dumps(config).encode())
        svg = ET.fromstring(outputs[MAP.OUTPUTS[0]])
        changed = svg.find(".//*[@data-key='right_option']/{http://www.w3.org/2000/svg}text[last()]")
        self.assertEqual(changed.text, 'Delete')
        readme = outputs[MAP.OUTPUTS[1]]
        self.assertIn('| 右Option | 押す → Delete（後方削除） |', readme)
        self.assertNotIn('| 左Option |', readme)

    def test_unsupported_conditions_are_not_silently_omitted(self):
        m = self.config['profiles'][0]['complex_modifications']['rules'][0]['manipulators'][0]
        m['conditions'] = [{'type': 'frontmost_application_if', 'bundle_identifiers': ['com.example.app']}]
        with self.assertRaisesRegex(ValueError, 'unsupported fields conditions'):
            MAP.generate(json.dumps(self.config).encode())

    def test_unsupported_device_specific_mapping_is_rejected(self):
        self.config['profiles'][0]['devices'] = [{'identifiers': {'vendor_id': 123}, 'simple_modifications': []}]
        with self.assertRaisesRegex(ValueError, 'device-specific'):
            MAP.generate(json.dumps(self.config).encode())

    def test_enabled_device_uses_global_map(self):
        expected = MAP.model(self.config)
        self.config['profiles'][0]['devices'] = [{'identifiers': {'vendor_id': 1452, 'product_id': 591, 'is_keyboard': True, 'is_pointing_device': True}, 'ignore': False}]
        self.assertEqual(MAP.model(self.config), expected)

    def test_ignored_device_is_rejected(self):
        self.config['profiles'][0]['devices'] = [{'identifiers': {'vendor_id': 1452}, 'ignore': True}]
        with self.assertRaisesRegex(ValueError, 'device-specific'):
            MAP.model(self.config)

    def test_simple_then_complex_resolution(self):
        self.config['profiles'][0]['simple_modifications'].append({'from': {'key_code': 'left_shift'}, 'to': [{'key_code': 'right_command'}]})
        _, _, bindings, _ = MAP.model(self.config)
        self.assertEqual(bindings['left_shift'], [('押す', 'japanese_kana')])

    def test_simple_remap_uses_resulting_chord(self):
        self.config['profiles'][0]['simple_modifications'].append({'from': {'key_code': 'h'}, 'to': [{'key_code': 'l'}]})
        _, _, _, chords = MAP.model(self.config)
        self.assertEqual(next(c['to'] for c in chords if c['code'] == 'h'), 'right_arrow')

    def test_explicit_word_selection_fits_keycap(self):
        rules = self.config['profiles'][0]['complex_modifications']['rules']
        rules.append({'manipulators': [{
            'type': 'basic',
            'from': {'key_code': 'm', 'modifiers': {'mandatory': ['option', 'shift'], 'optional': ['caps_lock']}},
            'to': [{'key_code': 'right_arrow', 'modifiers': ['left_option', 'left_shift']}],
        }]})
        outputs = MAP.generate(json.dumps(self.config).encode())
        svg = ET.fromstring(outputs[MAP.OUTPUTS[0]])
        label = svg.find(".//*[@data-key='m']/{http://www.w3.org/2000/svg}text[last()]")
        self.assertEqual(label.text, '選択→')
        self.assertIn('| Option + Shift + M | Option + Shift + →（選択→） | Caps Lock |', outputs[MAP.OUTPUTS[1]])

    def test_word_navigation_extends_hl_without_consuming_launcher_or_apps(self):
        config = json.loads((ROOT / '.config/karabiner/karabiner.json').read_text())
        _, _, _, chords = MAP.model(config)
        word = [c for c in chords if c['mandatory'] == ['option', 'control']]
        self.assertEqual([(c['code'], c['to']) for c in word], [('h', 'left_arrow'), ('l', 'right_arrow')])
        for chord in word:
            self.assertEqual(chord['to_modifiers'], ['left_option'])
            self.assertEqual(chord['optional'], ['caps_lock', 'shift'])
        self.assertFalse(any(c['code'] in {'n', 'm'} for c in chords))
        self.assertFalse(any(c['code'] == 'l' and c['mandatory'] == ['option', 'shift'] for c in chords))
        outputs = MAP.generate(json.dumps(config).encode())
        self.assertIn('| Option + Control + H | Option + ←（単語←） | Caps Lock、Shift |', outputs[MAP.OUTPUTS[1]])
        self.assertIn('| Option + Control + L | Option + →（単語→） | Caps Lock、Shift |', outputs[MAP.OUTPUTS[1]])

    def test_word_navigation_preserves_output_modifiers_and_selection(self):
        rules = self.config['profiles'][0]['complex_modifications']['rules']
        rules.append({'manipulators': [
            {'type': 'basic', 'from': {'key_code': key, 'modifiers': {'mandatory': ['option'], 'optional': ['caps_lock', 'shift']}},
             'to': [{'key_code': arrow, 'modifiers': ['left_option']}]}
            for key, arrow in [('n', 'left_arrow'), ('m', 'right_arrow')]]
        })
        _, _, _, chords = MAP.model(self.config)
        word = next(c for c in chords if c['code'] == 'n')
        self.assertEqual(word['to_modifiers'], ['left_option'])
        self.assertIn('shift', word['optional'])
        outputs = MAP.generate(json.dumps(self.config).encode())
        self.assertIn('単語←', outputs[MAP.OUTPUTS[0]])
        self.assertIn('Option + ←（単語←）', outputs[MAP.OUTPUTS[1]])
        ET.fromstring(outputs[MAP.OUTPUTS[0]])

    def relay_rule(self, key, mods='alt', command=None):
        mandatory = ['option'] if mods == 'alt' else ['option', 'shift']
        command = command or "/usr/bin/open -g 'hammerspoon://optionkey?mods=%s&key=%s'" % (mods, key)
        return {'type': 'basic', 'from': {'key_code': key, 'modifiers': {'mandatory': mandatory, 'optional': ['caps_lock']}},
                'to': [{'shell_command': command}]}

    def test_hammerspoon_relay_is_listed_not_hidden(self):
        rules = self.config['profiles'][0]['complex_modifications']['rules']
        rules.append({'manipulators': [self.relay_rule('g'), self.relay_rule('comma'), self.relay_rule('period', 'alt+shift')]})
        outputs = MAP.generate(json.dumps(self.config).encode())
        readme = outputs[MAP.OUTPUTS[1]]
        self.assertIn('| Option | G・, |', readme)
        self.assertIn('| Option + Shift | . |', readme)
        self.assertIn('Hammerspoonへ中継', outputs[MAP.OUTPUTS[0]])
        ET.fromstring(outputs[MAP.OUTPUTS[0]])
        # Relays are not key chords, so the diagram's chord list stays unchanged.
        self.assertEqual(len(MAP.model(self.config)[3]), 4)

    def test_other_shell_commands_are_rejected(self):
        rules = self.config['profiles'][0]['complex_modifications']['rules']
        for rule in [self.relay_rule('g', command="open -a 'Google Chrome'"),
                     self.relay_rule('g', command="/usr/bin/open -g 'hammerspoon://optionkey?mods=alt&key=f'"),
                     dict(self.relay_rule('g'), to=[{'shell_command': "/usr/bin/open -g 'hammerspoon://optionkey?mods=alt&key=g'"}, {'key_code': 'g'}])]:
            rules[1:] = [{'manipulators': [rule]}]
            with self.assertRaises(ValueError):
                MAP.generate(json.dumps(self.config).encode())

    def test_relay_cannot_shadow_a_chord(self):
        rules = self.config['profiles'][0]['complex_modifications']['rules']
        rules.append({'manipulators': [self.relay_rule('h')]})
        with self.assertRaisesRegex(ValueError, 'both a chord and a Hammerspoon relay'):
            MAP.model(self.config)

    def test_relay_covers_every_option_only_hammerspoon_hotkey(self):
        # Secure Input blocks Option-only and Option+Shift-only Carbon hotkeys, so
        # every such Hammerspoon key must reach it through Karabiner instead.
        import re
        config = json.loads((ROOT / '.config/karabiner/karabiner.json').read_text())
        actual = {(r['mods'], {'comma': ',', 'period': '.'}.get(r['code'], r['code'])) for r in MAP.relays(config)}
        init = (ROOT / '.hammerspoon/init.lua').read_text()
        expected = set()
        for shift, key in re.findall(r'bindWithHelp\(\{ "alt"(, "shift")? \}, "([^"]+)"', init):
            expected.add(('alt+shift' if shift else 'alt', key.lower()))
        for shift in re.findall(r'bindWithHelp\(\{ "alt"(, "shift")? \}, slotKey', init):
            expected |= {('alt+shift' if shift else 'alt', str(n)) for n in range(1, 10)}
        # App shortcuts are assigned per machine, so relay every assignable key.
        reserved = {line.split('=')[0].strip() for line in re.search(r'reservedKeys = \{(.*?)\n\t\}', init, re.S).group(1).splitlines() if '=' in line}
        # H/J/K/L are Karabiner chords; any other reserved key must be one init.lua binds itself.
        self.assertEqual(reserved - {key for mods, key in expected if mods == 'alt'}, set('hjkl'))
        apps = (ROOT / '.hammerspoon/modules/app_shortcuts.lua').read_text()
        extra = re.search(r'local EXTRA_KEYS = \{ (.*?) \}', apps).group(1)
        assignable = (set('abcdefghijklmnopqrstuvwxyz') - reserved) | set(re.findall(r'"(.)"', extra))
        expected |= {('alt', key) for key in assignable}
        self.assertEqual(actual, expected)

    def test_xml_escaping_and_reproducibility(self):
        self.config['profiles'][0]['name'] = '<test> & "profile"'
        source = json.dumps(self.config).encode()
        outputs = MAP.generate(source)
        ET.fromstring(outputs[MAP.OUTPUTS[0]])
        self.assertEqual(outputs, MAP.generate(source))


if __name__ == '__main__':
    unittest.main()
