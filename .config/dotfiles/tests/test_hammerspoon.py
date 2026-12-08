"""Exercise registration callbacks with a fake Hammerspoon host; never edit live settings."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[3]
LUA = shutil.which('lua') or shutil.which('luajit')


@unittest.skipUnless(LUA, 'Lua runtime is not installed')
class OverwriteConfirmation(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / '.hammerspoon/init.lua').read_text()
        self.host = '''
local stored, writes, prompts, alerts = {}, 0, {}, {}
local answer = "キャンセル"
local dynamicSlotsSettingsKey = "test-slots"
hs = {
 settings = {
  get = function() return stored end,
  set = function(_, value) stored = value; writes = writes + 1; return true end,
 },
 dialog = {blockAlert = function(title, message, first, second)
  assert(first == "キャンセル" and second == "上書き")
  table.insert(prompts, message); return answer
 end},
 alert = {show = function(message) table.insert(alerts, message) end},
}
'''

    def run_lua(self, code):
        result = subprocess.run([LUA, '-'], input=code, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_url_registration_preserves_existing_values_until_confirmed(self):
        start = self.source.index('local function isWebURL(')
        end = self.source.index('local function clearDynamicSlot(')
        self.run_lua(self.host + self.source[start:end] + '''
assert(saveDynamicSlot("1", "First", "https://example.com/first"))
assert(writes == 1 and #prompts == 0, "empty slots need no confirmation")
local previous = stored["1"]
assert(not saveDynamicSlot("1", "Second", "https://example.com/second"))
assert(writes == 1 and stored["1"] == previous, "cancel must preserve the old slot")
assert(prompts[1]:find("First", 1, true) and prompts[1]:find("Second", 1, true))
assert(prompts[1]:find("https://example.com/first", 1, true))
assert(prompts[1]:find("https://example.com/second", 1, true))
answer = "上書き"
assert(saveDynamicSlot("1", "Second", "https://example.com/second"))
assert(writes == 2 and stored["1"].title == "Second")
answer = "キャンセル"
assert(not saveDynamicSlot("1", "Second", "https://example.com/second"))
assert(writes == 2 and #prompts == 3, "occupied slots always require confirmation")
assert(not saveDynamicSlot("0", "Invalid", "https://example.com"))
assert(not saveDynamicSlot("2", "Invalid", "file:///tmp/example"))
assert(writes == 2 and #prompts == 3)
hs.settings.set = function() return false end
assert(not saveDynamicSlot("2", "Failure", "https://example.com"))
assert(alerts[#alerts]:find("失敗", 1, true), "save failures must be visible")
''')

    def test_window_bookmark_cancel_keeps_previous_target(self):
        helper = self.source[self.source.index('local function confirmOverwrite('):
                             self.source.index('local function saveDynamicSlot(')]
        callbacks = self.source[self.source.index('local markedWindowID = nil'):
                                self.source.index('local clipboardHistory = {}')]
        self.run_lua(self.host + helper + '''
local actions, focused, windows, nextID = {}, nil, {}, 1
local function newWindow()
 local id = nextID; nextID = nextID + 1
 local win = {id = function() return id end, focus = function() focused = id end}
 windows[id] = win; return win
end
local active = newWindow()
hs.window = {focusedWindow = function() return active end, get = function(id) return windows[id] end}
local function windowLabel(win) return "Window " .. win:id() end
local function bindWithHelp(_, key, _, _, action) actions[key] = action end
''' + callbacks + '''
actions[","]()
assert(#prompts == 0)
active = newWindow()
actions[","]()
actions["."]()
assert(focused == 1 and #prompts == 1, "cancel must retain the first window")
answer = "上書き"
actions[","]()
actions["."]()
assert(focused == 2 and #prompts == 2)
''')


@unittest.skipUnless(LUA, 'Lua runtime is not installed')
class SecureInputFallback(unittest.TestCase):
    """Option-only hotkeys must stay reachable through the Karabiner URL relay."""

    def run_lua(self, code):
        prelude = 'package.path = %r .. "/?.lua;" .. package.path\n' % str(ROOT / '.hammerspoon')
        result = subprocess.run([LUA, '-'], input=prelude + code, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_relay_dispatches_registered_keys_and_retypes_others(self):
        self.run_lua('''
local bound
hs = {urlevent = {bind = function(name, fn) assert(name == "optionkey", "hs.urlevent lowercases names"); bound = fn end}}
local OptionRelay = require("modules.option_relay")
local typed = {}
local relay = OptionRelay.new({passthrough = function(mods, key) table.insert(typed, table.concat(mods, "+") .. ":" .. key) end}):start()
local calls = {}
assert(relay:register({"alt"}, "G", function() table.insert(calls, "g") end, "app"))
assert(relay:register({"alt", "shift"}, ",", function() table.insert(calls, "shift-comma") end, "init"))
assert(not relay:register({"alt", "ctrl"}, "C", function() end), "Ctrl chords are delivered during Secure Input")
assert(not relay:register({"cmd", "shift"}, "V", function() end))
bound("optionkey", {mods = "alt", key = "g"})
-- "+" in a query string may arrive as a space.
assert(relay:handle({mods = "alt shift", key = "comma"}) == "handled")
assert(calls[1] == "g" and calls[2] == "shift-comma")
assert(relay:handle({mods = "alt", key = "b"}) == "passthrough")
assert(typed[1] == "alt:b", "unassigned keys must type their normal character")
assert(relay:handle({mods = "alt+ctrl", key = "c"}) == "ignored" and #typed == 1)
relay:unregisterOwner("app")
assert(not relay:isRegistered({"alt"}, "g") and relay:isRegistered({"alt", "shift"}, ","))
assert(relay:handle({mods = "alt", key = "g"}) == "passthrough")
assert(relay:register({"alt"}, "x", function() error("boom") end, "app"))
assert(relay:handle({mods = "alt", key = "x"}) == "handled", "a failing action must not break the relay")
''')

    def test_app_shortcuts_follow_reassignment_into_relay(self):
        self.run_lua('''
local stored = {g = {name = "Google Chrome"}, t = {name = "WezTerm"}}
local launched = {}
hs = {
 urlevent = {bind = function() end},
 settings = {get = function() return stored end, set = function(_, v) stored = v; return true end},
 hotkey = {bind = function(_, key, fn) return {delete = function() end} end},
 menubar = {new = function() return {setTitle = function() end, setTooltip = function() end, setMenu = function() end} end},
 alert = {show = function() end},
 application = {launchOrFocus = function(name) table.insert(launched, name); return true end},
 timer = {doAfter = function() end},
}
local relay = require("modules.option_relay").new({passthrough = function() end})
local AppShortcuts = require("modules.app_shortcuts")
local manager = AppShortcuts.new({optionRelay = relay})
manager:rebuildHotkeys()
assert(relay:handle({mods = "alt", key = "g"}) == "handled" and launched[1] == "Google Chrome")
stored = {t = {name = "WezTerm"}}
manager:rebuildHotkeys()
assert(relay:handle({mods = "alt", key = "g"}) == "passthrough", "removed apps must not stay in the relay")
assert(relay:handle({mods = "alt", key = "t"}) == "handled" and launched[2] == "WezTerm")
''')

    def test_secure_input_reports_holder_and_notifies_once(self):
        self.run_lua('''
local enabled, now, alerts, statuses = false, 0, {}, {}
local finished
hs = {
 alert = {show = function(message) table.insert(alerts, message) end},
 application = {applicationForPID = function(pid) assert(pid == 651); return {name = function() return "Discord" end} end},
 task = {new = function(_, callback) return {
   isRunning = function() return false end,
   start = function(self) finished = function() callback(0, '| "kCGSSessionSecureInputPID"=651,"other"=1', "") end; return self end,
 } end},
}
local SecureInput = require("modules.secure_input")
assert(SecureInput.parsePID('"kCGSSessionSecureInputPID"=651') == 651)
assert(SecureInput.parsePID("nothing") == nil)
local watcher = SecureInput.new({
 isEnabled = function() return enabled end,
 now = function() return now end,
 onChange = function(status) table.insert(statuses, status) end,
})
watcher:check()
assert(#statuses == 0)
enabled = true; watcher:check()
assert(statuses[#statuses].enabled and statuses[#statuses].holderName == nil)
finished()
assert(statuses[#statuses].holderName == "Discord" and statuses[#statuses].holderPID == 651)
now = 10; watcher:check()
assert(#alerts == 0, "brief password entry must not alert")
now = 31; watcher:check(); now = 60; watcher:check()
assert(#alerts == 1 and alerts[1]:find("Discord", 1, true), "a long hold alerts once with the holder")
enabled = false; watcher:check()
assert(statuses[#statuses].enabled == false and statuses[#statuses].holderName == nil)
''')
