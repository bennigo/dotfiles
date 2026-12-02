-- <M-v>: dictate into the buffer via voice-input (see lua/user/dictate.lua).
local ok, d = pcall(require, "user.dictate")
if ok then
  d.setup()
end
return {}
