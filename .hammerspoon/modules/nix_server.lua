-- nix-server（教室の NixOS、Tailscale の中）へ、キー 1 つで画面共有と ssh を開く。
--
-- 画面共有は ~/.local/bin/nix-server-screen（パスワードをキーチェーンか 1Password から読み、
-- sdl-freerdp に渡す）を起こす。すでに sdl-freerdp が動いていれば、新しく開かずにその窓を前に出す。
-- RDP の相手は 1 人ずつなので、2 つ目の接続は 1 つ目を追い出してしまう。
-- ssh は WezTerm の新しい窓で `ssh nix-server`（~/.ssh/config の Host、tailnet.conf で配る）を開く。
local NixServer = {}
NixServer.__index = NixServer

local HOME = os.getenv("HOME")
local SCREEN_SCRIPT = HOME .. "/.local/bin/nix-server-screen"
local WEZTERM = "/Applications/WezTerm.app/Contents/MacOS/wezterm"
local FREERDP_PROCESS = "sdl-freerdp"

function NixServer.new(options)
	local self = setmetatable({}, NixServer)
	options = options or {}
	self.alert = options.alert or hs.alert.show
	self.screenTask = nil
	return self
end

-- 失敗したときだけ 1 行出す。スクリプトは自分の失敗を「nix-server-screen: …」の 1 行で書く。
local function firstScriptError(stderr)
	for line in tostring(stderr or ""):gmatch("[^\r\n]+") do
		local message = line:match("^nix%-server%-screen: (.+)$")
		if message then
			return message
		end
	end
	return nil
end
NixServer.firstScriptError = firstScriptError

function NixServer:runningFreeRDP()
	local output = hs.execute("/usr/bin/pgrep -x " .. FREERDP_PROCESS) or ""
	for pid in output:gmatch("%d+") do
		local app = hs.application.applicationForPID(tonumber(pid))
		if app then
			return app
		end
	end
	return nil
end

function NixServer:openScreen()
	local app = self:runningFreeRDP()
	if app then
		app:unhide()
		app:activate(true)
		return
	end
	-- 接続中で窓がまだ無いあいだに押し直しても、2 本目を起こさない。
	if self.screenTask and self.screenTask:isRunning() then
		return
	end

	self.screenTask = hs.task.new(SCREEN_SCRIPT, function(_, _, stderr)
		self.screenTask = nil
		local message = firstScriptError(stderr)
		if message then
			self.alert("nix-server: " .. message)
		end
	end)
	if not (self.screenTask and self.screenTask:start()) then
		self.screenTask = nil
		self.alert("nix-server: " .. SCREEN_SCRIPT .. " を起動できませんでした")
	end
end

function NixServer:openShell()
	local task = hs.task.new(WEZTERM, function(exitCode)
		if exitCode ~= 0 then
			self.alert("nix-server: WezTerm で ssh を開けませんでした")
		end
	end, { "start", "--", "/usr/bin/ssh", "nix-server" })
	if not (task and task:start()) then
		self.alert("nix-server: WezTerm を起動できませんでした")
		return
	end
	hs.application.launchOrFocus("WezTerm")
end

return NixServer
