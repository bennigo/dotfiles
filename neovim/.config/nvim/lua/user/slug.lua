-- user.slug — filename-safe slugs for obsidian.nvim note IDs.
--
-- The old inline `title:gsub("[^A-Za-z0-9-]", "")` silently DELETED Icelandic
-- letters: Lua patterns work on bytes, so "stjórnarfundur" became
-- "stjrnarfundur" (see 2.Areas/KI/*-stjrnarfundur.md). Transliterate first,
-- then strip whatever is still not ASCII.
local M = {}

-- Order matters only for multi-letter outputs; each key is one UTF-8 letter.
local MAP = {
  ["á"] = "a", ["Á"] = "a", ["é"] = "e", ["É"] = "e",
  ["í"] = "i", ["Í"] = "i", ["ó"] = "o", ["Ó"] = "o",
  ["ú"] = "u", ["Ú"] = "u", ["ý"] = "y", ["Ý"] = "y",
  ["ö"] = "o", ["Ö"] = "o", ["ð"] = "d", ["Ð"] = "d",
  ["þ"] = "th", ["Þ"] = "th", ["æ"] = "ae", ["Æ"] = "ae",
  -- common neighbours (names, Nordic places)
  ["ä"] = "a", ["Ä"] = "a", ["å"] = "a", ["Å"] = "a",
  ["ø"] = "o", ["Ø"] = "o", ["ü"] = "u", ["Ü"] = "u",
}

---@param s string
---@return string
function M.transliterate(s)
  for from, to in pairs(MAP) do
    s = s:gsub(from, to)
  end
  return s
end

--- "KÍ stjórnarfundur 45" -> "ki-stjornarfundur-45"
---@param title string
---@return string
function M.slug(title)
  local s = M.transliterate(title):lower()
  s = s:gsub("[%s_]+", "-"):gsub("[^a-z0-9-]", ""):gsub("%-+", "-"):gsub("^%-", ""):gsub("%-$", "")
  return s
end

--- Zettelkasten ID: "<epoch>-<slug>", or "<epoch>-<fallback>" without a title.
---@param title string|?
---@param fallback string|? used when title is nil/empty (default: 4 random letters)
---@return string
function M.note_id(title, fallback)
  local suffix = title and M.slug(title) or ""
  if suffix == "" then
    if fallback then
      suffix = fallback
    else
      for _ = 1, 4 do
        suffix = suffix .. string.char(math.random(97, 122))
      end
    end
  end
  return tostring(os.time()) .. "-" .. suffix
end

return M
