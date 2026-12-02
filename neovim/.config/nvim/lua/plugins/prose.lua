-- Icelandic prose tools: GreynirCorrect diagnostics + piper read-aloud.
-- Module: lua/user/prose.lua; scripts: greynir-lint, read-aloud (local_bin).

local ok, prose = pcall(require, "user.prose")
if ok then
  prose.setup()
end

return {}
