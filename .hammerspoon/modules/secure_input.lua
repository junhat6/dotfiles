-- セキュア入力（Secure Input）が有効かと、それを握っているアプリを見張る。
--
-- セキュア入力は、パスワード入力などを守るために、他のアプリがキーを読めなくなる macOS の仕組み。
-- 有効なあいだ、macOS は Option だけ・Option + Shift だけのホットキーを Hammerspoon に届けない。
-- Karabiner からの中継（option_relay.lua）で Alt 系は動くが、ほかのアプリのショートカットや
-- 中継していないキーが効かない理由を、メニューバーと通知で分かるようにする。
-- アプリを終了させることはしない。放させるのは利用者が行う。
local SecureInput = {}
SecureInput.__index = SecureInput

-- 初めて見る人向けの 1 行説明。メニューと通知で共通に使う。
SecureInput.EXPLANATION = "パスワード入力などを守るため、他のアプリがキーを読めなくなる macOS の仕組み"

-- ioreg の全出力は 90KB を超え、hs.task が読み切れず終わらなくなる。
-- シェルの中で PID とその実行ファイルだけに絞ってから受け取る。
local HOLDER_SCRIPT = [[
pid=$(/usr/sbin/ioreg -l -w 0 -d 1 -k IOConsoleUsers | /usr/bin/grep -o '"kCGSSessionSecureInputPID"=[0-9]*' | /usr/bin/grep -o '[0-9]*$' | /usr/bin/head -n 1)
[ -n "$pid" ] || exit 0
printf '%s\t%s\n' "$pid" "$(/bin/ps -o comm= -p "$pid")"
]]

-- 出力 "PID<TAB>実行ファイルのパス" から PID と名前を取り出す。
-- 実行ファイルが空なら、記録に残った PID のプロセスはもう終了している。
function SecureInput.parseHolder(output)
	local pid, command = tostring(output or ""):match("^(%d+)\t([^\n]*)")
	if not pid then
		return nil
	end
	local name = command:match("([^/]+)%s*$")
	return { pid = tonumber(pid), command = name }
end

-- status から表示用の文言を作る。holder は文中に入れられる名詞句、advice は次にすること。
function SecureInput.describe(status)
	status = status or {}
	local state = status.holderState
	if state == "app" and status.holderName then
		return {
			holder = status.holderName,
			advice = "ほかのショートカットが効かないときは、" .. status.holderName .. " の入力欄から離れてください",
		}
	end
	local generalAdvice = "ほかのショートカットが効かないときは、パスワード欄やチャットの入力欄から離れてください"
	if state == "gone" and status.holderPID then
		return {
			holder = "不明なアプリ（記録上の PID " .. status.holderPID .. " はすでに終了）",
			advice = generalAdvice,
		}
	end
	if state == "unknown" then
		return { holder = "どのアプリかは分かりません", advice = generalAdvice }
	end
	return { holder = "どのアプリかを確認中", advice = generalAdvice }
end

function SecureInput.new(options)
	options = options or {}
	local self = setmetatable({}, SecureInput)
	self.interval = options.interval or 2
	-- 短いパスワード入力のたびに通知しないよう、続いたときだけ知らせる。
	self.notifyAfter = options.notifyAfter or 30
	self.refreshHolderEvery = options.refreshHolderEvery or 30
	self.onChange = options.onChange
	self.isEnabled = options.isEnabled or function()
		return hs.eventtap.isSecureInputEnabled()
	end
	self.now = options.now or os.time
	self.enabled = false
	self.since = nil
	self.notified = false
	self.holder = nil
	self.holderState = "checking"
	self.holderCheckedAt = nil
	self.timer = nil
	self.task = nil
	return self
end

function SecureInput:status()
	return {
		enabled = self.enabled,
		since = self.since,
		holderState = self.holderState,
		holderName = self.holder and self.holder.name or nil,
		holderPID = self.holder and self.holder.pid or nil,
	}
end

function SecureInput:emit()
	if self.onChange then
		local succeeded, err = pcall(self.onChange, self:status())
		if not succeeded then
			print("セキュア入力の表示を更新できませんでした: " .. tostring(err))
		end
	end
end

-- parsed は parseHolder() の結果。アプリとして見つからなければ実行ファイル名を使う。
function SecureInput:setHolder(parsed)
	local holder, state = nil, "unknown"
	if parsed and parsed.pid then
		local name = nil
		-- 終了済みの PID を引くと LuaSkin がコンソールに ERROR を出すので、残っているときだけ引く。
		local succeeded, application = false, nil
		if parsed.command then
			succeeded, application = pcall(hs.application.applicationForPID, parsed.pid)
		end
		if succeeded and application then
			local nameSucceeded, appName = pcall(function()
				return application:name()
			end)
			name = nameSucceeded and appName or nil
		end
		name = name or parsed.command
		holder = { pid = parsed.pid, name = name }
		state = name and "app" or "gone"
	end
	local previous = self.holder
	local changed = state ~= self.holderState
		or (previous and previous.pid) ~= (holder and holder.pid)
		or (previous and previous.name) ~= (holder and holder.name)
	self.holder = holder
	self.holderState = state
	if changed then
		self:emit()
	end
end

function SecureInput:refreshHolder()
	if self.task and self.task:isRunning() then
		return
	end
	self.holderCheckedAt = self.now()
	self.task = hs.task.new("/bin/sh", function(_, stdout)
		self.task = nil
		if self.enabled then
			self:setHolder(SecureInput.parseHolder(stdout))
		end
	end, { "-c", HOLDER_SCRIPT })
	if not self.task or not self.task:start() then
		self.task = nil
		self:setHolder(nil)
	end
end

function SecureInput:notify()
	local text = SecureInput.describe(self:status())
	hs.alert.show(
		"セキュア入力が続いています: " .. text.holder
			.. "\n（" .. SecureInput.EXPLANATION .. "）"
			.. "\nAlt + キーは Karabiner 経由で動きます。" .. text.advice,
		6
	)
end

function SecureInput:check()
	local succeeded, enabled = pcall(self.isEnabled)
	enabled = succeeded and enabled == true
	local now = self.now()
	if enabled ~= self.enabled then
		self.enabled = enabled
		self.since = enabled and now or nil
		self.notified = false
		self.holder = nil
		self.holderState = "checking"
		if enabled then
			self:refreshHolder()
		end
		self:emit()
		return
	end
	if not enabled then
		return
	end
	if self.holderCheckedAt == nil or now - self.holderCheckedAt >= self.refreshHolderEvery then
		self:refreshHolder()
	end
	if not self.notified and self.since and now - self.since >= self.notifyAfter then
		self.notified = true
		self:notify()
	end
end

function SecureInput:start()
	self:check()
	self.timer = hs.timer.doEvery(self.interval, function()
		self:check()
	end)
	return self
end

function SecureInput:stop()
	if self.timer then
		self.timer:stop()
		self.timer = nil
	end
	if self.task and self.task:isRunning() then
		self.task:terminate()
	end
	self.task = nil
end

return SecureInput
