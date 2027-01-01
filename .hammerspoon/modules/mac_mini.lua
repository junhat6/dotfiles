-- Mac mini の画面共有を、キー 1 つで開き、mini のターミナルを前に出す。
--
-- 接続先のアドレスはここに書かず、~/.ssh/config の Host mac-mini から読む。
-- パスワードは「画面共有」アプリが覚えているので打たない。
-- （保存した接続 .vncloc は macOS に守られていて、Hammerspoon からは読めない。）
-- すでにつながっていれば、新しく開かずにその窓を前に出す。窓の置き場所（デスクトップ2）は init.lua が決める。
-- ssh だけでよいときは WezTerm の ⌘⌥T（.config/wezterm/wezterm.lua）。
local MacMini = {}
MacMini.__index = MacMini

local SCREEN_SHARING = "com.apple.ScreenSharing"
local SSH_ARGS = { "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "mac-mini", "/usr/bin/open -a Terminal" }

function MacMini.new(options)
	local self = setmetatable({}, MacMini)
	options = options or {}
	self.alert = options.alert or hs.alert.show
	self.place = options.place
	self.terminalTask = nil
	self.placeTimer = nil
	return self
end

-- ssh の設定を読むだけで、接続はしない。
function MacMini:screenURL()
	local config = hs.execute("/usr/bin/ssh -G mac-mini") or ""
	local host = config:match("\nhostname ([%w%.%-]+)")
	local user = config:match("user ([%w%._%-]+)")
	-- Host mac-mini が無いと、ssh は別名をそのまま hostname として返す。
	if not host or host == "mac-mini" or not user then
		return nil
	end
	-- 後ろの指定は「標準」の画面共有。付けないと、つなぐたびに「画面共有タイプを選択」が出る。
	return "vnc://" .. user .. "@" .. host .. "?quality=adaptive&numVirtualDisplays=0"
end

function MacMini:connectedWindow()
	local app = hs.application.get(SCREEN_SHARING)
	for _, window in ipairs(app and app:allWindows() or {}) do
		if (window:title() or ""):find("Mac mini", 1, true) then
			return window
		end
	end
	return nil
end

-- 窓が前に出て、大きさと位置が落ち着いてから置き場所へ動かす。
-- 別のデスクトップにある窓は、そこへ切り替わるまで一覧に出ないので、出てくるまで待つ。
function MacMini:placeWhenReady()
	if not self.place then
		return
	end
	if self.placeTimer then
		self.placeTimer:stop()
	end
	local lastFrame, stableCount, attempts = nil, 0, 0
	self.placeTimer = hs.timer.doEvery(0.15, function()
		attempts = attempts + 1
		local window = self:connectedWindow()
		local focused = hs.window.focusedWindow()
		if window and focused and focused:id() == window:id() then
			local frame = window:frame()
			stableCount = lastFrame and frame:equals(lastFrame) and stableCount + 1 or 0
			lastFrame = frame
		else
			lastFrame, stableCount = nil, 0
		end
		if stableCount >= 3 or attempts >= 100 then
			self.placeTimer:stop()
			self.placeTimer = nil
			if stableCount >= 3 then
				self.place(window)
			end
		end
	end)
end

function MacMini:showTerminal()
	if self.terminalTask and self.terminalTask:isRunning() then
		return
	end
	self.terminalTask = hs.task.new("/usr/bin/ssh", function(exitCode)
		self.terminalTask = nil
		if exitCode ~= 0 then
			self.alert("mini: ターミナルを前に出せませんでした")
		end
	end, SSH_ARGS)
	if not (self.terminalTask and self.terminalTask:start()) then
		self.terminalTask = nil
		self.alert("mini: ssh を起動できませんでした")
	end
end

function MacMini:open()
	-- dotfiles は mini にも配られる。自分自身にはつながない。
	if (hs.host.localizedName() or ""):find("Mac mini", 1, true) then
		self.alert("この Mac が mini です")
		return
	end

	local window = self:connectedWindow()
	if window then
		window:focus()
	else
		local url = self:screenURL()
		if not url then
			self.alert("mini: ~/.ssh/config に Host mac-mini がありません")
			return
		end
		hs.task.new("/usr/bin/open", nil, { url }):start()
	end
	self:placeWhenReady()
	self:showTerminal()
end

return MacMini
