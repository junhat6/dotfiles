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

    SECURE_INPUT_HOST = '''
local enabled, now, alerts, statuses = false, 0, {}, {}
local finished, taskArgs
local apps = {}
hs = {
 alert = {show = function(message) table.insert(alerts, message) end},
 application = {applicationForPID = function(pid) return apps[pid] end},
 task = {new = function(path, callback, args) taskArgs = {path, args}; return {
   isRunning = function() return false end,
   start = function(self) finished = function(out) callback(0, out, "") end; return self end,
 } end},
}
local SecureInput = require("modules.secure_input")
local watcher = SecureInput.new({
 isEnabled = function() return enabled end,
 now = function() return now end,
 onChange = function(status) table.insert(statuses, status) end,
})
local function last() return statuses[#statuses] end
'''

    def test_secure_input_reports_holder_and_notifies_once(self):
        self.run_lua(self.SECURE_INPUT_HOST + '''
apps[651] = {name = function() return "Discord" end}
watcher:check()
assert(#statuses == 0)
enabled = true; watcher:check()
assert(last().enabled and last().holderState == "checking")
-- ioreg's full output (90KB+) never finishes through hs.task, so the shell must filter it.
assert(taskArgs[1] == "/bin/sh" and taskArgs[2][2]:find("grep", 1, true))
finished("651\\t/Applications/Discord.app/Contents/MacOS/Discord\\n")
assert(last().holderName == "Discord" and last().holderPID == 651 and last().holderState == "app")
now = 10; watcher:check()
assert(#alerts == 0, "brief password entry must not alert")
now = 31; watcher:check(); now = 60; watcher:check()
assert(#alerts == 1 and alerts[1]:find("Discord", 1, true), "a long hold alerts once with the holder")
assert(alerts[1]:find(SecureInput.EXPLANATION, 1, true), "the alert explains what Secure Input is")
enabled = false; watcher:check()
assert(last().enabled == false and last().holderName == nil)
''')

    def test_secure_input_holder_states_read_as_sentences(self):
        self.run_lua(self.SECURE_INPUT_HOST + '''
assert(SecureInput.parseHolder("") == nil)
local parsed = SecureInput.parseHolder("651\\t\\n")
assert(parsed.pid == 651 and parsed.command == nil, "an empty command means the process has exited")
assert(SecureInput.parseHolder("77\\t/usr/libexec/loginwindow\\n").command == "loginwindow")

local function text(status) status.enabled = true; return SecureInput.describe(status) end
local checking = text({holderState = "checking"})
assert(checking.holder == "どのアプリかを確認中")
assert(not checking.advice:find("確認中", 1, true), "advice must not name a placeholder as an app")
local app = text({holderState = "app", holderName = "Discord", holderPID = 651})
assert(app.holder == "Discord" and app.advice:find("Discord の入力欄", 1, true))
local gone = text({holderState = "gone", holderPID = 651})
assert(gone.holder:find("PID 651", 1, true) and gone.holder:find("終了", 1, true))
assert(text({holderState = "unknown"}).holder == "どのアプリかは分かりません")

-- A recorded PID whose process exited, and a non-app process found only by ps.
local exitedLookups = 0
apps = setmetatable({}, {__index = function(_, pid) if pid == 651 then exitedLookups = exitedLookups + 1 end end})
enabled = true; watcher:check(); finished("651\\t\\n")
assert(last().holderState == "gone" and last().holderPID == 651)
assert(exitedLookups == 0, "an exited PID must not be looked up (LuaSkin logs an ERROR each time)")
now = 40; watcher:check(); finished("77\\t/usr/libexec/loginwindow\\n")
assert(last().holderState == "app" and last().holderName == "loginwindow")
now = 80; watcher:check(); finished("")
assert(last().holderState == "unknown")
''')

    def test_menubar_shows_holder_name_and_explanation(self):
        self.run_lua('''
local title, tooltip
hs = {
 settings = {get = function() return {} end, set = function() return true end},
 hotkey = {bind = function() return {delete = function() end} end},
 menubar = {new = function() return {setTitle = function(_, t) title = t end, setTooltip = function(_, t) tooltip = t end, setMenu = function() end} end},
 alert = {show = function() end},
 application = {frontmostApplication = function() return nil end},
}
local SecureInput = require("modules.secure_input")
local manager = require("modules.app_shortcuts").new({})
manager.menubar = hs.menubar.new()
manager:setSecureInputStatus(nil)
local function menuText()
 local lines = {}
 for _, item in ipairs(manager:buildMenubarMenu()) do table.insert(lines, item.title) end
 return table.concat(lines, "\\n")
end
assert(not menuText():find("セキュア入力", 1, true))
manager:setSecureInputStatus({enabled = true, since = 0, holderState = "checking"})
local checking = menuText()
assert(checking:find("どのアプリかを確認中", 1, true) and not checking:find("確認中 の", 1, true))
assert(checking:find(SecureInput.EXPLANATION, 1, true) and tooltip:find(SecureInput.EXPLANATION, 1, true))
manager:setSecureInputStatus({enabled = true, since = 0, holderState = "app", holderName = "Discord", holderPID = 651})
local named = menuText()
assert(named:find(": Discord", 1, true) and named:find("Discord の入力欄から離れて", 1, true))
assert(not named:find("確認中", 1, true) and title == "⌨︎⚠︎")
manager:setSecureInputStatus({enabled = false})
assert(title == "⌨︎" and not menuText():find("セキュア入力", 1, true))
''')
