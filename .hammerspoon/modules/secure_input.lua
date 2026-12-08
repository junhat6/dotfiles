-- Secure Input（セキュア入力）が有効かと、それを握っているアプリを見張る。
--
-- Secure Input のあいだ、macOS は Option だけ・Option + Shift だけのホットキーを届けない。
-- Karabiner からの中継（option_relay.lua）で Alt 系は動くが、ほかのアプリのショートカットや
-- 中継していないキーが効かない理由を、メニューバーと通知で分かるようにする。
-- アプリを終了させることはしない。放させるのは利用者が行う。
local SecureInput = {}
SecureInput.__index = SecureInput

local IOREG = "/usr/sbin/ioreg"

-- ioreg の出力から、Secure Input を握っているプロセスの PID を取り出す。
function SecureInput.parsePID(output)
	local pid = tostring(output or ""):match('"kCGSSessionSecureInputPID"%s*=%s*(%d+)')
	return pid and tonumber(pid) or nil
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
	self.holderCheckedAt = nil
	self.timer = nil
	self.task = nil
	return self
end

function SecureInput:status()
	return {
		enabled = self.enabled,
		since = self.since,
		holderName = self.holder and self.holder.name or nil,
		holderPID = self.holder and self.holder.pid or nil,
	}
end

function SecureInput:holderLabel()
	if self.holder and self.holder.name then
		return self.holder.name
	end
	if self.holder and self.holder.pid then
		return "PID " .. self.holder.pid
	end
	return "不明なアプリ"
end

function SecureInput:emit()
	if self.onChange then
		local succeeded, err = pcall(self.onChange, self:status())
		if not succeeded then
			print("Secure Input の表示を更新できませんでした: " .. tostring(err))
		end
	end
end

function SecureInput:setHolderPID(pid)
	local name = nil
	if pid then
		local succeeded, application = pcall(hs.application.applicationForPID, pid)
		if succeeded and application then
			local nameSucceeded, appName = pcall(function()
				return application:name()
			end)
			name = nameSucceeded and appName or nil
		end
	end
	local changed = not self.holder or self.holder.pid ~= pid or self.holder.name ~= name
	self.holder = pid and { pid = pid, name = name } or nil
	if changed then
		self:emit()
	end
end

-- ioreg は 40ms 程度だが、メインスレッドを止めないよう非同期で読む。
function SecureInput:refreshHolder()
	if self.task and self.task:isRunning() then
		return
	end
	self.holderCheckedAt = self.now()
	self.task = hs.task.new(IOREG, function(_, stdout)
		self.task = nil
		if self.enabled then
			self:setHolderPID(SecureInput.parsePID(stdout))
		end
	end, { "-l", "-w", "0", "-d", "1", "-k", "IOConsoleUsers" })
	if not self.task or not self.task:start() then
		self.task = nil
	end
end

function SecureInput:notify()
	hs.alert.show(
		"Secure Input が続いています: " .. self:holderLabel()
			.. "\nAlt + キーは Karabiner 経由で動きます。ほかのキーが効かないときは、"
			.. self:holderLabel() .. " の入力欄から離れてください",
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
