-- Pandoc Lua filter: make Obsidian-flavoured Markdown print sensibly.
--  * [[wikilinks]] → plain text (the link target doesn't exist outside the vault)
--  * > [!note] Title  callouts → block quote with a bold "Note: Title" lead
--  * strips a leading YAML-only frontmatter title fallback: if no `title`,
--    use the first level-1 heading (and drop it from the body to avoid a duplicate)

function Link(el)
  if el.classes:includes("wikilink") then
    return el.content
  end
end

-- Callout kind → Icelandic label (documents default to lang: is).
local LABELS = {
  note = "Athugasemd", info = "Upplýsingar", tip = "Ábending", hint = "Ábending",
  important = "Mikilvægt", warning = "Viðvörun", caution = "Varúð", danger = "Hætta",
  error = "Villa", bug = "Galli", todo = "Verkefni", question = "Spurning",
  faq = "Spurning", example = "Dæmi", quote = "Tilvitnun", cite = "Tilvitnun",
  abstract = "Samantekt", summary = "Samantekt", tldr = "Samantekt",
  success = "Tókst", check = "Tókst", done = "Lokið", failure = "Mistókst",
}

function BlockQuote(el)
  local first = el.content[1]
  if not first or (first.t ~= "Para" and first.t ~= "Plain") then
    return nil
  end
  local text = pandoc.utils.stringify(first)
  local kind, rest = text:match("^%[!(%w+)%][%-%+]?%s*(.*)")
  if not kind then
    return nil
  end
  local label = LABELS[kind:lower()] or (kind:sub(1, 1):upper() .. kind:sub(2):lower())
  -- Split the first paragraph: [!kind] marker, optional title (up to the first
  -- line break), then body text.
  local title, body = pandoc.List(), pandoc.List()
  local stage = 0 -- 0 = before marker, 1 = title, 2 = body
  for _, x in ipairs(first.content) do
    if stage == 0 then
      if x.t == "Str" and x.text:match("^%[!%w+%][%-%+]?$") then
        stage = 1
      end
    elseif stage == 1 then
      if x.t == "SoftBreak" or x.t == "LineBreak" then
        stage = 2
      else
        title:insert(x)
      end
    else
      body:insert(x)
    end
  end
  while title[1] and title[1].t == "Space" do
    title:remove(1)
  end
  local head = pandoc.List({ pandoc.Str(label) })
  if #title > 0 then
    head:insert(pandoc.Str(":"))
    head:insert(pandoc.Space())
    head:extend(title)
  end
  local lead = pandoc.List({ pandoc.Strong(head) })
  if #body > 0 then
    lead:insert(pandoc.LineBreak())
    lead:extend(body)
  end
  el.content[1] = pandoc.Para(lead)
  return el
end

function Pandoc(doc)
  if doc.meta.title == nil then
    for i, b in ipairs(doc.blocks) do
      if b.t == "Header" and b.level == 1 then
        doc.meta.title = b.content
        doc.blocks:remove(i)
        break
      end
    end
  end
  return doc
end
