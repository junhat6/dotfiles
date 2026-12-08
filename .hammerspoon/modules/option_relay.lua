-- Option だけ・Option + Shift だけのショートカットを、Karabiner-Elements から受け取る中継。
--
-- macOS は Secure Input（パスワード欄の入力中や、それを放さないアプリがあるとき）のあいだ、
-- 修飾キーが Option だけ・Option + Shift だけのホットキー（hs.hotkey）を届けない。
-- このとき Alt + G は Hammerspoon に届かず、素の Option + G（©）が入力される。
-- Karabiner-Elements はそれより下の層でキーを受けるので Secure Input の影響を受けない。
-- そこで Karabiner が `open -g 'hammerspoon://optionkey?mods=alt&key=g'` を開き、
-- ここで hs.hotkey と同じ処理を呼ぶ。Karabiner がキーを消費するので、二重には動かない。
-- Karabiner が止まっているときは、これまでどおり hs.hotkey が受ける。
local OptionRelay = {}
OptionRelay.__index = OptionRelay

-- hs.urlevent はイベント名を小文字にして照合するので、小文字だけで書く。
OptionRelay.EVENT = "optionkey"

-- URL に記号を直接書かないよう、Karabiner の key_code 名で受ける。
local KEY_ALIASES = { comma = ",", period = "." }

local MODIFIER_ALIASES = {
	alt = "alt",
	option = "alt",
	shift = "shift",
	cmd = "cmd",
	command = "cmd",
	ctrl = "ctrl",
	control = "ctrl",
}

-- 中継するのは Secure Input で止まる組み合わせ（Option だけ、Option + Shift だけ）に限る。
-- Ctrl や Cmd を含む組み合わせは Secure Input 中も hs.hotkey に届く。
local function modsID(mods)
	local seen = {}
	if type(mods) == "string" then
		for part in mods:gmatch("[^+%s]+") do
			seen[MODIFIER_ALIASES[part:lower()] or part:lower()] = true
		end
	elseif type(mods) == "table" then
		for _, part in ipairs(mods) do
			seen[MODIFIER_ALIASES[tostring(part):lower()] or tostring(part):lower()] = true
		end
	end
	local count = 0
	for _ in pairs(seen) do
		count = count + 1
	end
	if seen.alt and count == 1 then
		return "alt"
	end
	if seen.alt and seen.shift and count == 2 then
		return "alt+shift"
	end
	return nil
end

local function normalizedKey(key)
	local lowered = tostring(key or ""):lower()
	return KEY_ALIASES[lowered] or lowered
end

local function modsTable(id)
	return id == "alt+shift" and { "alt", "shift" } or { "alt" }
end

function OptionRelay.new(options)
	options = options or {}
	local self = setmetatable({}, OptionRelay)
	self.handlers = {}
	self.lastReceivedAt = nil
	-- 中継を受けたが割り当てが無いキーは、本来の Option + キーの文字を入力し直す。
	-- 合成したキーは Karabiner を通らないので、ここへ戻ってくることはない。
	self.passthrough = options.passthrough
		or function(mods, key)
			hs.eventtap.keyStroke(mods, key, 0)
		end
	return self
end

OptionRelay.modsID = modsID

-- Option だけ・Option + Shift だけの組み合わせなら登録して true を返す。それ以外は何もしない。
function OptionRelay:register(mods, key, fn, owner)
	local id = modsID(mods)
	if not id or type(fn) ~= "function" then
		return false
	end
	self.handlers[id .. ":" .. normalizedKey(key)] = { fn = fn, owner = owner }
	return true
end

function OptionRelay:unregisterOwner(owner)
	for id, handler in pairs(self.handlers) do
		if handler.owner == owner then
			self.handlers[id] = nil
		end
	end
end

function OptionRelay:isRegistered(mods, key)
	local id = modsID(mods)
	return id ~= nil and self.handlers[id .. ":" .. normalizedKey(key)] ~= nil
end

-- 戻り値は "handled"（登録済みの処理を呼んだ）/ "passthrough"（文字を入力し直した）/ "ignored"。
function OptionRelay:handle(params)
	params = type(params) == "table" and params or {}
	local id = modsID(params.mods)
	local key = normalizedKey(params.key)
	if not id or key == "" then
		print("optionkey: 中継できない組み合わせです: mods=" .. tostring(params.mods) .. " key=" .. tostring(params.key))
		return "ignored"
	end
	self.lastReceivedAt = os.time()
	local handler = self.handlers[id .. ":" .. key]
	if handler then
		local succeeded, err = pcall(handler.fn)
		if not succeeded then
			print("optionkey: " .. id .. "+" .. key .. " の処理でエラー: " .. tostring(err))
		end
		return "handled"
	end
	local succeeded, err = pcall(self.passthrough, modsTable(id), key)
	if not succeeded then
		print("optionkey: " .. id .. "+" .. key .. " を入力し直せませんでした: " .. tostring(err))
	end
	return "passthrough"
end

function OptionRelay:start()
	hs.urlevent.bind(OptionRelay.EVENT, function(_, params)
		self:handle(params)
	end)
	return self
end

return OptionRelay
