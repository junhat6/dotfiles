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
                                self.source.index('local HoldToQuit = require("modules.hold_to_quit")')]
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

    def test_added_default_replaces_only_the_old_voice_app(self):
        self.run_lua('''
local settings = {}
hs = {
 settings = {get = function(key) return settings[key] end, set = function(key, v) settings[key] = v; return true end},
 alert = {show = function() end},
 menubar = {new = function() return {} end},
}
local function migrate(v)
 settings = {appShortcutBindingsV1 = {v = v}}
 local manager = require("modules.app_shortcuts").new({})
 manager.resolveInstalledBundleID = function() return nil end
 manager:applyAddedDefaultsOnce()
 return manager, settings.appShortcutBindingsV1.v
end
local _, byName = migrate({name = "Amical"})
assert(byName.name == "Typeless" and byName.bundleID == "now.typeless.desktop", "Amical by name moves to Typeless")
local _, byBundle = migrate({name = "Amical 2", bundleID = "ai.amical.desktop"})
assert(byBundle.name == "Typeless", "Amical by bundle ID moves to Typeless")
local manager, other = migrate({name = "Superwhisper", bundleID = "com.example.voice"})
assert(other.name == "Superwhisper", "a user-chosen app keeps Alt + V")
settings.appShortcutBindingsV1.v = {name = "Amical"}
manager:applyAddedDefaultsOnce()
assert(settings.appShortcutBindingsV1.v.name == "Amical", "the replacement runs only once")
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


@unittest.skipUnless(LUA, 'Lua runtime is not installed')
class ExternalDisplayPresentation(unittest.TestCase):
    """Presentation mode must only touch the external screen and undo what it changed."""

    HOST = '''
package.path = %r .. "/?.lua;" .. package.path
local stored, alerts, canvases, caffeinate, opened, menubars = {}, {}, {}, {}, {}, {}
local profiler, watcherFn = "{single}", nil
local function newScreen(id, name, x, w, h)
 local s = {sid = id, label = name, f = {x = x, y = 0, w = w, h = h}}
 function s:id() return self.sid end
 function s:name() return self.label end
 function s:getUUID() return "uuid-" .. self.sid end
 function s:fullFrame() return self.f end
 function s:frame() return self.f end
 function s:toUnitRect(r) local f = self.f; return {x = (r.x - f.x) / f.w, y = (r.y - f.y) / f.h, w = r.w / f.w, h = r.h / f.h} end
 function s:fromUnitRect(u) local f = self.f; return {x = f.x + u.x * f.w, y = f.y + u.y * f.h, w = u.w * f.w, h = u.h * f.h} end
 return s
end
local builtin = newScreen(1, "Built-in Retina Display", 0, 1470, 956)
local projector = newScreen(2, "EPSON PJ", 1470, 1920, 1080)
local visible, primary = {builtin}, builtin
function builtin:setPrimary() primary = self; return true end
function projector:setPrimary() primary = self; return true end
function projector:mirrorOf(other) assert(other == builtin); visible = {builtin}; return true end
function builtin:mirrorOf(other) assert(other == projector); visible = {projector}; primary = projector; return true end
function projector:mirrorStop() if #visible == 1 then visible = {builtin, projector} end; return true end
function builtin:mirrorStop() if #visible == 1 and visible[1] == projector then visible = {builtin, projector}; primary = builtin end; return true end
local function screenOf(frame)
 local cx = frame.x + frame.w / 2
 for _, s in ipairs(visible) do if cx >= s.f.x and cx < s.f.x + s.f.w then return s end end
 return visible[1]
end
local win = {frame_ = {x = 100, y = 100, w = 600, h = 400}}
function win:id() return 42 end
function win:frame() return self.frame_ end
function win:setFrame(f) self.frame_ = f end
function win:screen() return screenOf(self.frame_) end
function win:isStandard() return true end
function win:isFullScreen() return false end
function win:moveToScreen(s) local u = self:screen():toUnitRect(self.frame_); self.frame_ = s:fromUnitRect(u) end
function win:maximize() local s = self:screen(); self.frame_ = {x = s.f.x, y = s.f.y, w = s.f.w, h = s.f.h} end
function win:focus() end
local decoded = {
 ["{single}"] = {SPDisplaysDataType = {{spdisplays_ndrvs = {{spdisplays_mirror = "spdisplays_off"}}}}},
 ["{mirrored}"] = {SPDisplaysDataType = {{spdisplays_ndrvs = {{spdisplays_mirror = "spdisplays_on"}, {spdisplays_mirror = "spdisplays_on"}}}}},
}
hs = {
 settings = {get = function(k) return stored[k] end, set = function(k, v) stored[k] = v end},
 alert = {
  show = function(msg, _, screen) table.insert(alerts, {msg = msg, screen = screen}); return "alert-" .. #alerts end,
  closeSpecific = function(id) alerts[tonumber(id:sub(7))].closed = true end,
 },
 screen = {
  allScreens = function() return visible end,
  primaryScreen = function() return primary end,
  watcher = {new = function(fn) watcherFn = fn; return {start = function() end, stop = function() end} end},
 },
 window = {focusedWindow = function() return win end, get = function(id) return id == 42 and win or nil end},
 canvas = {
  windowLevels = {screenSaver = 1000},
  new = function(frame)
   local c = {frame = frame, shown = false, deleted = false}
   function c:appendElements() return self end
   function c:level(l) self.lvl = l; return self end
   function c:behavior(b) self.beh = b; return self end
   function c:show() self.shown = true; return self end
   function c:delete() self.deleted = true end
   table.insert(canvases, c); return c
  end,
 },
 caffeinate = {set = function(kind, value) assert(kind == "displayIdle"); table.insert(caffeinate, value) end},
 timer = {doAfter = function(_, fn) fn(); return {stop = function() end} end},
 menubar = {new = function()
  local m = {}
  function m:setTitle(t) self.title = t end
  function m:setTooltip() end
  function m:setMenu() end
  function m:delete() self.deleted = true end
  table.insert(menubars, m); return m
 end},
 task = {new = function(_, cb) return {isRunning = function() return false end, start = function(self) cb(0, profiler); return self end} end},
 json = {decode = function(s) return decoded[s] end},
 urlevent = {openURL = function(url) table.insert(opened, url) end},
}
local ExternalDisplay = require("modules.external_display")
local function live(list) local n = 0 for _, c in ipairs(list) do if c.shown and not c.deleted then n = n + 1 end end return n end
local function lastAlert() return alerts[#alerts] end
local function near(a, b) return math.abs(a - b) < 0.5 end
local function connect() visible = {builtin, projector}; watcherFn() end
local function disconnect() visible = {builtin}; watcherFn() end
''' % str(ROOT / '.hammerspoon')

    def run_lua(self, code):
        result = subprocess.run([LUA, '-'], input=self.HOST + code, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_nothing_happens_without_an_external_screen(self):
        self.run_lua('''
local display = ExternalDisplay.new():start()
display:togglePresentation()
assert(lastAlert().msg == "外部ディスプレイがありません" and display.session == nil)
assert(#caffeinate == 0 and #menubars == 0)
assert(not display:toggleBlackout() and #canvases == 0, "the only screen must never be blacked out")
-- Lid closed with one monitor: that monitor is the user's own screen.
visible, primary = {projector}, projector
assert(not display:toggleBlackout() and #canvases == 0)
''')

    def test_present_blackout_reload_and_unplug_restores_everything(self):
        self.run_lua('''
local display = ExternalDisplay.new():start()
connect()
assert(lastAlert().msg:find("⌥⌃P", 1, true) and lastAlert().screen == builtin, "a new screen gets one hint on the local screen")
local hints = #alerts
disconnect(); connect()
assert(#alerts == hints, "a screen seen before must not repeat the hint")

display:togglePresentation()
assert(win:screen() == projector and win.frame_.w == 1920, "the focused window goes to the projector, maximized")
assert(caffeinate[#caffeinate] == true and menubars[1].title == "▶︎ 発表中")
assert(lastAlert().screen == builtin, "alerts stay on the local screen")
assert(stored.externalDisplaySessionV1.targetUUID == "uuid-2")

assert(display:toggleBlackout())
assert(live(canvases) == 1 and canvases[1].frame == projector.f and canvases[1].lvl == 1000)
assert(menubars[1].title == "■ 発表中")

-- Hammerspoon reloads (e.g. a dotfiles pull) in the middle of the talk.
display:stop()
assert(live(canvases) == 0)
local reloaded = ExternalDisplay.new():start()
assert(live(canvases) == 1 and reloaded.session and reloaded.blackout, "state survives a reload")
assert(caffeinate[#caffeinate] == true)

disconnect()
assert(reloaded.session == nil and not reloaded.blackout and live(canvases) == 0)
assert(caffeinate[#caffeinate] == false)
assert(near(win.frame_.x, 100) and near(win.frame_.y, 100) and near(win.frame_.w, 600), "the window returns to where it was")
assert(stored.externalDisplaySessionV1 == nil and not stored.externalDisplayBlackoutV1)
assert(lastAlert().msg:find("外れた", 1, true))
''')

    def test_primary_is_moved_to_the_local_screen_and_restored(self):
        self.run_lua('''
visible, primary = {builtin, projector}, projector
local display = ExternalDisplay.new():start()
display:togglePresentation()
assert(primary == builtin, "notifications and the menu bar must stay on the local screen")
display:togglePresentation()
assert(primary == projector and near(win.frame_.x, 100), "ending restores the previous primary screen and window")
-- If the user changed the primary screen during the talk, leave it alone.
display:togglePresentation(); primary = projector; projector:setPrimary()
local touched = false
function projector:setPrimary() touched = true; primary = self; return true end
display:togglePresentation()
assert(not touched)
''')

    # 仮想の時計。macOS の反映の遅れ（system_profiler・ミラー解除・主画面の切り替え）を時刻で置き、
    # キーを押してから結果が出るまでの待ちを測る。実機の秒数ではなく、こちらが足した待ちの量を見る。
    CLOCK = """
local now, seq, queue = 0, 0, {}
hs.timer.doAfter = function(seconds, fn)
 seq = seq + 1
 local t = {at = now + seconds, seq = seq, fn = fn}
 function t:stop() self.stopped = true end
 table.insert(queue, t); return t
end
local function run(limit)
 while true do
  table.sort(queue, function(a, b) if a.at ~= b.at then return a.at < b.at end return a.seq < b.seq end)
  local t = queue[1]
  if not t or t.at > limit then return end
  table.remove(queue, 1); now = t.at
  if not t.stopped then t.fn() end
 end
end
local PROFILER_SECONDS = 0.3
hs.task.new = function(_, cb)
 return {isRunning = function() return false end, terminate = function() end,
  start = function(self) hs.timer.doAfter(PROFILER_SECONDS, function() cb(0, profiler) end); return self end}
end
local function alertAt(msg) for _, a in ipairs(alerts) do if a.msg == msg then return a.at end end end
local show = hs.alert.show
hs.alert.show = function(...) local id = show(...); alerts[#alerts].at = now; return id end
"""

    def test_waits_end_as_soon_as_macos_has_switched(self):
        self.run_lua(self.CLOCK + r"""
-- 押した時点での問い合わせ・待ち・表示を数える。切替（mirrorOf / mirrorStop）より前には何もしない。
local spawned, log = 0, {}
local newTask = hs.task.new
hs.task.new = function(...) spawned = spawned + 1; return newTask(...) end
local show2 = hs.alert.show
hs.alert.show = function(msg, ...) table.insert(log, "alert:" .. msg); return show2(msg, ...) end
local function press(fn) log, spawned = {}, 0; fn() end

visible = {builtin, projector}
local display = ExternalDisplay.new():start()
run(1)
assert(display.displays and display.displays.count == 1, "the layout is read in the background at start")

-- 拡張 → 内 ← 外（Shift + D）：押したその場で mirrorOf を呼び、表示はその後。
local mirrorOf = builtin.mirrorOf
function builtin:mirrorOf(other) table.insert(log, "mirrorOf@" .. now); return mirrorOf(self, other) end
press(function() display:toggleMirrorExternal() end)
assert(log[1] == "mirrorOf@" .. now and log[2] == "alert:内 ← 外", table.concat(log, ","))
assert(spawned == 0 and #queue == 0, "no system_profiler and no timer before or after the switch")

-- ミラー → 拡張：覚えている状態で決め、押したその場で mirrorStop を呼ぶ。macOS が外を出すのは 0.6 秒後とする。
-- ミラーにしたのは手元の画面（外を写している）なので、覚えたその画面から解除する。
assert(#visible == 1 and visible[1] == projector and display.mirroredScreens[1] == builtin, "the built-in mirrors the external, so the external keeps its mode")
function builtin:mirrorStop() table.insert(log, "mirrorStop@" .. now); hs.timer.doAfter(0.6, function() visible = {builtin, projector}; primary = builtin end); return true end
local visibleStops = 0
function projector:mirrorStop() visibleStops = visibleStops + 1; return true end
press(function() display:toggleMirrorExternal() end)
local pressedAt = now
assert(log[1] == "mirrorStop@" .. now and log[2] == "alert:切り替え中…", table.concat(log, ","))
assert(spawned == 0, "no system_profiler on the key press")
assert(visibleStops == 0, "the remembered screen is enough; no second reconfiguration")
run(10)
assert(alertAt("拡張") - pressedAt <= 0.6 + 0.05 + 1e-9, "extend is reported right after macOS shows the screen")

-- 再読み込み直後などで覚えていなければ、見えている画面から解除し、system_profiler は並行して読む。
visible = {builtin}; display.mirroredScreens = {}; display.displays = nil
function builtin:mirrorStop() table.insert(log, "mirrorStop@" .. now); hs.timer.doAfter(0.6, function() visible = {builtin, projector} end); return true end
profiler = "{mirrored}"
press(function() display:toggleMirror() end)
assert(log[1] == "mirrorStop@" .. now and spawned == 1, table.concat(log, ","))
run(20)

-- 外部がないことが分かっていれば、問い合わせずにすぐ知らせ、ディスプレイ設定は開かない。
alerts = {}
profiler = "{single}"; disconnect(); run(30)
function builtin:mirrorStop() table.insert(log, "mirrorStop@" .. now); return true end
press(function() display:toggleMirror() end)
assert(log[1] == "alert:外部ディスプレイがありません" and spawned == 0 and #opened == 0, table.concat(log, ","))

-- 主画面の切り替え：macOS が主画面を替えるのは 0.1 秒後とする。ウィンドウはそれが見えた時点で動く。
alerts, visible, primary = {}, {builtin, projector}, projector
connect(); run(40)
function builtin:setPrimary() hs.timer.doAfter(0.1, function() primary = builtin end); return true end
win.frame_ = {x = 100, y = 100, w = 600, h = 400}
display:togglePresentation(); run(50)
assert(display.session and win:screen() == projector, "the window still goes out")
""")

    def test_three_ways_to_show_the_screens(self):
        self.run_lua(r"""
-- D は拡張 ⇄ 外 ← 内、Shift + D は拡張 ⇄ 内 ← 外。外 ← 内の前に、外のモードを同じ値で寄せる。
local modes = {}
function projector:currentMode() return {w = 2560, h = 1440, scale = 1, freq = 100, depth = 8} end
function projector:setMode(w, h, scale, freq, depth) table.insert(modes, w .. "x" .. h .. "@" .. scale .. " " .. freq); return true end
local order = {}
local mirrorOf = projector.mirrorOf
function projector:mirrorOf(other) table.insert(order, #modes); return mirrorOf(self, other) end
visible = {builtin, projector}
local display = ExternalDisplay.new():start()
assert(display:mirrorState() == "extend")

display:toggleMirror()
assert(display:mirrorState() == "showLocal" and lastAlert().msg == "外 ← 内")
assert(modes[1] == "2560x1440@1 100" and order[1] == 1, "the external mode is settled before mirroring")

-- 外 ← 内から Shift + D で内 ← 外へ（拡張を経て替える。途中の「拡張」は出さない）。
local before = #alerts
display:toggleMirrorExternal()
assert(display:mirrorState() == "showExternal" and lastAlert().msg == "内 ← 外")
for i = before + 1, #alerts do assert(alerts[i].msg ~= "拡張") end
assert(#modes == 1, "showing the external on the built-in leaves the external mode alone")

-- 内 ← 外から D でも Shift + D でも拡張に戻る。
display:toggleMirror()
assert(display:mirrorState() == "extend" and lastAlert().msg == "拡張")
display:toggleMirrorExternal(); display:toggleMirrorExternal()
assert(display:mirrorState() == "extend" and lastAlert().msg == "拡張")
""")

    def test_mirror_toggle_and_presenting_from_a_mirrored_state(self):
        self.run_lua('''
visible = {builtin, projector}
local display = ExternalDisplay.new():start()
display:toggleBlackout()
display:toggleMirror()
assert(#visible == 1 and visible[1] == builtin and lastAlert().msg == "外 ← 内", "D mirrors the built-in onto the external")
assert(live(canvases) == 0 and not display.blackout, "mirroring drops the overlay")
profiler = "{mirrored}"
display:togglePresentation()
assert(#visible == 2 and display.session and win:screen() == projector, "presenting from mirror switches to extend first")
display:togglePresentation()
display:toggleMirror(); display:toggleMirror()
assert(#visible == 2 and lastAlert().msg == "拡張")
-- An unmirror that macOS ignores sends the user to Displays settings.
function projector:mirrorStop() return true end
display:toggleMirror(); display.mirroredScreens = {}
display:toggleMirror()
assert(#visible == 1 and opened[1]:find("Displays", 1, true))
''')


@unittest.skipUnless(LUA, 'Lua runtime is not installed')
class NixServerShortcuts(unittest.TestCase):
    """Alt + R reuses an open RDP window and only speaks up on the script's own failures."""

    def test_screen(self):
        code = '''
package.path = %r .. "/?.lua;" .. package.path
local alerts, tasks, pgrepOut = {}, {}, ""
local rdp = {activated = false}
function rdp:unhide() end
function rdp:activate() self.activated = true end
hs = {
 alert = {show = function(m) table.insert(alerts, m) end},
 execute = function(cmd) assert(cmd:find("pgrep", 1, true)); return pgrepOut end,
 application = {
  applicationForPID = function(pid) return pid == 42 and rdp or nil end,
  launchOrFocus = function() end,
 },
 task = {new = function(path, cb, args)
  local t = {path = path, cb = cb, args = args, running = true}
  function t:start() return self end
  function t:isRunning() return self.running end
  table.insert(tasks, t); return t
 end},
}
local ns = require("modules.nix_server").new()
ns:openScreen()
assert(#tasks == 1 and tasks[1].path:find("/.local/bin/nix-server-screen", 1, true))
ns:openScreen()
assert(#tasks == 1, "pressing again while connecting must not start a second session")
tasks[1].running = false; tasks[1].cb(0, "", "[WARN] FreeRDP noise\\n")
assert(#alerts == 0, "FreeRDP output alone is not an error to show")
ns:openScreen(); tasks[2].running = false
tasks[2].cb(1, "", "x\\nnix-server-screen: 1Password からパスワードを読めませんでした\\n")
assert(alerts[1] == "nix-server: 1Password からパスワードを読めませんでした", alerts[1])
pgrepOut = "42\\n"
ns:openScreen()
assert(rdp.activated and #tasks == 2, "an open RDP window is brought forward instead of reconnecting")
''' % str(ROOT / '.hammerspoon')
        result = subprocess.run([LUA, '-'], input=code, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
