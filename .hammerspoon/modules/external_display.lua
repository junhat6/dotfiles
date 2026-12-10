-- 外部ディスプレイ（プロジェクター・会議室のモニター）で発表するときの操作をまとめる。
--
-- 「手元の画面」は内蔵ディスプレイ（なければ主画面）、それ以外を「外の画面」と呼ぶ。
-- 発表モードは、手元を自分用・外を見せる用に分ける拡張表示を前提にする。
--   * 手元を主画面にしておくと、通知・メニューバー・新しいウィンドウは手元に出て、外には映らない
--   * 終えるとき・外部ディスプレイを外したときは、このモードで変えたものだけを元に戻す
-- 黒くする機能は外の画面の上に黒い窓を重ねるだけで、ディスプレイの電源や接続は切らない。
-- 状態は hs.settings に残し、Hammerspoon の再読み込み後も黒画面と発表モードを引き継ぐ。
local ExternalDisplay = {}
ExternalDisplay.__index = ExternalDisplay

local SESSION_KEY = "externalDisplaySessionV1"
local BLACKOUT_KEY = "externalDisplayBlackoutV1"
local SEEN_KEY = "externalDisplaySeenV1"
local DISPLAYS_SETTINGS_URL = "x-apple.systempreferences:com.apple.Displays-Settings.extension"
-- 画面の切り替わりを確かめる間隔と回数。決め打ちで長く待たず、変わったのが見えた時点で進める。
local POLL_SECONDS = 0.05
local EXTERNAL_WAIT_POLLS = 60 -- 3 秒
local PRIMARY_WAIT_POLLS = 10 -- 0.5 秒
-- 表示を出してから重い処理に入るまでの間。1 フレーム（60Hz で約 17ms）を確実に挟む。
local PAINT_SECONDS = 0.02

-- 内蔵ディスプレイの名前は macOS の言語設定で変わる。
function ExternalDisplay.isBuiltin(screen)
	local name = screen:name() or ""
	return name:find("Built%-in") ~= nil or name:find("内蔵") ~= nil
end

-- 手元の画面と外の画面に分ける。蓋を閉じて外部だけで使うときは主画面を手元とみなす。
function ExternalDisplay.classify(screens, primary)
	local localScreen = nil
	for _, screen in ipairs(screens) do
		if ExternalDisplay.isBuiltin(screen) then
			localScreen = screen
			break
		end
	end
	localScreen = localScreen or primary or screens[1]
	local externals = {}
	for _, screen in ipairs(screens) do
		if localScreen and screen:id() ~= localScreen:id() then
			table.insert(externals, screen)
		end
	end
	return localScreen, externals
end

-- system_profiler SPDisplaysDataType -json の出力から、つながっている画面の数とミラーの有無を読む。
-- ミラー中は hs.screen.allScreens() に 1 枚しか出ないため、外部の有無はこちらで確かめる。
function ExternalDisplay.parseDisplays(output)
	-- JSON でないものを渡すと LuaSkin がコンソールに ERROR を出すので、先に弾く。
	if type(output) ~= "string" or not output:match("^%s*{") then
		return nil
	end
	local succeeded, data = pcall(hs.json.decode, output)
	if not succeeded or type(data) ~= "table" or type(data.SPDisplaysDataType) ~= "table" then
		return nil
	end
	local count, mirrored = 0, false
	for _, gpu in ipairs(data.SPDisplaysDataType) do
		for _, display in ipairs(type(gpu.spdisplays_ndrvs) == "table" and gpu.spdisplays_ndrvs or {}) do
			count = count + 1
			if display.spdisplays_mirror == "spdisplays_on" then
				mirrored = true
			end
		end
	end
	return { count = count, mirrored = mirrored }
end

local function findScreen(uuid)
	if not uuid then
		return nil
	end
	for _, screen in ipairs(hs.screen.allScreens()) do
		if screen:getUUID() == uuid then
			return screen
		end
	end
	return nil
end

local function contains(screens, screen)
	for _, candidate in ipairs(screens) do
		if screen and candidate:id() == screen:id() then
			return true
		end
	end
	return false
end

function ExternalDisplay.new(options)
	options = options or {}
	local self = setmetatable({}, ExternalDisplay)
	-- 画面の付け外しの直後は接続が揺れることがあるので、落ち着いてから判断する。
	self.settleSeconds = options.settleSeconds or 1.5
	self.session = nil
	self.blackout = false
	self.canvases = {}
	self.mirroredScreens = {}
	self.timers = {}
	self.menubar = nil
	self.watcher = nil
	self.task = nil
	-- system_profiler で読んだ画面の数とミラーの有無。画面の構成が変わるたびに裏で読み直し、
	-- ⌥⌃D を押した時点では問い合わせずにこれを使う。nil は「まだ分からない」。
	self.displays = nil
	self.displayWaiters = {}
	self.displaysStale = false
	return self
end

function ExternalDisplay:screens()
	return ExternalDisplay.classify(hs.screen.allScreens(), hs.screen.primaryScreen())
end

-- 知らせは手元の画面に出す。前面のウィンドウが外にあっても、外には映さない。
function ExternalDisplay:notify(message, seconds)
	self:clearProgress()
	local localScreen = self:screens()
	hs.alert.show(message, nil, localScreen, seconds or 2)
end

-- ミラー・主画面の切り替えは、macOS が終えるまで Hammerspoon を止める。
-- 押したのが届いたと分かるよう、その前に手元へ短く出す。フェードインは省き、次の知らせで消す。
function ExternalDisplay:progress()
	self:clearProgress()
	self.progressAlert = hs.alert.show("切り替え中…", { fadeInDuration = 0 }, self:screens(), 5)
end

function ExternalDisplay:clearProgress()
	if self.progressAlert then
		hs.alert.closeSpecific(self.progressAlert, 0)
		self.progressAlert = nil
	end
end

-- 表示を出してから重い処理に入る。同じ呼び出しの中で続けると、表示が描かれる前に止まる。
function ExternalDisplay:afterPaint(fn)
	return self:after(PAINT_SECONDS, fn)
end

function ExternalDisplay:after(seconds, fn)
	local timer
	timer = hs.timer.doAfter(seconds, function()
		if timer then
			self.timers[timer] = nil
		end
		fn()
	end)
	if timer then
		self.timers[timer] = true
	end
	return timer
end

function ExternalDisplay:save()
	hs.settings.set(SESSION_KEY, self.session)
	hs.settings.set(BLACKOUT_KEY, self.blackout or nil)
end

function ExternalDisplay:status()
	local _, externals = self:screens()
	return {
		presenting = self.session ~= nil,
		blackout = self.blackout,
		externals = #externals,
	}
end

-- =============================================================================
-- 表示：使っている間だけメニューバーに出す
-- =============================================================================
function ExternalDisplay:menubarTitle()
	if self.session and self.blackout then
		return "■ 発表中"
	elseif self.session then
		return "▶︎ 発表中"
	elseif self.blackout then
		return "■ 外は黒"
	end
	return nil
end

function ExternalDisplay:updateMenubar()
	local title = self:menubarTitle()
	if not title then
		if self.menubar then
			self.menubar:delete()
			self.menubar = nil
		end
		return
	end
	if not self.menubar then
		self.menubar = hs.menubar.new()
		if not self.menubar then
			return
		end
	end
	self.menubar:setTitle(title)
	self.menubar:setTooltip(self.blackout and "外の画面に黒い窓を重ねています" or "外部ディスプレイで発表中")
	self.menubar:setMenu(function()
		return self:menuItems()
	end)
end

function ExternalDisplay:menuItems()
	return {
		{
			title = (self.session and "発表を終える" or "発表を始める") .. "  ⌥⌃P",
			fn = function() self:togglePresentation() end,
		},
		{
			title = (self.blackout and "外の画面を戻す" or "外の画面を黒くする") .. "  ⌥⌃B",
			fn = function() self:toggleBlackout() end,
		},
		{
			title = "拡張 ⇄ ミラー（外 ← 内）  ⌥⌃D",
			fn = function() self:toggleMirror() end,
		},
		{
			title = "拡張 ⇄ ミラー（内 ← 外）  ⌥⌃⇧D",
			fn = function() self:toggleMirrorExternal() end,
		},
	}
end

-- 統合パレットに並べる項目。
function ExternalDisplay:paletteChoices()
	return {
		{
			text = self.session and "発表を終える" or "発表を始める（外部ディスプレイ）",
			subText = "Alt + Ctrl + P — 拡張表示・ウィンドウを外へ・スリープ防止、終えると元に戻す",
			action = function() self:togglePresentation() end,
		},
		{
			text = self.blackout and "外の画面を戻す" or "外の画面を一時的に黒くする",
			subText = "Alt + Ctrl + B — 手元はそのまま操作できる",
			action = function() self:toggleBlackout() end,
		},
		{
			text = "拡張 ⇄ ミラー（外の画面が手元を写す）",
			subText = "Alt + Ctrl + D — 発表でふだん使う向き",
			action = function() self:toggleMirror() end,
		},
		{
			text = "拡張 ⇄ ミラー（手元の画面が外を写す）",
			subText = "Alt + Ctrl + Shift + D — 外が主画面になる",
			action = function() self:toggleMirrorExternal() end,
		},
	}
end

-- =============================================================================
-- 黒画面：外の画面にだけ黒い窓を重ねる
-- =============================================================================
function ExternalDisplay:clearCanvases()
	for _, canvas in ipairs(self.canvases) do
		pcall(function() canvas:delete() end)
	end
	self.canvases = {}
end

function ExternalDisplay:drawCanvases(externals)
	self:clearCanvases()
	for _, screen in ipairs(externals) do
		local canvas = hs.canvas.new(screen:fullFrame())
		if canvas then
			canvas:appendElements({
				type = "rectangle",
				action = "fill",
				fillColor = { red = 0, green = 0, blue = 0, alpha = 1 },
			})
			-- メニューバー・Dock・フルスクリーンのアプリより上に、どのデスクトップでも出す。
			canvas:level(hs.canvas.windowLevels.screenSaver)
			canvas:behavior({ "canJoinAllSpaces", "stationary", "fullScreenAuxiliary" })
			canvas:show()
			table.insert(self.canvases, canvas)
		end
	end
end

-- 黒くするのは外の画面だけ。手元しか見えない（ミラー中・外部なし）ときは何もしない。
function ExternalDisplay:setBlackout(enabled, quiet)
	if enabled then
		local _, externals = self:screens()
		if #externals == 0 then
			self:notify("黒くできる外の画面がありません（ミラー中は ⌥⌃D で拡張に）")
			return false
		end
		self:drawCanvases(externals)
		self.blackout = true
	else
		self:clearCanvases()
		self.blackout = false
	end
	self:save()
	self:updateMenubar()
	if not quiet then
		self:notify(enabled and "外の画面を黒くしました" or "外の画面を戻しました")
	end
	return true
end

function ExternalDisplay:toggleBlackout()
	return self:setBlackout(not self.blackout)
end

-- =============================================================================
-- ミラー／拡張
-- =============================================================================
-- 読み終えたら self.displays を更新し、待っている callback をすべて呼ぶ。
-- 読んでいる途中なら新しく起動せず、その答えを一緒に待つ。
function ExternalDisplay:readDisplays(callback)
	if callback then
		table.insert(self.displayWaiters, callback)
	end
	if self.task and self.task:isRunning() then
		return
	end
	local function finish(displays)
		self.displays = displays
		local waiters = self.displayWaiters
		self.displayWaiters = {}
		for _, waiter in ipairs(waiters) do
			waiter(displays)
		end
	end
	self.task = hs.task.new("/usr/sbin/system_profiler", function(_, stdout)
		self.task = nil
		-- 読んでいる間に画面の構成が変わったら、その答えは古いので読み直す。
		if self.displaysStale then
			self.displaysStale = false
			self:readDisplays()
			return
		end
		finish(ExternalDisplay.parseDisplays(stdout))
	end, { "SPDisplaysDataType", "-json" })
	if not self.task or not self.task:start() then
		self.task = nil
		finish(nil)
	end
end

-- 画面の構成が変わったとき（hs.screen.watcher）に呼ぶ。覚えた答えを捨て、裏で読み直す。
function ExternalDisplay:refreshDisplays()
	self.displays = nil
	if self.task and self.task:isRunning() then
		self.displaysStale = true
	end
	self:readDisplays()
end

-- 外の画面が見えるようになるまで待つ（最長 3 秒）。done(true) は拡張に戻った、done(false) は戻らなかった。
-- cancelled() が true を返したら、done を呼ばずにやめる。
function ExternalDisplay:waitForExternal(done, cancelled, attempts)
	attempts = attempts or 0
	if cancelled and cancelled() then
		return
	end
	local _, externals = self:screens()
	if #externals > 0 then
		done(true)
	elseif attempts >= EXTERNAL_WAIT_POLLS then
		done(false)
	else
		self:after(POLL_SECONDS, function()
			self:waitForExternal(done, cancelled, attempts + 1)
		end)
	end
end

-- 主画面が uuid の画面に替わったのが見えたら fn を呼ぶ（最長 0.5 秒で見切る）。
-- 替えた直後は画面の座標が古いことがあるため、ウィンドウはその後で動かす。
function ExternalDisplay:whenPrimary(uuid, fn, attempts)
	attempts = attempts or 0
	local primary = hs.screen.primaryScreen()
	if (primary and primary:getUUID() == uuid) or attempts >= PRIMARY_WAIT_POLLS then
		fn()
	else
		self:after(POLL_SECONDS, function()
			self:whenPrimary(uuid, fn, attempts + 1)
		end)
	end
end

local function stopVisibleMirrors()
	for _, screen in ipairs(hs.screen.allScreens()) do
		pcall(function() screen:mirrorStop() end)
	end
end

function ExternalDisplay:stopMirror(done, cancelled)
	-- このモジュールでミラーにした画面は、見えなくなった後も記憶した hs.screen で解除できる。
	-- mirrorStop は 1 回ごとに macOS へ画面の構成を出し直すので、記憶した画面で解除できたら、
	-- 見えている画面には重ねて呼ばない。記憶がない（再読み込み後・自分でミラーにした）ときは、
	-- 見えている画面から解除する。記憶した画面で外が出てこなければ、見えている画面からも試す。
	local stopped = false
	for _, screen in ipairs(self.mirroredScreens) do
		local succeeded, result = pcall(function() return screen:mirrorStop() end)
		stopped = stopped or (succeeded and result and true or false)
	end
	if not stopped then
		stopVisibleMirrors()
	end
	self.mirroredScreens = {}
	local function giveUpOrRetry(extended)
		if not extended and stopped then
			stopped = false
			stopVisibleMirrors()
			self:waitForExternal(giveUpOrRetry, cancelled)
			return
		end
		if not extended then
			self:notify("ミラーを解除できませんでした。ディスプレイ設定で「拡張」を選んでください", 4)
			hs.urlevent.openURL(DISPLAYS_SETTINGS_URL)
		end
		if done then
			done(extended)
		end
	end
	self:waitForExternal(giveUpOrRetry, cancelled)
end

-- 外部が見えないのは、つながっていないか、ミラー中のどちらか。
-- 押した時点では問い合わせず、画面の構成が変わるたびに裏で読んだ答え（self.displays）で決める。
-- まだ読めていないときは解除を先に呼び、system_profiler は並行して読み、
-- 外部がないと分かった時点で待つのをやめる。外部がなければ解除しても何も変わらない。
function ExternalDisplay:extendFromMirror(done)
	local known = self.displays
	if known and known.count <= 1 and not known.mirrored then
		self:notify("外部ディスプレイがありません")
		return
	end
	local finished = false
	local function isFinished()
		return finished
	end
	self:stopMirror(function(extended)
		finished = true
		if extended then
			local _, externals = self:screens()
			self.displays = { count = 1 + #externals, mirrored = false }
		end
		done(extended)
	end, isFinished)
	if finished then
		return
	end
	-- 解除を呼んだ後に出す。macOS が外の画面を出すまでの間、押したのが届いたと分かるように。
	self:progress()
	if not known then
		self:readDisplays(function(displays)
			if not finished and displays and displays.count <= 1 and not displays.mirrored then
				finished = true
				self:notify("外部ディスプレイがありません")
			end
		end)
	end
end

-- 映し方は 3 つ。表示の文言はこの 3 つだけにする。
--   extend        拡張（ミラーなし）
--   showLocal     外 ← 内：外の画面が手元を写す（手元が主）。発表で一番使う
--   showExternal  内 ← 外：手元の画面が外を写す（外が主）
ExternalDisplay.LABELS = { extend = "拡張", showLocal = "外 ← 内", showExternal = "内 ← 外" }

-- 今の映し方を、押した時点では問い合わせずに決める。外が見えていれば拡張。
-- 見えなければミラー中か外部なしで、手元（内蔵）が見えていれば外 ← 内、外だけ見えていれば内 ← 外。
function ExternalDisplay:mirrorState()
	local _, externals = self:screens()
	if #externals > 0 then
		return "extend"
	end
	for _, screen in ipairs(hs.screen.allScreens()) do
		if ExternalDisplay.isBuiltin(screen) then
			return "showLocal"
		end
	end
	return "showExternal"
end

-- 外の画面のモードを、同じ解像度・同じリフレッシュレートのまま「既定」の印のない方へ寄せる。
-- macOS は外部ディスプレイに既定の印の付いたモードを選ぶが（Air と 27 インチのモニターで ID 85）、
-- そのモードだと、外 ← 内のミラーにするたびに外の映像リンクを落として張り直し、
-- モニターが映像をつかみ直すまで数秒真っ黒になる。印のない同じモード（ID 84）なら、
-- ミラーにしても戻してもリンクは落ちない。hs.screen:setMode に今と同じ値を渡すと印のない方が選ばれ、
-- すでにそうなっていれば何もしない（6ms）。寄せるときだけ一度リンクが落ちる。
local function settleExternalMode(screen)
	pcall(function()
		local mode = screen:currentMode()
		if mode then
			screen:setMode(mode.w, mode.h, mode.scale, mode.freq, mode.depth)
		end
	end)
end

-- 拡張からミラーにする。押したらすぐ切替を呼ぶ。表示は切替の後に回す（切替の間は Hammerspoon が止まり、先に出しても描かれない）。
function ExternalDisplay:mirror(direction)
	local localScreen, externals = self:screens()
	-- ミラーにすると外の画面は手元と同じになるので、黒い窓は残さない。
	-- 黒い窓を残したままミラーにすると、行き場をなくした窓が手元に出るので、切替の前に消す。
	if self.blackout then
		self:setBlackout(false, true)
	end
	local mirrored = true
	if direction == "showExternal" and #externals == 1 then
		-- 手元は 1 枚しか写せないので、外が 1 枚のときだけ。外のモードは替わらず、リンクも落ちない。
		local succeeded, result = pcall(function() return localScreen:mirrorOf(externals[1]) end)
		if succeeded and result then
			table.insert(self.mirroredScreens, localScreen)
		else
			mirrored = false
		end
	else
		direction = "showLocal"
		for _, screen in ipairs(externals) do
			settleExternalMode(screen)
			local succeeded, result = pcall(function() return screen:mirrorOf(localScreen) end)
			if succeeded and result then
				table.insert(self.mirroredScreens, screen)
			else
				mirrored = false
			end
		end
	end
	if mirrored then
		self.displays = { count = 1 + #externals, mirrored = true }
	end
	self:notify(mirrored and ExternalDisplay.LABELS[direction] or "ミラーにできませんでした")
end

-- ミラーから拡張に戻す。then_ があれば、戻った後に続けて呼ぶ（知らせはそちらに任せる）。
function ExternalDisplay:extend(then_)
	self:extendFromMirror(function(extended)
		if extended and then_ then
			then_()
		elseif extended then
			self:notify(ExternalDisplay.LABELS.extend)
		end
	end)
end

-- Alt + Ctrl + D：拡張 ⇄ 外 ← 内。一番使う外 ← 内に 1 回で行き、1 回で戻る。
-- 内 ← 外のときに押しても拡張に戻る。
function ExternalDisplay:toggleMirror()
	if self:mirrorState() == "extend" then
		self:mirror("showLocal")
	else
		self:extend()
	end
end

-- Alt + Ctrl + Shift + D：拡張 ⇄ 内 ← 外。外 ← 内のときに押すと内 ← 外へ替える。
function ExternalDisplay:toggleMirrorExternal()
	local state = self:mirrorState()
	if state == "extend" then
		self:mirror("showExternal")
	elseif state == "showExternal" then
		self:extend()
	else
		self:extend(function()
			self:mirror("showExternal")
		end)
	end
end

-- =============================================================================
-- 発表モード
-- =============================================================================
-- ウィンドウの位置は画面に対する割合で残す。主画面を替えると座標の原点が動くため。
local function windowPlacement(win)
	local screen = win:screen()
	if not screen then
		return nil
	end
	local unit = screen:toUnitRect(win:frame())
	return {
		screenUUID = screen:getUUID(),
		unit = { x = unit.x, y = unit.y, w = unit.w, h = unit.h },
	}
end

function ExternalDisplay:beginPresentation(localScreen, externals)
	local win = hs.window.focusedWindow()
	local target = externals[1]
	if win and contains(externals, win:screen()) then
		target = win:screen()
	end

	local session = { targetUUID = target:getUUID(), startedAt = os.time() }
	local primary = hs.screen.primaryScreen()
	local primaryChanged = false
	if primary and primary:id() ~= localScreen:id() and localScreen:setPrimary() then
		session.previousPrimaryUUID = primary:getUUID()
		session.localUUID = localScreen:getUUID()
		primaryChanged = true
	end

	local movable = win and win:isStandard() and not win:isFullScreen()
	if movable then
		session.windowID = win:id()
		session.window = windowPlacement(win)
		local function moveOut()
			local current = findScreen(session.targetUUID)
			if current then
				win:moveToScreen(current, false, true, 0)
				win:maximize(0)
				win:focus()
			end
		end
		if primaryChanged then
			self:whenPrimary(session.localUUID, moveOut)
		else
			moveOut()
		end
	end

	-- Capsomnia（蓋を閉じたときのスリープ防止）とは別に、発表中だけ画面が暗くならないようにする。
	-- pmset は変えず、Hammerspoon が持つ一時的な要求なので、終了・再読み込みで自然に外れる。
	hs.caffeinate.set("displayIdle", true)

	self.session = session
	self:save()
	self:updateMenubar()
	self:notify("発表中 — ⌥⌃B で外を黒く、⌥⌃P で終える", 3)
end

function ExternalDisplay:startPresentation()
	local localScreen, externals = self:screens()
	if #externals > 0 then
		local primary = hs.screen.primaryScreen()
		if not primary or primary:id() == localScreen:id() then
			self:beginPresentation(localScreen, externals)
			return
		end
		-- 主画面を手元へ替える間は止まるので、先に知らせを出す。
		self:progress()
		self:afterPaint(function()
			local nextLocal, nextExternals = self:screens()
			if self.session then
				self:clearProgress()
			elseif #nextExternals > 0 then
				self:beginPresentation(nextLocal, nextExternals)
			else
				self:notify("外部ディスプレイがありません")
			end
		end)
		return
	end
	self:extendFromMirror(function(extended)
		if extended and not self.session then
			local nextLocal, nextExternals = self:screens()
			self:beginPresentation(nextLocal, nextExternals)
		end
	end)
end

-- 変えたものだけを、利用者がその後に変えていなければ元に戻す。
function ExternalDisplay:endPresentation(message)
	local session = self.session
	if not session then
		return
	end
	self.session = nil
	if self.blackout then
		self:setBlackout(false, true)
	end
	hs.caffeinate.set("displayIdle", false)

	local primaryRestored = false
	if session.previousPrimaryUUID then
		local current = hs.screen.primaryScreen()
		local previous = findScreen(session.previousPrimaryUUID)
		if previous and current and current:getUUID() == session.localUUID then
			primaryRestored = previous:setPrimary() and true or false
		end
	end

	local win = session.windowID and hs.window.get(session.windowID)
	if win and session.window then
		local function moveBack()
			local current = win:screen()
			local stillOutside = current and current:getUUID() == session.targetUUID
			local targetGone = findScreen(session.targetUUID) == nil
			if not stillOutside and not targetGone then
				return
			end
			local home = findScreen(session.window.screenUUID) or self:screens()
			if home then
				local unit = session.window.unit
				win:setFrame(home:fromUnitRect({ x = unit.x, y = unit.y, w = unit.w, h = unit.h }), 0)
			end
		end
		if primaryRestored then
			self:whenPrimary(session.previousPrimaryUUID, moveBack)
		else
			moveBack()
		end
	end

	self:save()
	self:updateMenubar()
	self:notify(message or "発表を終えました")
end

function ExternalDisplay:togglePresentation()
	if self.session and self.session.previousPrimaryUUID then
		-- 主画面を元に戻す間は止まるので、先に知らせを出す。
		self:progress()
		self:afterPaint(function()
			if self.session then
				self:endPresentation()
			else
				self:clearProgress()
			end
		end)
	elseif self.session then
		self:endPresentation()
	else
		self:startPresentation()
	end
end

-- =============================================================================
-- 画面の付け外し
-- =============================================================================
function ExternalDisplay:markSeen(externals, hint)
	local seen = hs.settings.get(SEEN_KEY)
	seen = type(seen) == "table" and seen or {}
	local changed, isNew = false, false
	for _, screen in ipairs(externals) do
		local uuid = screen:getUUID()
		if uuid and not seen[uuid] then
			seen[uuid] = true
			changed, isNew = true, true
		end
	end
	if changed then
		hs.settings.set(SEEN_KEY, seen)
	end
	-- 初めてつないだ画面のときだけ、発表のキーを 1 度だけ知らせる。机のモニターでは毎回出さない。
	if hint and isNew and not self.session then
		self:notify("外部ディスプレイ — ⌥⌃P で発表モード", 3)
	end
end

function ExternalDisplay:screensChanged()
	local _, externals = self:screens()
	if self.session and #externals == 0 then
		self:endPresentation("外部ディスプレイが外れたので、発表を終えました")
	end
	if self.blackout then
		if #externals == 0 then
			self:setBlackout(false, true)
		else
			self:drawCanvases(externals)
		end
	end
	self:markSeen(externals, true)
end

function ExternalDisplay:start()
	local _, externals = self:screens()
	self:markSeen(externals, false)

	-- 再読み込みの前の状態を引き継ぐ。外部が外れていれば終わらせる。
	local stored = hs.settings.get(SESSION_KEY)
	if type(stored) == "table" and stored.targetUUID then
		self.session = stored
		if #externals > 0 then
			hs.caffeinate.set("displayIdle", true)
		else
			self:endPresentation("外部ディスプレイが外れたので、発表を終えました")
		end
	end
	if hs.settings.get(BLACKOUT_KEY) then
		if #externals > 0 then
			self:drawCanvases(externals)
			self.blackout = true
		else
			self.blackout = false
			self:save()
		end
	end
	self:updateMenubar()

	-- ミラー中かどうかは、押した時点で問い合わせなくて済むよう、構成が変わるたびに裏で読んでおく。
	self:refreshDisplays()
	self.watcher = hs.screen.watcher.new(function()
		self:refreshDisplays()
		if self.settleTimer then
			self.settleTimer:stop()
		end
		self.settleTimer = hs.timer.doAfter(self.settleSeconds, function()
			self.settleTimer = nil
			self:screensChanged()
		end)
	end)
	self.watcher:start()
	return self
end

-- 再読み込みのときも呼ばれる。状態は hs.settings に残したまま、窓とタイマーだけ片付ける。
function ExternalDisplay:stop()
	if self.watcher then
		self.watcher:stop()
		self.watcher = nil
	end
	if self.settleTimer then
		self.settleTimer:stop()
		self.settleTimer = nil
	end
	for timer in pairs(self.timers) do
		timer:stop()
	end
	self.timers = {}
	self:clearProgress()
	self.displayWaiters = {}
	if self.task and self.task:isRunning() then
		self.task:terminate()
	end
	self.task = nil
	self:clearCanvases()
	if self.menubar then
		self.menubar:delete()
		self.menubar = nil
	end
end

return ExternalDisplay
