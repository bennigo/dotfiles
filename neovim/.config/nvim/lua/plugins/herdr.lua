-- herdr bridge — send selection / @file:line / diagnostics to any agent pane
-- herdr tracks (Claude Code, Pi). Module: lua/user/herdr.lua. No plugin spec;
-- keymaps are set at load time, same pattern as pi.lua.

local ok, herdr = pcall(require, "user.herdr")
if ok then
  herdr.setup()
end

return {}
