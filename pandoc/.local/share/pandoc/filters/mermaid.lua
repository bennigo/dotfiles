-- ```mermaid code blocks → rendered diagrams (via mermaid-cli `mmdc`).
-- Output type follows the target: PDF for LaTeX, SVG for HTML, PNG for DOCX,
-- Typst and the rest (mermaid SVG puts labels in <foreignObject>, which Typst
-- drops). Results are cached by content hash in
-- ~/.cache/pandoc-mermaid, so re-exports (and the live preview) stay fast.
-- If mmdc is missing or fails, the code block is left as it is.

local cache = (os.getenv("XDG_CACHE_HOME") or (os.getenv("HOME") .. "/.cache")) .. "/pandoc-mermaid"
local puppeteer = os.getenv("HOME") .. "/.config/mermaid-puppeteer.json"

local function ext_for_format()
  if FORMAT:match("latex") or FORMAT == "beamer" then
    return "pdf"
  elseif FORMAT:match("html") then
    return "svg"
  end
  return "png"
end

local function exists(path)
  local f = io.open(path, "r")
  if f then
    f:close()
    return true
  end
  return false
end

function CodeBlock(el)
  if not el.classes:includes("mermaid") then
    return nil
  end
  local ext = ext_for_format()
  local out = ("%s/%s.%s"):format(cache, pandoc.sha1(el.text), ext)
  if not exists(out) then
    os.execute(("mkdir -p '%s'"):format(cache))
    local src = os.tmpname() .. ".mmd"
    local f = assert(io.open(src, "w"))
    f:write(el.text)
    f:close()
    local args = { "-q", "-i", src, "-o", out, "-b", "white" }
    if ext == "pdf" then
      table.insert(args, "-f") -- fit the PDF page to the diagram
    elseif ext == "png" then
      table.insert(args, "-s")
      table.insert(args, "3") -- scale for crisp print
    end
    if exists(puppeteer) then
      table.insert(args, "-p")
      table.insert(args, puppeteer)
    end
    local ok = pcall(pandoc.pipe, "mmdc", args, "")
    os.remove(src)
    if not ok or not exists(out) then
      io.stderr:write("mermaid.lua: mmdc failed, keeping the code block\n")
      return nil
    end
  end
  local caption = el.attributes.caption or ""
  local img = pandoc.Image({ pandoc.Str(caption) }, out, "", { width = el.attributes.width or "80%" })
  return pandoc.Para({ img })
end
